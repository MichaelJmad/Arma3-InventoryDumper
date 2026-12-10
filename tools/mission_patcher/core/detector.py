"""Mission source auto-classifier, Steam library scanner, and Arma 3 filename sanitizer.

Inspects candidate `.pbo` archives and unpacked mission folders strictly read-only
to classify them into Antistasi map packs, generic multi-mission addon packs,
standalone mission PBOs, unpacked mission directories, or rejected targets. Also
scans Windows Steam libraries (`libraryfolders.vdf`) to auto-discover installed
Antistasi mods and local `mpmissions/` folders.

Safety Guarantee:
    Every discovery and inspection function is strictly read-only. Registry and
    filesystem lookups swallow missing-Steam or permission errors gracefully so
    the patcher never crashes on machines without Steam installed.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Optional

from core.diagnostics import make_diag
from core.models import DetectedTarget, DiagnosticItem, MapEntry, Severity, TargetKind
from core.pbo_codec import PboArchive, PboError, RAP_BINARY_MAGIC, open_pbo

# Well-known Steam Workshop IDs for Antistasi mod variants (AppID 107410 = Arma 3).
ANTISTASI_WORKSHOP_IDS: dict[str, str] = {
    "3020755032": "Antistasi Ultimate",
    "2867537125": "Antistasi - The Mod",
    "2912941775": "Antistasi Plus",
}

# Popular Arma 3 terrains pinned near the top of the Antistasi map picker.
_POPULAR_WORLDS: tuple[str, ...] = (
    "altis",
    "malden",
    "tanoa",
    "enoch",
    "stratis",
    "cup_chernarus_a3",
    "cam_lao_nam",
    "takistan",
)

# Antistasi addon VFS prefix signatures (matched case-insensitively).
_ANTISTASI_PREFIX_PATTERNS: tuple[str, ...] = (
    "x\\a3a\\addons\\maps",
    "x\\a3ap\\addons\\maps",
    "x\\a3ae\\addons\\maps",
    "a3a_maps",
)

# # [ARMA GOTCHA]
# Arma 3 splits mission `.pbo` filenames on `.` into `<templateName>.<worldName>.pbo`.
# Any extra dot or space in the stem breaks `server.cfg` rotation and web panels.
CANONICAL_MISSION_PBO_RE = re.compile(
    r"""
    ^
    (?P<stem>[A-Za-z0-9_-]+)      # Mission template stem (zero dots/spaces)
    \.                             # Single mandatory dot separator
    (?P<world>[A-Za-z0-9_-]+)     # Exact Arma 3 world class name
    \.pbo$                         # Lowercase .pbo extension
    """,
    re.VERBOSE,
)

# Steam Valve Data Format (VDF) `"path" "<library_dir>"` extractor.
_VDF_PATH_RE = re.compile(
    r"""
    "path"                         # VDF key name
    \s+                            # Whitespace separator
    "(?P<lib>[^"]+)"               # Escaped library directory path
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Antistasi `config.cpp` macro call: A3A_Mission(Altis, "Antistasi Ultimate - Altis")
_A3A_MISSION_MACRO_RE = re.compile(
    r"""
    \bA3A_Mission\s*\(
        \s*(?P<world>[A-Za-z0-9_]+)\s*,     # Map / world token
        \s*"(?P<title>[^"]+)"\s*            # Quoted friendly briefingName
    \)
    """,
    re.VERBOSE,
)

# Generic CfgMissions class block parser for non-macro config.cpp entries.
_CFG_MISSION_BLOCK_RE = re.compile(
    r"""
    class\s+(?P<cls>[A-Za-z0-9_]+)\s*\{
        (?P<body>[^{}]*)
    \}
    """,
    re.IGNORECASE | re.DOTALL | re.VERBOSE,
)

_BRIEFING_ASSIGN_RE = re.compile(
    r"""
    \bbriefingName\s*=\s*"(?P<title>[^"]+)"\s*;
    """,
    re.IGNORECASE | re.VERBOSE,
)

