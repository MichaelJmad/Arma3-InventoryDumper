"""Antistasi and multi-mission addon map extractor & parent-include resolver.

Extracts a single map subfolder (e.g., `Antistasi_Altis.Altis`) from a signed
multi-mission addon `.pbo` (such as `maps.pbo` or `a3a_maps.pbo`) into an
isolated standalone mission staging directory.

Implements both approved include-resolution modes:
  - **Option B (Primary Default — Self-Contained Mission Bundling):**
    Copies parent-referenced headers (`MissionDescription\\*`,
    `script_component.hpp`, etc.) into the staging root with exact PBO-table
    casing, rewrites `..\\missionDescription\\` -> `MissionDescription\\` (fixing
    Linux case-sensitivity mismatches), leaves external `\\x\\A3A\\addons\\core\\...`
    includes untouched so `VERSION_AR` stays dynamically synced with `core.pbo`,
    and preserves `Pictures\\Mission\\*`, raw `mission.sqm`, and `missionGroup`.
  - **Option A (Documented Experimental Fallback — Addon VFS Prefix Rewrite):**
    Rewrites `..\\...` in `description.ext` to `\\<pbo_prefix>\\<exact_cased_rel>`
    without bundling `MissionDescription\\`.

Safety Guarantee:
    Strictly reads from the source `.pbo` and writes ONLY inside the caller's
    isolated temporary `staging_dir`. `mission.sqm` is always written as raw
    untouched bytes and its SHA-256 digest is returned for post-flight verification.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Optional

from core.diagnostics import make_diag
from core.models import DiagnosticItem, IncludeMode
from core.pbo_codec import PboArchive, PboEntry, PboError, RAP_BINARY_MAGIC

# Active `#include "..."` matcher applied only outside comments.
_INCLUDE_DIRECTIVE_RE = re.compile(
    r"""
    (?P<lead>^[ \t]*\#[ \t]*include[ \t]+)   # Preprocessor include directive prefix
    (?P<quote>["<])                          # Opening path delimiter
    (?P<path>[^">\r\n]+)                     # Included file path
    (?P<endquote>[">])                       # Closing path delimiter
    """,
    re.MULTILINE | re.VERBOSE,
)

# Extracts `missionGroup = "AntistasiUltimate";` from master.hpp / description.ext.
_MISSION_GROUP_RE = re.compile(
    r"""
    \bmissionGroup\s*=\s*"(?P<group>[^"]+)"\s*;
    """,
    re.IGNORECASE | re.VERBOSE,
)


@dataclass
class AntistasiPrepareResult:
    """Metadata produced after extracting and preparing a map-pack mission.

    Attributes:
        source_sqm_sha256: Lowercase hex SHA-256 of raw `mission.sqm` bytes.
        is_binary_sqm: True if `mission.sqm` starts with `\\x00raP`.
        mission_group: Detected Antistasi `missionGroup` string (e.g.,
            `"AntistasiUltimate"`), or ``None`` if absent.
        bundled_parent_files: List of parent-directory relative paths bundled
            into staging root (Option B).
        option_a_external_files: Map of rewritten external VFS paths to their
            decoded source text (Option A), enabling downstream `CfgRemoteExec`
            and `missionGroup` auditing.
        diagnostics: Ordered diagnostics emitted during map extraction/prep.
    """

    source_sqm_sha256: str
    is_binary_sqm: bool
    mission_group: Optional[str] = None
    bundled_parent_files: list[str] = field(default_factory=list)
    option_a_external_files: dict[str, str] = field(default_factory=dict)
    diagnostics: list[DiagnosticItem] = field(default_factory=list)


def _find_comment_ranges(text: str) -> list[tuple[int, int]]:
    """Return `(start, end)` spans of `//` and `/* */` comments honoring Arma `""` strings."""
    ranges: list[tuple[int, int]] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            i += 1
            while i < n:
                if text[i] == '"':
                    if i + 1 < n and text[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            start = i
            nl = text.find("\n", i + 2)
            end = n if nl == -1 else nl
            ranges.append((start, end))
            i = end + 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            start = i
            close = text.find("*/", i + 2)
            end = n if close == -1 else close + 2
            ranges.append((start, end))
            i = end
            continue
        i += 1
    return ranges


def _is_inside_ranges(offset: int, ranges: list[tuple[int, int]]) -> bool:
    """Return True if character ``offset`` falls inside any `(start, end)` span."""
    for start, end in ranges:
        if start <= offset < end:
            return True
        if start > offset:
            break
    return False


def _resolve_relative_pbo_path(current_pbo_dir: str, include_path: str) -> Optional[str]:
    """Resolve a relative Arma `#include` path against ``current_pbo_dir``.

    Returns normalized backslash PBO path, or ``None`` if it escapes above PBO root.
    """
    base_parts = [p for p in current_pbo_dir.replace("\\", "/").split("/") if p]
    rel_parts = [p for p in include_path.replace("\\", "/").split("/") if p and p != "."]

    stack = list(base_parts)
    for seg in rel_parts:
        if seg == "..":
            if not stack:
                return None
            stack.pop()
        else:
            stack.append(seg)

    return "\\".join(stack)


def _strip_comments_for_regex(text: str) -> str:
    """Blank out comment spans with spaces so regex searches ignore comments."""
    ranges = _find_comment_ranges(text)
    if not ranges:
        return text
    chars = list(text)
    for start, end in ranges:
        for idx in range(start, end):
            if chars[idx] not in ("\r", "\n"):
                chars[idx] = " "
    return "".join(chars)


def extract_mission_group(text: str) -> Optional[str]:
    """Extract `missionGroup = "...";` from active (non-commented) config text."""
    clean = _strip_comments_for_regex(text)
    match = _MISSION_GROUP_RE.search(clean)
    return match.group("group") if match else None


def extract_and_prepare_map(
    archive: PboArchive,
    map_folder: str,
    staging_dir: Path,
    include_mode: IncludeMode = IncludeMode.BUNDLE_OPTION_B,
    is_antistasi: bool = True,
) -> AntistasiPrepareResult:
    """Extract a map from a multi-mission `.pbo` and resolve parent `#include`s.

    # [ARMA GOTCHA]
    # Real Antistasi Ultimate `maps.pbo` embeds three traps verified empirically:
    #   1. `description.ext` uses `#include "..\\missionDescription\\master.hpp"`
    #      with lowercase `m`, while the PBO table stores `MissionDescription\\`
    #      (crashing Linux dedicated servers unless normalized to exact casing!).
    #   2. `MissionDescription\\master.hpp` itself traverses up via
    #      `#include "..\\script_component.hpp"` -> `\\x\\A3A\\addons\\core\\...`.
    #   3. Every map folder also contains `mapInfo.hpp` with
    #      `#include "..\\BuildObjectsList.hpp"` — an addon build artifact NOT
    #      included by `description.ext` that must be safely ignored (`INVD-DIAG-312`).

    Args:
        archive: Opened read-only multi-mission ``PboArchive``.
        map_folder: Exact (or case-insensitive) map subfolder name inside archive.
        staging_dir: Isolated temporary directory where standalone mission is staged.
        include_mode: ``BUNDLE_OPTION_B`` (default) or ``VFS_PREFIX_OPTION_A``.
        is_antistasi: True for Antistasi packs (enables `missionGroup` tracking).

    Returns:
        ``AntistasiPrepareResult`` containing raw `mission.sqm` SHA-256,
        detected `missionGroup`, bundled file inventory, and diagnostics.
    """
    diags: list[DiagnosticItem] = []

    # 1. Locate all entries belonging to the requested map folder.
    folder_low = map_folder.replace("/", "\\").strip("\\").lower()
    map_entries: list[PboEntry] = []
    exact_map_folder: Optional[str] = None
    for entry in archive.entries:
        parts = entry.filename.split("\\")
        if len(parts) >= 2 and parts[0].lower() == folder_low:
            if exact_map_folder is None:
                exact_map_folder = parts[0]
            map_entries.append(entry)

    if not map_entries or exact_map_folder is None:
        diags.append(
            make_diag(
                "INVD-DIAG-204",
                technical_details=(
                    f"Map folder '{map_folder}' was not found inside '{archive.path.name}'."
                ),
            )
        )
        return AntistasiPrepareResult(
            source_sqm_sha256="",
            is_binary_sqm=False,
            diagnostics=diags,
        )

    # 2. Extract the entire `<MapDir>\*` tree intact (including Pictures\Mission\*
    #    and raw-byte binary/plaintext mission.sqm!).
    try:
        _extracted, extract_diags = archive.extract_entries(
            map_entries,
            staging_dir,
            strip_prefix=exact_map_folder,
            skip_pboprefix=True,
        )
        diags.extend(extract_diags)
    except PboError as exc:
        diags.append(exc.diagnostic)
        return AntistasiPrepareResult(
            source_sqm_sha256="",
            is_binary_sqm=False,
            diagnostics=diags,
        )

    # Hash raw mission.sqm immediately after extraction for post-flight verification.
    sqm_file: Optional[Path] = None
    for child in staging_dir.iterdir():
        if child.is_file() and child.name.lower() == "mission.sqm":
            sqm_file = child
            break

    if sqm_file is None:
        diags.append(
            make_diag(
                "INVD-DIAG-107",
                technical_details=f"Extracted map '{exact_map_folder}' lacks mission.sqm.",
            )
        )
        return AntistasiPrepareResult(
            source_sqm_sha256="",
            is_binary_sqm=False,
            diagnostics=diags,
        )

    sqm_bytes = sqm_file.read_bytes()
    sqm_sha256 = hashlib.sha256(sqm_bytes).hexdigest()
    is_bin_sqm = sqm_bytes.startswith(RAP_BINARY_MAGIC)
    if is_bin_sqm:
        diags.append(
            make_diag(
                "INVD-DIAG-110",
                technical_details=(
                    f"Map '{exact_map_folder}' uses binarized raP mission.sqm "
                    f"(SHA-256={sqm_sha256[:16]}...)."
                ),
            )
        )

    # Locate description.ext case-insensitively inside staging_dir.
    desc_path: Optional[Path] = None
    for child in staging_dir.iterdir():
        if child.is_file() and child.name.lower() == "description.ext":
            desc_path = child
            break

    if desc_path is None:
        return AntistasiPrepareResult(
            source_sqm_sha256=sqm_sha256,
            is_binary_sqm=is_bin_sqm,
            diagnostics=diags,
        )

    desc_raw = desc_path.read_bytes()
    if desc_raw.startswith(RAP_BINARY_MAGIC):
        # Leave binarized description.ext for Stage 3's INVD-DIAG-309 gate.
        return AntistasiPrepareResult(
            source_sqm_sha256=sqm_sha256,
            is_binary_sqm=is_bin_sqm,
            diagnostics=diags,
        )

    desc_text = desc_raw.decode("utf-8-sig", errors="replace")
    desc_has_bom = desc_raw.startswith(b"\xef\xbb\xbf")

    # 3. Inspect non-entrypoint mapInfo.hpp addon build artifact (INVD-DIAG-312).
    map_info_path = next(
        (c for c in staging_dir.iterdir() if c.is_file() and c.name.lower() == "mapinfo.hpp"),
        None,
    )
    if map_info_path is not None:
        clean_desc = _strip_comments_for_regex(desc_text).lower()
        if "mapinfo.hpp" not in clean_desc:
            map_info_text = map_info_path.read_text(encoding="utf-8", errors="replace")
            if "..\\" in map_info_text or "../" in map_info_text:
                diags.append(
                    make_diag(
                        "INVD-DIAG-312",
                        technical_details=(
                            f"Ignored non-entrypoint '{map_info_path.name}' "
                            f"(references parent addon build files, not included by description.ext)."
                        ),
                    )
                )

    # Option A prerequisite check: must have non-empty addon Vers prefix.
    if include_mode == IncludeMode.VFS_PREFIX_OPTION_A and not archive.prefix:
        diags.append(
            make_diag(
                "INVD-DIAG-108",
                technical_details=(
                    f"Option A requested on '{archive.path.name}', but Vers header "
                    f"defines no 'prefix' property."
                ),
            )
        )
        return AntistasiPrepareResult(
            source_sqm_sha256=sqm_sha256,
            is_binary_sqm=is_bin_sqm,
            diagnostics=diags,
        )

    # 4. Crawl active `#include`s in description.ext and resolve parent escapes.
    bundled_files: list[str] = []
    bundled_lower_set: set[str] = set()
    option_a_externals: dict[str, str] = {}
    case_normalized_notes: list[str] = []
    detected_mission_group: Optional[str] = extract_mission_group(desc_text)

    def _bundle_pbo_entry(target_entry: PboEntry) -> Optional[Path]:
        """Copy a parent PBO entry into staging_dir preserving exact PBO casing."""
        low = target_entry.filename.lower()
        dest_file = staging_dir / Path(*target_entry.filename.split("\\"))
        if low in bundled_lower_set:
            return dest_file
        try:
            raw = archive.read_entry_bytes(target_entry)
        except PboError as exc:
            diags.append(exc.diagnostic)
            return None
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        dest_file.write_bytes(raw)
        bundled_lower_set.add(low)
        bundled_files.append(target_entry.filename)
        return dest_file

    def _bundle_whole_parent_folder(folder_name: str) -> None:
        """Copy sibling files inside a referenced parent folder (e.g. MissionDescription\\)."""
        prefix_low = folder_name.rstrip("\\").lower() + "\\"
        for entry in archive.entries:
            if entry.filename.lower().startswith(prefix_low):
                _bundle_pbo_entry(entry)

    # Rewrite parent-escaping `#include` lines inside description.ext.
    comment_ranges = _find_comment_ranges(desc_text)
    edits: list[tuple[int, int, str]] = []
    crawl_queue: list[tuple[str, Path, list[str]]] = []  # (pbo_rel_path, disk_path, stack)

    for match in _INCLUDE_DIRECTIVE_RE.finditer(desc_text):
        if _is_inside_ranges(match.start(), comment_ranges):
            continue

        inc_path = match.group("path").strip()
        # Leave absolute addon VFS includes (e.g., \x\A3A\addons\core\...) untouched!
        if inc_path.startswith(("\\", "/")):
            continue

        norm_inc = inc_path.replace("/", "\\")
        if not norm_inc.startswith("..\\") and "\\..\\" not in norm_inc:
            # Local include within map folder; queue if present on disk.
            local_target = staging_dir / Path(*norm_inc.split("\\"))
            if local_target.is_file():
                crawl_queue.append(
                    (f"{exact_map_folder}\\{norm_inc}", local_target, ["description.ext"])
                )
            continue

        # Parent-escaping relative include (e.g. `..\missionDescription\master.hpp`).
        resolved_pbo_rel = _resolve_relative_pbo_path(exact_map_folder, norm_inc)
        if not resolved_pbo_rel:
            diags.append(
                make_diag(
                    "INVD-DIAG-205",
                    technical_details=(
                        f"Include '{inc_path}' in description.ext escapes above PBO root."
                    ),
                )
            )
            continue

        pbo_entry = archive.get_entry(resolved_pbo_rel)
        if pbo_entry is None:
            diags.append(
                make_diag(
                    "INVD-DIAG-205",
                    technical_details=(
                        f"Parent include '{inc_path}' (resolved to '{resolved_pbo_rel}') "
                        f"not found inside '{archive.path.name}'."
                    ),
                )
            )
            continue

        exact_rel = pbo_entry.filename  # Exact PBO-table casing (Linux-safe!)
        if exact_rel != resolved_pbo_rel:
            case_normalized_notes.append(f"'{resolved_pbo_rel}' -> '{exact_rel}'")

        if include_mode == IncludeMode.BUNDLE_OPTION_B:
            # Bundle the referenced header AND its sibling parent folder if any
            # (e.g., all 8 files in MissionDescription\).
            if "\\" in exact_rel:
                parent_dir_name = exact_rel.split("\\", 1)[0]
                _bundle_whole_parent_folder(parent_dir_name)
            dest_disk = _bundle_pbo_entry(pbo_entry)
            if dest_disk is not None:
                crawl_queue.append((exact_rel, dest_disk, ["description.ext", exact_rel.lower()]))

            # Rewrite `..\missionDescription\master.hpp` -> `MissionDescription\master.hpp`.
            edits.append((match.start("path"), match.end("path"), exact_rel))
        else:
            # Option A: Rewrite `..\missionDescription\master.hpp` ->
            # `\x\A3A\addons\maps\MissionDescription\master.hpp`.
            vfs_path = f"\\{archive.prefix.strip(chr(92))}\\{exact_rel}"
            edits.append((match.start("path"), match.end("path"), vfs_path))

            # Read external header tree in memory so Stage 3 & Stage 5 can audit
            # `missionGroup`, `CfgRemoteExec`, and external class collisions (`304`).
            _audit_option_a_external(
                archive,
                pbo_entry,
                vfs_path,
                option_a_externals,
                diags,
            )
            for ext_text in option_a_externals.values():
                mg = extract_mission_group(ext_text)
                if mg and not detected_mission_group:
                    detected_mission_group = mg

    # Apply byte-span rewrites to description.ext in reverse offset order.
    if edits:
        updated = desc_text
        for start, end, replacement in sorted(edits, key=lambda e: e[0], reverse=True):
            updated = updated[:start] + replacement + updated[end:]
        out_desc_bytes = (b"\xef\xbb\xbf" if desc_has_bom else b"") + updated.encode("utf-8")
        desc_path.write_bytes(out_desc_bytes)

    # 5. Recursively crawl bundled parent headers under Option B so nested includes
    #    (such as MissionDescription\master.hpp -> `..\script_component.hpp`) are
    #    also bundled with exact PBO-table casing!
    if include_mode == IncludeMode.BUNDLE_OPTION_B:
        visited: set[str] = set()
        while crawl_queue:
            cur_pbo_rel, cur_disk_path, stack = crawl_queue.pop(0)
            cur_low = cur_pbo_rel.lower()
            if cur_low in visited:
                continue
            visited.add(cur_low)

            try:
                cur_raw = cur_disk_path.read_bytes()
            except OSError:
                continue
            if cur_raw.startswith(RAP_BINARY_MAGIC):
                continue

            cur_text = cur_raw.decode("utf-8-sig", errors="replace")
            cur_has_bom = cur_raw.startswith(b"\xef\xbb\xbf")

            mg = extract_mission_group(cur_text)
            if mg and not detected_mission_group:
                detected_mission_group = mg

            cur_dir_pbo = (
                cur_pbo_rel.rsplit("\\", 1)[0] if "\\" in cur_pbo_rel else ""
            )
            cur_comments = _find_comment_ranges(cur_text)
            cur_edits: list[tuple[int, int, str]] = []

            for inc_m in _INCLUDE_DIRECTIVE_RE.finditer(cur_text):
                if _is_inside_ranges(inc_m.start(), cur_comments):
                    continue
                inc_path = inc_m.group("path").strip()
                # External addon VFS includes (e.g., \x\A3A\addons\core\...) stay untouched!
                if inc_path.startswith(("\\", "/")):
                    continue

                norm_inc = inc_path.replace("/", "\\")
                resolved = _resolve_relative_pbo_path(cur_dir_pbo, norm_inc)
                if not resolved:
                    diags.append(
                        make_diag(
                            "INVD-DIAG-205",
                            technical_details=(
                                f"Nested include '{inc_path}' inside '{cur_pbo_rel}' "
                                f"escapes above PBO root."
                            ),
                        )
                    )
                    continue

                res_low = resolved.lower()
                if res_low in stack:
                    diags.append(
                        make_diag(
                            "INVD-DIAG-310",
                            technical_details=(
                                f"Circular #include cycle: {' -> '.join(stack + [res_low])}."
                            ),
                        )
                    )
                    continue

                target_entry = archive.get_entry(resolved)
                if target_entry is None:
                    # Might already exist locally inside staging_dir (from map folder).
                    disk_candidate = staging_dir / Path(*resolved.split("\\"))
                    if disk_candidate.is_file():
                        crawl_queue.append((resolved, disk_candidate, stack + [res_low]))
                        continue
                    diags.append(
                        make_diag(
                            "INVD-DIAG-205",
                            technical_details=(
                                f"Nested include '{inc_path}' referenced by '{cur_pbo_rel}' "
                                f"(resolved '{resolved}') not found in '{archive.path.name}'."
                            ),
                        )
                    )
                    continue

                # Check casing normalization relative to current file.
                exact_target = target_entry.filename
                if exact_target != resolved:
                    # Recompute relative path with exact casing from cur_dir_pbo.
                    rel_exact = _relative_windows_path(cur_dir_pbo, exact_target)
                    if rel_exact != norm_inc:
                        case_normalized_notes.append(f"'{norm_inc}' -> '{rel_exact}'")
                        cur_edits.append((inc_m.start("path"), inc_m.end("path"), rel_exact))

                dest_disk = _bundle_pbo_entry(target_entry)
                if dest_disk is not None:
                    crawl_queue.append((exact_target, dest_disk, stack + [res_low]))

            if cur_edits:
                updated_cur = cur_text
                for s_off, e_off, rep in sorted(cur_edits, key=lambda e: e[0], reverse=True):
                    updated_cur = updated_cur[:s_off] + rep + updated_cur[e_off:]
                cur_disk_path.write_bytes(
                    (b"\xef\xbb\xbf" if cur_has_bom else b"") + updated_cur.encode("utf-8")
                )

    if case_normalized_notes:
        diags.append(
            make_diag(
                "INVD-DIAG-313",
                technical_details=(
                    "Normalized include path casing for Linux dedicated servers: "
                    + ", ".join(dict.fromkeys(case_normalized_notes))
                ),
            )
        )

    return AntistasiPrepareResult(
        source_sqm_sha256=sqm_sha256,
        is_binary_sqm=is_bin_sqm,
        mission_group=detected_mission_group,
        bundled_parent_files=bundled_files,
        option_a_external_files=option_a_externals,
        diagnostics=diags,
    )


def _relative_windows_path(from_dir: str, to_file: str) -> str:
    """Compute a Windows backslash relative path from ``from_dir`` to ``to_file``."""
    from_parts = [p for p in from_dir.replace("\\", "/").split("/") if p]
    to_parts = [p for p in to_file.replace("\\", "/").split("/") if p]

    common = 0
    while (
        common < len(from_parts)
        and common < len(to_parts)
        and from_parts[common].lower() == to_parts[common].lower()
    ):
        common += 1

    ups = [".."] * (len(from_parts) - common)
    downs = to_parts[common:]
    return "\\".join(ups + downs)


def _audit_option_a_external(
    archive: PboArchive,
    root_entry: PboEntry,
    vfs_key: str,
    externals_out: dict[str, str],
    diags: list[DiagnosticItem],
) -> None:
    """Recursively read external headers inside ``archive`` for Option A auditing."""
    queue: list[tuple[PboEntry, str]] = [(root_entry, vfs_key)]
    visited: set[str] = set()

    while queue:
        entry, key = queue.pop(0)
        low = entry.filename.lower()
        if low in visited:
            continue
        visited.add(low)

        try:
            raw = archive.read_entry_bytes(entry)
        except PboError as exc:
            diags.append(exc.diagnostic)
            continue
        if raw.startswith(RAP_BINARY_MAGIC):
            continue

        text = raw.decode("utf-8-sig", errors="replace")
        externals_out[key] = text

        cur_dir = entry.filename.rsplit("\\", 1)[0] if "\\" in entry.filename else ""
        comments = _find_comment_ranges(text)
        for match in _INCLUDE_DIRECTIVE_RE.finditer(text):
            if _is_inside_ranges(match.start(), comments):
                continue
            inc_path = match.group("path").strip()
            if inc_path.startswith(("\\", "/")):
                continue
            resolved = _resolve_relative_pbo_path(cur_dir, inc_path)
            if not resolved:
                continue
            child = archive.get_entry(resolved)
            if child is not None:
                child_vfs = f"\\{archive.prefix.strip(chr(92))}\\{child.filename}"
                queue.append((child, child_vfs))