_DIRECTORY_ASSIGN_RE = re.compile(
    r"""
    \bdirectory\s*=\s*"?(?P<dir>[^";\r\n]+)"?\s*;
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Invalid stem characters replaced with `_` during Arma 3 filename sanitization.
_UNSAFE_STEM_CHARS_RE = re.compile(
    r"""
    [^A-Za-z0-9_-]+                # Dots, spaces, punctuation, non-ASCII chars
    """,
    re.VERBOSE,
)


def is_workshop_path(path: Path) -> bool:
    """Return True if ``path`` resides inside Steam Workshop or `!Workshop`.

    Args:
        path: Filesystem path to inspect.

    Returns:
        True when the path belongs to a Steam Workshop download directory.
    """
    norm = str(path).replace("/", "\\").lower()
    return (
        "\\steamapps\\workshop\\content\\107410" in norm
        or "\\!workshop\\" in norm
        or norm.endswith("\\!workshop")
    )


def _format_fallback_map_title(template_name: str, world_name: str, is_antistasi: bool) -> str:
    """Build a clean human-readable map title when `config.cpp` is binarized."""
    pretty_world = world_name.replace("_", " ").strip()
    if is_antistasi:
        return f"{pretty_world} — {template_name.replace('_', ' ')}"
    return f"{template_name.replace('_', ' ')} ({pretty_world})"


def _parse_config_cpp_titles(config_text: str) -> dict[str, str]:
    """Extract friendly map display titles keyed by lowercase world/folder name."""
    titles: dict[str, str] = {}

    for match in _A3A_MISSION_MACRO_RE.finditer(config_text):
        world = match.group("world").strip()
        title = match.group("title").strip()
        titles[world.lower()] = title
        titles[f"antistasi_{world}.{world}".lower()] = title

    for block in _CFG_MISSION_BLOCK_RE.finditer(config_text):
        body = block.group("body")
        brief_m = _BRIEFING_ASSIGN_RE.search(body)
        if not brief_m:
            continue
        title = brief_m.group("title").strip()
        dir_m = _DIRECTORY_ASSIGN_RE.search(body)
        if dir_m:
            folder = dir_m.group("dir").replace("/", "\\").split("\\")[-1].strip()
            if folder:
                titles[folder.lower()] = title
                if "." in folder:
                    titles[folder.rsplit(".", 1)[1].lower()] = title
        titles[block.group("cls").lower()] = title

    return titles


def _detect_antistasi_pack(archive: PboArchive) -> bool:
    """Return True if a multi-mission `.pbo` matches known Antistasi signatures."""
    prefix_low = archive.prefix.replace("/", "\\").lower().strip("\\")
    for pattern in _ANTISTASI_PREFIX_PATTERNS:
        if prefix_low == pattern or prefix_low.startswith(pattern + "\\"):
            return True
    if "\\a3a" in prefix_low and "maps" in prefix_low:
        return True

    has_mission_desc = any(
        entry.filename.lower().startswith("missiondescription\\")
        for entry in archive.entries
    )
    has_config = (
        archive.get_entry("config.cpp") is not None
        or archive.get_entry("config.bin") is not None
    )
    return has_mission_desc and has_config


def _infer_label_for_pack(path: Path, is_antistasi: bool, archive: PboArchive) -> str:
    """Generate a friendly card headline for a detected map-pack `.pbo`."""
    norm = str(path).replace("/", "\\").lower()
    for ws_id, mod_name in ANTISTASI_WORKSHOP_IDS.items():
        if f"\\{ws_id}\\" in norm:
            return mod_name

    if is_antistasi:
        # Check parent folder name (e.g., `@Antistasi Ultimate\addons\maps.pbo`)
        if path.parent.name.lower() == "addons" and path.parent.parent.name:
            mod_dir = path.parent.parent.name.lstrip("@").strip()
            if mod_dir:
                return mod_dir
        if "a3ap" in archive.prefix.lower():
            return "Antistasi Plus"
        return "Antistasi Map Pack"

    return path.stem


def _split_mission_folder_name(name: str) -> tuple[str, str]:
    """Split `<template>.<world>` into `(template, world)` preserving world casing."""
    if "." in name:
        stem, world = name.rsplit(".", 1)
        return stem, world
    return name, ""


def _sort_maps_key(entry: MapEntry) -> tuple[int, int, str]:
    """Sort popular maps first, then alphabetically by friendly display title."""
    world_low = entry.world_name.lower()
    if world_low in _POPULAR_WORLDS:
        return (0, _POPULAR_WORLDS.index(world_low), entry.display_title.lower())
    return (1, 0, entry.display_title.lower())


def _detect_source_origin(path: Path) -> str:
    """Classify where a mission source originated for UI badges."""
    if is_workshop_path(path):
        return "steam_workshop"
    norm = str(path).replace("/", "\\").lower()
    if "\\mpmissions\\" in norm or norm.endswith("\\mpmissions"):
        return "local_mpmissions"
    return "manual_browse"


def _read_manifest_json(raw_bytes: bytes) -> Optional[dict]:
    """Parse `.invd_patch_manifest.json` safely without crashing on bad JSON."""
    try:
        parsed = json.loads(raw_bytes.decode("utf-8-sig"))
        return parsed if isinstance(parsed, dict) else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def inspect_source(path: Path) -> DetectedTarget:
    """Inspect a `.pbo` file or mission directory strictly read-only.

    Classifies all four supported target types (`ANTISTASI_MAPPACK`,
    `MULTI_MISSION_ADDON`, `STANDALONE_MISSION_PBO`, `UNPACKED_MISSION_DIR`)
    or returns `REJECTED` with structured `INVD-DIAG-*` diagnostics.

    Args:
        path: Path to a `.pbo` file or unpacked mission folder.

    Returns:
        Populated ``DetectedTarget`` containing classification, map entries,
        existing patch manifest (if any), and stage-1 diagnostics.
    """
    src = Path(path)
    ws_flag = is_workshop_path(src)
    origin = _detect_source_origin(src)

    if not src.exists():
        diag = make_diag(
            "INVD-DIAG-001",
            technical_details=f"Path does not exist: {src}",
        )
        return DetectedTarget(
            path=src,
            label=src.name or str(src),
            subtitle="File or folder not found",
            kind=TargetKind.REJECTED,
            source_origin=origin,
            is_steam_workshop=ws_flag,
            diagnostics=[diag],
        )

    # ------------------------------------------------------------------
    # Branch 1: Unpacked mission directory
    # ------------------------------------------------------------------
    if src.is_dir():
        diags: list[DiagnosticItem] = []
        sqm_path: Optional[Path] = None
        manifest_path: Optional[Path] = None
        try:
            for child in src.iterdir():
                if not child.is_file():
                    continue
                low = child.name.lower()
                if low == "mission.sqm":
                    sqm_path = child
                elif low == ".invd_patch_manifest.json":
                    manifest_path = child
        except OSError as exc:
            diags.append(
                make_diag(
                    "INVD-DIAG-001",
                    technical_details=f"Could not read directory '{src}': {exc}",
                )
            )
            return DetectedTarget(
                path=src,
                label=src.name,
                subtitle="Directory unreadable",
                kind=TargetKind.REJECTED,
                source_origin=origin,
                is_steam_workshop=ws_flag,
                diagnostics=diags,
            )

        if sqm_path is None:
            diags.append(
                make_diag(
                    "INVD-DIAG-107",
                    technical_details=f"Directory '{src.name}' has no root mission.sqm.",
                )
            )
            return DetectedTarget(
                path=src,
                label=src.name,
                subtitle="Missing mission.sqm",
                kind=TargetKind.REJECTED,
                source_origin=origin,
                is_steam_workshop=ws_flag,
                diagnostics=diags,
            )

        try:
            with sqm_path.open("rb") as fh:
                is_bin_sqm = fh.read(4) == RAP_BINARY_MAGIC
        except OSError as exc:
            diags.append(
                make_diag(
                    "INVD-DIAG-001",
                    technical_details=f"Could not read '{sqm_path}': {exc}",
                )
            )
            return DetectedTarget(
                path=src,
                label=src.name,
                subtitle="mission.sqm locked or unreadable",
                kind=TargetKind.REJECTED,
                source_origin=origin,
                is_steam_workshop=ws_flag,
                diagnostics=diags,
            )

        if is_bin_sqm:
            diags.append(
                make_diag(
                    "INVD-DIAG-110",
                    technical_details=f"Detected binarized raP header in '{sqm_path.name}'.",
                )
            )

        manifest_data: Optional[dict] = None
        if manifest_path is not None:
            try:
                manifest_data = _read_manifest_json(manifest_path.read_bytes())
            except OSError:
                manifest_data = None
            if manifest_data is not None:
                diags.append(
                    make_diag(
                        "INVD-DIAG-109",
                        technical_details=(
                            f"Existing patch manifest found "
                            f"(version {manifest_data.get('invd_version', 'unknown')})."
                        ),
                    )
                )

        file_count = 0
        total_bytes = 0
        for root, _dirs, files in os.walk(src):
            for fname in files:
                file_count += 1
                try:
                    total_bytes += (Path(root) / fname).stat().st_size
                except OSError:
                    pass

        stem, world = _split_mission_folder_name(src.name)
        single_map = MapEntry(
            folder_name=src.name,
            template_name=stem,
            world_name=world or "Altis",
            display_title=src.name,
            is_binary_sqm=is_bin_sqm,
            file_count=file_count,
            total_bytes=total_bytes,
        )
        diags.append(
            make_diag(
                "INVD-DIAG-111",
                technical_details=(
                    f"Classified '{src.name}' as UNPACKED_MISSION_DIR "
                    f"({file_count} files, {total_bytes:,} bytes)."
                ),
            )
        )
        return DetectedTarget(
            path=src,
            label=src.name,
            subtitle=f"Unpacked mission folder — {file_count} files",
            kind=TargetKind.UNPACKED_MISSION_DIR,
            source_origin=origin,
            maps=[single_map],
            is_steam_workshop=ws_flag,
            already_patched_manifest=manifest_data,
            diagnostics=diags,
        )

    # ------------------------------------------------------------------
    # Branch 2: Archive file (.pbo / .ebo)
    # ------------------------------------------------------------------
    try:
        archive = open_pbo(src, verify_sha1=True)
    except PboError as exc:
        return DetectedTarget(
            path=src,
            label=src.name,
            subtitle=exc.diagnostic.title,
            kind=TargetKind.REJECTED,
            source_origin=origin,
            is_steam_workshop=ws_flag,
            diagnostics=[exc.diagnostic],
        )

    diags = list(archive.diagnostics)
    pbo_prefix = archive.prefix

    # Check for root-level mission.sqm -> STANDALONE_MISSION_PBO
    root_sqm = archive.get_entry("mission.sqm")
    if root_sqm is not None:
        is_bin_sqm = archive.peek_entry_bytes(root_sqm, 4) == RAP_BINARY_MAGIC
        if is_bin_sqm:
            diags.append(
                make_diag(
                    "INVD-DIAG-110",
                    technical_details=(
                        f"Detected binarized raP mission.sqm inside '{src.name}'."
                    ),
                )
            )

        manifest_data = None
        manifest_entry = archive.get_entry(".invd_patch_manifest.json")
        if manifest_entry is not None:
            try:
                manifest_data = _read_manifest_json(archive.read_entry_bytes(manifest_entry))
            except PboError:
                manifest_data = None
            if manifest_data is not None:
                diags.append(
                    make_diag(
                        "INVD-DIAG-109",
                        technical_details=(
                            f"Existing patch manifest found inside '{src.name}' "
                            f"(version {manifest_data.get('invd_version', 'unknown')})."
                        ),
                    )
                )

        total_bytes = sum(e.uncompressed_size for e in archive.entries)
        stem, world = _split_mission_folder_name(src.stem)
        single_map = MapEntry(
            folder_name=src.stem,
            template_name=stem,
            world_name=world or "Altis",
            display_title=src.stem,
            is_binary_sqm=is_bin_sqm,
            file_count=len(archive.entries),
            total_bytes=total_bytes,
        )
        size_mb = archive.file_size / (1024 * 1024)
        diags.append(
            make_diag(
                "INVD-DIAG-111",
                technical_details=(
                    f"Classified '{src.name}' as STANDALONE_MISSION_PBO "
                    f"({len(archive.entries)} entries, {archive.file_size:,} bytes)."
                ),
            )
        )
        return DetectedTarget(
            path=src,
            label=src.stem,
            subtitle=f"Standalone mission PBO — {size_mb:.1f} MB ({len(archive.entries)} files)",
            kind=TargetKind.STANDALONE_MISSION_PBO,
            source_origin=origin,
            pbo_prefix=pbo_prefix,
            maps=[single_map],
            is_steam_workshop=ws_flag,
            already_patched_manifest=manifest_data,
            diagnostics=diags,
        )

    # Scan for nested `<Folder>.<World>\mission.sqm` map subfolders.
    map_sqm_entries: dict[str, tuple[str, object]] = {}
    folder_stats: dict[str, list[int]] = {}  # lower_folder -> [count, total_bytes]
    folder_exact_case: dict[str, str] = {}

    for entry in archive.entries:
        parts = entry.filename.split("\\")
        if len(parts) < 2:
            continue
        top = parts[0]
        top_low = top.lower()
        if top_low not in folder_exact_case:
            folder_exact_case[top_low] = top
            folder_stats[top_low] = [0, 0]
        folder_stats[top_low][0] += 1
        folder_stats[top_low][1] += entry.uncompressed_size

        if len(parts) == 2 and parts[1].lower() == "mission.sqm" and "." in top:
            map_sqm_entries[top_low] = (top, entry)

    if not map_sqm_entries:
        diags.append(
            make_diag(
                "INVD-DIAG-107",
                technical_details=(
                    f"Archive '{src.name}' has {len(archive.entries)} entries but no root "
                    f"mission.sqm and no <Folder>.<World>\\mission.sqm subfolders."
                ),
            )
        )
        return DetectedTarget(
            path=src,
            label=src.name,
            subtitle="Not a mission archive (no mission.sqm found)",
            kind=TargetKind.REJECTED,
            source_origin=origin,
            pbo_prefix=pbo_prefix,
            is_steam_workshop=ws_flag,
            diagnostics=diags,
        )

    is_antistasi = _detect_antistasi_pack(archive)

    # Parse friendly display names from plaintext config.cpp if present.
    config_titles: dict[str, str] = {}
    config_entry = archive.get_entry("config.cpp")
    if config_entry is not None:
        try:
            raw_cfg = archive.read_entry_bytes(config_entry)
            if not raw_cfg.startswith(RAP_BINARY_MAGIC):
                config_titles = _parse_config_cpp_titles(
                    raw_cfg.decode("utf-8", errors="replace")
                )
        except PboError:
            pass

    maps: list[MapEntry] = []
    for folder_low, (exact_folder, sqm_entry) in map_sqm_entries.items():
        template_name, world_name = _split_mission_folder_name(exact_folder)
        is_bin_sqm = archive.peek_entry_bytes(sqm_entry, 4) == RAP_BINARY_MAGIC  # type: ignore[arg-type]
        display_title = (
            config_titles.get(folder_low)
            or config_titles.get(world_name.lower())
            or config_titles.get(template_name.lower())
            or _format_fallback_map_title(template_name, world_name, is_antistasi)
        )
        count, total_bytes = folder_stats[folder_low]
        maps.append(
            MapEntry(
                folder_name=exact_folder,
                template_name=template_name,
                world_name=world_name,
                display_title=display_title,
                is_binary_sqm=is_bin_sqm,
                file_count=count,
                total_bytes=total_bytes,
            )
        )

    maps.sort(key=_sort_maps_key)

    kind = TargetKind.ANTISTASI_MAPPACK if is_antistasi else TargetKind.MULTI_MISSION_ADDON
    if not is_antistasi:
        diags.append(
            make_diag(
                "INVD-DIAG-112",
                technical_details=(
                    f"Multi-mission addon '{src.name}' (prefix={pbo_prefix!r}) has "
                    f"{len(maps)} maps and does not match known Antistasi signatures."
                ),
            )
        )

    diags.append(
        make_diag(
            "INVD-DIAG-111",
            technical_details=(
                f"Classified '{src.name}' as {kind.value} "
                f"({len(maps)} maps, prefix={pbo_prefix!r})."
            ),
        )
    )

    label = _infer_label_for_pack(src, is_antistasi, archive)
    subtitle = f"{len(maps)} maps ready inside {src.name}"

    return DetectedTarget(
        path=src,
        label=label,
        subtitle=subtitle,
        kind=kind,
        source_origin=origin,
        pbo_prefix=pbo_prefix,
        maps=maps,
        is_steam_workshop=ws_flag,
        already_patched_manifest=None,
        diagnostics=diags,
    )


def build_output_filename(
    source_stem: str,
    world_name: str,
    suffix: str = "_ID",
    is_antistasi: bool = False,
) -> tuple[str, list[DiagnosticItem]]:
    """Construct and sanitize an Arma 3 single-dot output mission `.pbo` filename.

    # [ARMA GOTCHA]
    # Arma 3 parses mission `.pbo` files strictly as `<template>.<world>.pbo`.
    # Extra dots (like `Antistasi.ID.Altis.Altis.pbo` or `A3Wasteland_v1.4.Stratis.pbo`)
    # or spaces break `server.cfg` `template` lines and game server panels.

    Args:
        source_stem: Raw mission template stem (or full `<stem>.<world>` string).
        world_name: Exact Arma 3 world class name (case preserved).
        suffix: Output discriminator suffix (defaults to ``"_ID"``).
        is_antistasi: When True, inserts ``suffix`` cleanly after ``Antistasi``
            (e.g., ``Antistasi_Altis`` -> ``Antistasi_ID_Altis.Altis.pbo``).

    Returns:
        Tuple of ``(filename, diagnostics)``. Emits ``INVD-DIAG-006`` (WARNING)
        if dots/spaces were sanitized, or ``INVD-DIAG-005`` (FATAL) if the
        resulting name cannot satisfy Arma 3's canonical grammar.
    """
    diags: list[DiagnosticItem] = []
    raw_stem = source_stem.strip()
    raw_world = world_name.strip()
    raw_suffix = suffix.strip()

    # Strip accidental trailing `.pbo` if caller passed a filename.
    if raw_stem.lower().endswith(".pbo"):
        raw_stem = raw_stem[:-4]

    # Strip redundant trailing `.<world_name>` if caller passed `<stem>.<world>`
    # (e.g., `Antistasi.ID.Altis.Altis` with world_name=`Altis`).
    if raw_world and raw_stem.lower().endswith("." + raw_world.lower()):
        raw_stem = raw_stem[: -(len(raw_world) + 1)]

    sanitized_occurred = False

    clean_stem = _UNSAFE_STEM_CHARS_RE.sub("_", raw_stem).strip("_")
    clean_stem = re.sub(r"_+", "_", clean_stem)
    if clean_stem != raw_stem:
        sanitized_occurred = True

    clean_suffix = _UNSAFE_STEM_CHARS_RE.sub("_", raw_suffix)
    clean_suffix = re.sub(r"_+", "_", clean_suffix)
    if clean_suffix != raw_suffix:
        sanitized_occurred = True

    clean_world = _UNSAFE_STEM_CHARS_RE.sub("_", raw_world).strip("_")
    if clean_world != raw_world:
        sanitized_occurred = True

    if not clean_stem or not clean_world:
        diags.append(
            make_diag(
                "INVD-DIAG-005",
                technical_details=(
                    f"Cannot form valid <Stem>.<World>.pbo from stem={source_stem!r}, "
                    f"world={world_name!r}."
                ),
            )
        )
        return f"{clean_stem or 'mission'}.{clean_world or 'Altis'}.pbo", diags

    # Apply suffix without duplicating if already present in the sanitized stem.
    suffix_token = clean_suffix.strip("_")
    has_suffix_already = False
    if clean_suffix:
        stem_low = clean_stem.lower()
        suf_low = clean_suffix.lower()
        tok_low = suffix_token.lower()
        if (
            stem_low.endswith(suf_low)
            or (tok_low and f"_{tok_low}_" in stem_low)
            or (tok_low and stem_low.endswith(f"_{tok_low}"))
        ):
            has_suffix_already = True

    if clean_suffix and not has_suffix_already:
        if is_antistasi and clean_stem.lower().startswith("antistasi_"):
            prefix_word = clean_stem[: len("Antistasi")]
            rest = clean_stem[len("Antistasi") :]  # starts with '_'
            if not clean_suffix.startswith("_"):
                final_stem = f"{prefix_word}_{clean_suffix}{rest}"
            else:
                final_stem = f"{prefix_word}{clean_suffix}{rest}"
        else:
            if not clean_suffix.startswith("_") and not clean_stem.endswith("_"):
                final_stem = f"{clean_stem}_{clean_suffix}"
            else:
                final_stem = f"{clean_stem}{clean_suffix}"
    else:
        final_stem = clean_stem

    final_stem = re.sub(r"_+", "_", final_stem).strip("_")
    candidate = f"{final_stem}.{clean_world}.pbo"

    if sanitized_occurred:
        diags.append(
            make_diag(
                "INVD-DIAG-006",
                technical_details=(
                    f"Sanitized stem '{source_stem}' + world '{world_name}' -> '{candidate}'."
                ),
            )
        )

    if not CANONICAL_MISSION_PBO_RE.match(candidate):
        diags.append(
            make_diag(
                "INVD-DIAG-005",
                technical_details=(
                    f"Resulting filename '{candidate}' failed canonical Arma 3 "
                    f"single-dot grammar ^[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+\\.pbo$."
                ),
            )
        )

    return candidate, diags


def _get_steam_root_from_registry() -> Optional[Path]:
    """Read `HKCU\\Software\\Valve\\Steam\\SteamPath` safely on Windows."""
    try:
        import winreg  # type: ignore[import-not-found]
    except ImportError:
        return None

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam_path, _reg_type = winreg.QueryValueEx(key, "SteamPath")
            if isinstance(steam_path, str) and steam_path.strip():
                candidate = Path(steam_path.strip())
                if candidate.is_dir():
                    return candidate
    except OSError:
        return None
    return None


def _parse_steam_library_folders(steam_root: Path) -> list[Path]:
    """Parse Steam's `libraryfolders.vdf` to find all Steam library roots."""
    libraries: list[Path] = [steam_root]
    seen = {str(steam_root).lower()}

    vdf_candidates = [
        steam_root / "steamapps" / "libraryfolders.vdf",
        steam_root / "config" / "libraryfolders.vdf",
    ]
    for vdf_path in vdf_candidates:
        if not vdf_path.is_file():
            continue
        try:
            text = vdf_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for match in _VDF_PATH_RE.finditer(text):
            raw_dir = match.group("lib").replace("\\\\", "\\").strip()
            if not raw_dir:
                continue
            lib_path = Path(raw_dir)
            key = str(lib_path).lower()
            if key not in seen and lib_path.is_dir():
                seen.add(key)
                libraries.append(lib_path)

    return libraries


def scan_steam_and_local_sources() -> list[DetectedTarget]:
    """Auto-discover installed Antistasi map packs and local Arma 3 missions.

    Inspects the Windows Steam registry + `libraryfolders.vdf` for Antistasi
    Ultimate (`3020755032`), Antistasi Community (`2867537125`), Antistasi
    Plus (`2912941775`), `!Workshop` symlinks, Arma 3 `mpmissions\\`, and
    user Documents `Arma 3\\mpmissions\\`.

    Returns:
        Deduplicated, prioritized list of valid ``DetectedTarget`` items
        (Antistasi map packs first, then local standalone/unpacked missions).
        Never raises when Steam or Arma 3 is absent.
    """
    candidates: list[Path] = []

    steam_root = _get_steam_root_from_registry()
    if steam_root is not None:
        for lib in _parse_steam_library_folders(steam_root):
            # 1. Known Steam Workshop Antistasi map packs
            ws_base = lib / "steamapps" / "workshop" / "content" / "107410"
            for ws_id in ANTISTASI_WORKSHOP_IDS:
                addons_dir = ws_base / ws_id / "addons"
                if addons_dir.is_dir():
                    try:
                        for pbo in sorted(addons_dir.glob("*.pbo")):
                            if "map" in pbo.stem.lower():
                                candidates.append(pbo)
                    except OSError:
                        pass

            # 2. Arma 3 !Workshop & mpmissions directories
            arma_dir = lib / "steamapps" / "common" / "Arma 3"
            if arma_dir.is_dir():
                workshop_link = arma_dir / "!Workshop"
                if workshop_link.is_dir():
                    try:
                        for mod_dir in workshop_link.iterdir():
                            if mod_dir.is_dir() and "antistasi" in mod_dir.name.lower():
                                mod_addons = mod_dir / "addons"
                                if mod_addons.is_dir():
                                    for pbo in sorted(mod_addons.glob("*.pbo")):
                                        if "map" in pbo.stem.lower():
                                            candidates.append(pbo)
                    except OSError:
                        pass

                mpmissions = arma_dir / "mpmissions"
                if mpmissions.is_dir():
                    try:
                        for item in sorted(mpmissions.iterdir()):
                            if item.is_file() and item.suffix.lower() == ".pbo":
                                candidates.append(item)
                            elif item.is_dir() and (item / "mission.sqm").is_file():
                                candidates.append(item)
                    except OSError:
                        pass

    # 3. User Documents Arma 3 mpmissions (Eden / local MP exports)
    user_docs = Path.home() / "Documents"
    for docs_sub in ("Arma 3\\mpmissions", "Arma 3 - Other Profiles"):
        base = user_docs / docs_sub
        if not base.is_dir():
            continue
        try:
            if base.name.lower() == "mpmissions":
                for item in sorted(base.iterdir()):
                    if item.is_file() and item.suffix.lower() == ".pbo":
                        candidates.append(item)
                    elif item.is_dir() and (item / "mission.sqm").is_file():
                        candidates.append(item)
            else:
                for profile_dir in base.iterdir():
                    mp_dir = profile_dir / "mpmissions"
                    if mp_dir.is_dir():
                        for item in sorted(mp_dir.iterdir()):
                            if item.is_file() and item.suffix.lower() == ".pbo":
                                candidates.append(item)
                            elif item.is_dir() and (item / "mission.sqm").is_file():
                                candidates.append(item)
        except OSError:
            continue

    # Deduplicate by resolved canonical path and inspect each candidate.
    seen_paths: set[str] = set()
    results: list[DetectedTarget] = []
    for cand in candidates:
        try:
            resolved_key = str(cand.resolve()).lower()
        except OSError:
            resolved_key = str(cand).lower()
        if resolved_key in seen_paths:
            continue
        seen_paths.add(resolved_key)

        try:
            detected = inspect_source(cand)
        except Exception:
            continue
        if detected.kind != TargetKind.REJECTED:
            results.append(detected)

    # Prioritize Antistasi map packs first, then generic packs, then local missions.
    priority = {
        TargetKind.ANTISTASI_MAPPACK: 0,
        TargetKind.MULTI_MISSION_ADDON: 1,
        TargetKind.STANDALONE_MISSION_PBO: 2,
        TargetKind.UNPACKED_MISSION_DIR: 3,
    }
    results.sort(key=lambda t: (priority.get(t.kind, 99), t.label.lower()))
    return results
