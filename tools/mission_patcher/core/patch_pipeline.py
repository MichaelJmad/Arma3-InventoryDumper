"""Six-stage non-destructive mission patching & clean unpatching orchestrator.

Coordinates the complete headless patching lifecycle:
  - **Stage 0 (Pre-Flight):** Source readability, disk headroom, forbidden
    output zone protection (Workshop / `@Mod\\addons` / source overwrite),
    single-dot Arma 3 filename verification, payload integrity, and custom
    settings pre-validation.
  - **Stage 1 (Inspect):** Target classification (`ANTISTASI_MAPPACK`,
    `MULTI_MISSION_ADDON`, `STANDALONE_MISSION_PBO`, `UNPACKED_MISSION_DIR`).
  - **Stage 2 (Extract / Stage):** Isolated temporary staging copy with raw
    `mission.sqm` passthrough, Antistasi Option B/A include resolution, and
    clean sentinel teardown when upgrading a previously patched mission.
  - **Stage 3 (Config, Payload & Settings):** Injects verified `invd\\` payload,
    bakes optional `invd\\invd_settings.sqf` (leaving mission-root
    `cba_settings.sqf` untouched), splices `description.ext` via the zero-regex
    lexer with all 7 refusal gates, merges `stringtable.xml`, and stamps
    `.invd_patch_manifest.json`.
  - **Stage 4 (Pack):** Writes clean uncompressed `.pbo` (empty `Vers` header,
    valid SHA-1 footer) to hidden sibling temp file `.<name>.invd_tmp_<pid>`.
  - **Stage 5 (Post-Flight Verify & Atomic Commit):** Re-opens `.invd_tmp`
    from disk to verify SHA-1 footer, `mission.sqm` SHA-256 byte-identity,
    config syntax/braces, zero active root-escaping `..\\` includes, all `invd\\`
    assets present & non-zero, and Antistasi `missionGroup` preservation BEFORE
    committing atomically via `os.replace()`.

Safety Guarantee:
    Source archives and directories are strictly read-only. If ANY post-flight
    verification gate fails, the temporary `.invd_tmp` file is immediately
    deleted and the user's destination folder remains untouched.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable, Optional

from core.antistasi import extract_and_prepare_map
from core.detector import (
    CANONICAL_MISSION_PBO_RE,
    build_output_filename,
    inspect_source,
    is_workshop_path,
)
from core.diagnostics import export_diagnostics_report, make_diag
from core.ext_merger import (
    merge_mission_configs,
    strip_all_sentinels_in_dir,
    verify_packed_configs,
)
from core.models import (
    DetectedTarget,
    DiagnosticItem,
    IncludeMode,
    PatchOptions,
    PatchResult,
    PreFlightReport,
    Severity,
    TargetKind,
)
from core.payload_updater import resolve_payload, validate_payload_dir
from core.pbo_codec import (
    PboArchive,
    PboError,
    RAP_BINARY_MAGIC,
    open_pbo,
    pack_pbo,
)
from core.settings_validator import validate_settings_text
from core.stringtable_merger import merge_stringtable, remove_invd_stringtable_package

MANIFEST_FILENAME = ".invd_patch_manifest.json"
MANIFEST_SCHEMA_VERSION = "1.0"
MIN_FREE_SPACE_BUFFER_BYTES = 50 * 1024 * 1024  # 50 MB safety cushion

# Matches `@SomeMod\addons` directories so patcher never writes inside signed mod folders.
_MOD_ADDONS_ZONE_RE = re.compile(
    r"""
    \\@[^\\]+\\addons(?:\\|$)        # Any Arma 3 @Mod\addons folder
    """,
    re.IGNORECASE | re.VERBOSE,
)


def _read_patcher_version() -> str:
    """Read semantic patcher version from `tools/mission_patcher/version.json`."""
    version_file = Path(__file__).resolve().parent.parent / "version.json"
    if version_file.is_file():
        try:
            data = json.loads(version_file.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and data.get("currentVersion"):
                return str(data["currentVersion"])
        except (OSError, json.JSONDecodeError):
            pass
    return "0.1.0-alpha"


def _sha256_file(path: Path) -> str:
    """Compute lowercase hex SHA-256 digest of ``path`` in 1 MB chunks."""
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def build_server_cfg_snippet(template_name: str) -> str:
    """Render a verbatim copy-paste Arma 3 `server.cfg` `class Missions` block.

    # [ARMA GOTCHA]
    # Arma 3's `server.cfg` `template` property MUST omit the `.pbo` extension
    # (e.g. `"Antistasi_ID_Altis.Altis"`, NOT `"Antistasi_ID_Altis.Altis.pbo"`).

    Args:
        template_name: Mission filename without `.pbo` extension.

    Returns:
        Formatted `server.cfg` snippet ready for 1-click clipboard copy.
    """
    clean_template = template_name[:-4] if template_name.lower().endswith(".pbo") else template_name
    return (
        "class Missions {\n"
        "    class Mission1 {\n"
        f'        template = "{clean_template}";\n'
        '        difficulty = "Regular";\n'
        "    };\n"
        "};"
    )


def _check_forbidden_output_zone(
    output_dir: Path,
    output_filename: str,
    source_path: Path,
) -> Optional[str]:
    """Return a human-readable reason if writing to ``output_dir/output_filename`` is forbidden."""
    out_dir_resolved = output_dir.resolve()
    out_file_resolved = (out_dir_resolved / output_filename).resolve()
    src_resolved = source_path.resolve()

    # 1. Block Steam Workshop & !Workshop trees
    if is_workshop_path(out_dir_resolved) or is_workshop_path(out_file_resolved):
        return (
            f"Destination '{out_dir_resolved}' is inside Steam Workshop / !Workshop "
            f"(protected against Steam overwrites and file locks)."
        )

    # 2. Block `@Mod\addons\` folders
    norm_out = str(out_dir_resolved).replace("/", "\\")
    if _MOD_ADDONS_ZONE_RE.search(norm_out):
        return (
            f"Destination '{out_dir_resolved}' is inside a mod '@Mod\\addons' folder "
            f"(protected against .bisign signature breakage)."
        )

    # 3. Block overwriting the input file or writing inside/over input mission folder
    if str(out_file_resolved).lower() == str(src_resolved).lower():
        return (
            f"Destination '{out_file_resolved}' would overwrite the read-only source file."
        )

    if src_resolved.is_dir():
        try:
            out_file_resolved.relative_to(src_resolved)
            return (
                f"Destination '{out_file_resolved}' lies inside the source mission folder."
            )
        except ValueError:
            pass

    return None


def _nearest_existing_dir(path: Path) -> Path:
    """Walk upward until an existing directory is found for `shutil.disk_usage`."""
    cur = path
    while not cur.exists():
        parent = cur.parent
        if parent == cur:
            return cur
        cur = parent
    return cur if cur.is_dir() else cur.parent


def _resolve_effective_payload(
    options: PatchOptions,
) -> tuple[Optional[Path], str, int, list[DiagnosticItem]]:
    """Resolve and validate the `invd/` payload directory for a run."""
    if options.payload_dir is not None:
        p_dir = Path(options.payload_dir)
        # Accept either `<root>/invd` or `<root>` directly if it contains cfgFunctions.hpp
        if (p_dir / "invd").is_dir() and not (p_dir / "cfgFunctions.hpp").is_file():
            p_dir = p_dir / "invd"
        ok, ver, bld, diags = validate_payload_dir(p_dir)
        return (p_dir if ok else None), ver, bld, diags

    config_path = Path(__file__).resolve().parent.parent / "config.json"
    status = resolve_payload(config_path=config_path, allow_network=False)
    return status.payload_dir if status.ready else None, status.version, status.build, status.diagnostics


def _load_custom_settings_text(
    options: PatchOptions,
) -> tuple[Optional[str], list[DiagnosticItem]]:
    """Read custom settings text from inline text or file path if provided."""
    if options.custom_settings_text is not None and options.custom_settings_text.strip():
        return options.custom_settings_text, []
    if options.custom_settings_path is not None:
        settings_file = Path(options.custom_settings_path)
        if not settings_file.is_file():
            return None, [
                make_diag(
                    "INVD-DIAG-320",
                    technical_details=f"Custom settings file not found: '{settings_file}'.",
                )
            ]
        try:
            return settings_file.read_text(encoding="utf-8-sig"), []
        except OSError as exc:
            return None, [
                make_diag(
                    "INVD-DIAG-320",
                    technical_details=f"Unable to read custom settings file: {exc}",
                )
            ]
    return None, []


def _validate_and_normalize_output_name(
    options: PatchOptions,
    target: DetectedTarget,
) -> tuple[str, list[DiagnosticItem]]:
    """Validate explicit `options.output_filename` or construct a default canonical name."""
    raw_name = (options.output_filename or "").strip()
    if not raw_name:
        is_anti = target.kind == TargetKind.ANTISTASI_MAPPACK
        selected = None
        if options.selected_map:
            selected = next(
                (m for m in target.maps if m.folder_name.lower() == options.selected_map.lower()),
                None,
            )
        if selected is None and target.maps:
            selected = target.maps[0]
        stem = selected.template_name if selected else target.path.stem
        world = selected.world_name if selected else "Altis"
        return build_output_filename(stem, world, suffix="_ID", is_antistasi=is_anti)

    if CANONICAL_MISSION_PBO_RE.match(raw_name):
        return raw_name, []

    # Check if filename has illegal dots/spaces/missing extension -> INVD-DIAG-005 FATAL
    # (callers wanting auto-sanitization call build_output_filename directly).
    return raw_name, [
        make_diag(
            "INVD-DIAG-005",
            technical_details=(
                f"Output filename '{raw_name}' does not match Arma 3 single-dot grammar "
                f"'^[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+\\.pbo$'."
            ),
        )
    ]


def run_preflight(options: PatchOptions) -> PreFlightReport:
    """Run non-destructive Stage 0 & Stage 1 checks prior to patching.

    Args:
        options: Configured ``PatchOptions`` describing source, output, map,
            and optional custom settings.

    Returns:
        ``PreFlightReport`` summarizing target metadata, traffic-light checks,
        proceed gate, estimated output filename, and `server.cfg` template name.
    """
    checks: list[DiagnosticItem] = []

    # Stage 1 read-only source inspection
    target = inspect_source(options.source_path)
    checks.extend(target.diagnostics)

    # Output filename verification
    est_name, name_diags = _validate_and_normalize_output_name(options, target)
    checks.extend(name_diags)
    server_template = est_name[:-4] if est_name.lower().endswith(".pbo") else est_name

    # Forbidden output zone check (INVD-DIAG-003)
    forbidden_reason = _check_forbidden_output_zone(
        options.output_dir, est_name, options.source_path
    )
    if forbidden_reason is not None:
        checks.append(make_diag("INVD-DIAG-003", technical_details=forbidden_reason))

    # Overwrite gate (INVD-DIAG-004)
    final_path = Path(options.output_dir) / est_name
    if final_path.exists() and not options.overwrite_existing:
        checks.append(
            make_diag(
                "INVD-DIAG-004",
                technical_details=f"File already exists at '{final_path}' and overwrite_existing=False.",
            )
        )

    # Multi-mission map selection & Option A prefix prerequisite
    estimated_bytes = 0
    if target.kind in (TargetKind.ANTISTASI_MAPPACK, TargetKind.MULTI_MISSION_ADDON):
        if not options.selected_map:
            checks.append(
                make_diag(
                    "INVD-DIAG-204",
                    technical_details="No map selected for multi-mission pack.",
                )
            )
        else:
            matched_map = next(
                (
                    m
                    for m in target.maps
                    if m.folder_name.lower() == options.selected_map.lower()
                ),
                None,
            )
            if matched_map is None:
                checks.append(
                    make_diag(
                        "INVD-DIAG-204",
                        technical_details=(
                            f"Selected map '{options.selected_map}' not found inside "
                            f"'{target.path.name}'."
                        ),
                    )
                )
            else:
                estimated_bytes = matched_map.total_bytes

        if (
            options.include_mode == IncludeMode.VFS_PREFIX_OPTION_A
            and not target.pbo_prefix
        ):
            checks.append(
                make_diag(
                    "INVD-DIAG-108",
                    technical_details=(
                        f"Option A requires an addon 'prefix' in Vers header, "
                        f"but '{target.path.name}' has none."
                    ),
                )
            )
    elif target.maps:
        estimated_bytes = target.maps[0].total_bytes

    # Disk space check (INVD-DIAG-002): require >= 3x mission + 50 MB
    required_bytes = (3 * estimated_bytes) + MIN_FREE_SPACE_BUFFER_BYTES
    try:
        disk_probe = _nearest_existing_dir(Path(options.output_dir).resolve())
        free_bytes = shutil.disk_usage(disk_probe).free
        if free_bytes < required_bytes:
            checks.append(
                make_diag(
                    "INVD-DIAG-002",
                    technical_details=(
                        f"Free space on '{disk_probe}': {free_bytes:,} bytes; "
                        f"required >= {required_bytes:,} bytes."
                    ),
                )
            )
    except OSError:
        pass

    # Payload readiness check (INVD-DIAG-007)
    _payload_dir, _pver, _pbld, payload_diags = _resolve_effective_payload(options)
    checks.extend(payload_diags)

    # Custom settings pre-validation (INVD-DIAG-320 / 321)
    raw_settings, read_diags = _load_custom_settings_text(options)
    checks.extend(read_diags)
    if raw_settings is not None:
        _ok, _parsed, val_diags = validate_settings_text(raw_settings)
        checks.extend(val_diags)

    can_proceed = not any(d.severity == Severity.FATAL for d in checks)
    return PreFlightReport(
        target=target,
        checks=checks,
        can_proceed=can_proceed,
        estimated_output_name=est_name,
        server_cfg_template=server_template,
    )


def _copy_directory_clean(src: Path, dst: Path) -> None:
    """Copy a mission directory into staging, excluding PBO/signature artifacts."""
    dst.mkdir(parents=True, exist_ok=True)
    for root, dirs, files in os.walk(src):
        rel_root = Path(root).relative_to(src)
        target_dir = dst / rel_root
        target_dir.mkdir(parents=True, exist_ok=True)
        for fname in files:
            low = fname.lower()
            if low.endswith((".pbo", ".bisign", ".bak")) or low == "$pboprefix$":
                continue
            shutil.copy2(Path(root) / fname, target_dir / fname)


def _collect_payload_rel_files(payload_dir: Path) -> list[str]:
    """Return every relative file path inside ``payload_dir`` (prefixed `invd\\`)."""
    rels: list[str] = []
    for root, _dirs, files in os.walk(payload_dir):
        for fname in files:
            low = fname.lower()
            if low == "payload_manifest.json" or low.endswith((".bak", ".tmp")):
                continue
            full = Path(root) / fname
            rel = full.relative_to(payload_dir).as_posix().replace("/", "\\")
            rels.append(f"invd\\{rel}")
    return rels


def run_patch(
    options: PatchOptions,
    progress_cb: Optional[Callable[[int, str, float], None]] = None,
) -> PatchResult:
    """Execute the full 6-stage non-destructive mission patching pipeline.

    Args:
        options: Configured ``PatchOptions`` for this patching job.
        progress_cb: Optional progress callback ``(stage_num, message, fraction)``.

    Returns:
        ``PatchResult`` containing commit outcome, cryptographic hashes,
        `server.cfg` snippet, full diagnostic log, redacted debug report, and
        optional `manual_guide_text` if a Stage 3 refusal gate tripped.
    """
    def _emit_progress(stage: int, msg: str, frac: float) -> None:
        if progress_cb is not None:
            try:
                progress_cb(stage, msg, frac)
            except Exception:
                pass

    patcher_version = _read_patcher_version()

    # ------------------------------------------------------------------
    # Stage 0 & Stage 1: Pre-Flight & Source Inspection
    # ------------------------------------------------------------------
    _emit_progress(1, "Running pre-flight safety & mission checks...", 0.10)
    preflight = run_preflight(options)
    diags: list[DiagnosticItem] = list(preflight.checks)
    target = preflight.target
    out_filename = preflight.estimated_output_name
    server_template = preflight.server_cfg_template
    server_snippet = build_server_cfg_snippet(server_template)

    summary_meta: dict[str, Any] = {
        "patcher_version": patcher_version,
        "payload_version": "unknown",
        "source_path": str(options.source_path),
        "target_kind": target.kind.value,
        "selected_map": options.selected_map or (target.maps[0].folder_name if target.maps else "N/A"),
        "include_mode": options.include_mode.value,
        "output_pbo": str(Path(options.output_dir) / out_filename),
        "server_cfg_template": server_template,
        "settings_status": "Default (unmodified)",
        "settings_override_count": 0,
        "settings_sha256": "N/A",
        "config_merge_plan": {},
        "source_sha256": "N/A",
        "mission_sqm_sha256": "N/A",
        "output_sha256": "N/A",
        "output_pbo_sha1": "N/A",
        "output_size_bytes": 0,
    }

    def _fail_result(manual_guide: Optional[str] = None) -> PatchResult:
        report_txt = export_diagnostics_report(diags, summary_meta)
        return PatchResult(
            success=False,
            output_pbo=None,
            unpacked_dir=None,
            output_size_bytes=0,
            output_sha256="",
            server_cfg_template=server_template,
            server_cfg_snippet=server_snippet,
            diagnostics=diags,
            manual_guide_text=manual_guide,
            diagnostics_report_text=report_txt,
            has_warnings=any(d.severity == Severity.WARNING for d in diags),
        )

    if not preflight.can_proceed:
        return _fail_result()

    # Resolve validated payload directory & metadata
    payload_dir, payload_version, payload_build, _pdiags = _resolve_effective_payload(options)
    if payload_dir is None:
        return _fail_result()
    summary_meta["payload_version"] = f"{payload_version} (build {payload_build})"

    # Hash source PBO if it's a single file (useful for upgrade drift tracking)
    source_file_sha256 = (
        _sha256_file(options.source_path) if options.source_path.is_file() else "directory"
    )
    summary_meta["source_sha256"] = source_file_sha256

    # Validate optional custom settings text now so we have canonical SQF ready
    canonical_settings_sqf: Optional[str] = None
    raw_settings_text, _ = _load_custom_settings_text(options)
    if raw_settings_text is not None:
        s_ok, s_data, _s_diags = validate_settings_text(raw_settings_text)
        if not s_ok or s_data is None:
            return _fail_result()
        canonical_settings_sqf = s_data["canonical_sqf"]
        settings_sha = hashlib.sha256(canonical_settings_sqf.encode("utf-8")).hexdigest()
        summary_meta["settings_status"] = "Custom settings baked into invd\\invd_settings.sqf"
        summary_meta["settings_override_count"] = s_data["override_count"]
        summary_meta["settings_sha256"] = settings_sha

    # ------------------------------------------------------------------
    # Stage 2: Extract / Stage Into Isolated Temporary Directory
    # ------------------------------------------------------------------
    _emit_progress(2, "Extracting mission files into isolated staging workspace...", 0.30)

    with tempfile.TemporaryDirectory(prefix="invd_patch_stage_") as tmp_stage_str:
        staging_dir = Path(tmp_stage_str)
        source_sqm_sha256 = ""
        antistasi_mission_group: Optional[str] = None
        option_a_externals: dict[str, str] = {}
        is_antistasi_pack = target.kind == TargetKind.ANTISTASI_MAPPACK

        if target.kind in (TargetKind.ANTISTASI_MAPPACK, TargetKind.MULTI_MISSION_ADDON):
            try:
                src_archive = open_pbo(options.source_path, verify_sha1=False)
            except PboError as exc:
                diags.append(exc.diagnostic)
                return _fail_result()

            prep = extract_and_prepare_map(
                archive=src_archive,
                map_folder=options.selected_map or "",
                staging_dir=staging_dir,
                include_mode=options.include_mode,
                is_antistasi=is_antistasi_pack,
            )
            diags.extend(prep.diagnostics)
            if any(d.severity == Severity.FATAL for d in prep.diagnostics):
                return _fail_result()
            source_sqm_sha256 = prep.source_sqm_sha256
            antistasi_mission_group = prep.mission_group
            option_a_externals = prep.option_a_external_files

        elif target.kind == TargetKind.STANDALONE_MISSION_PBO:
            try:
                src_archive = open_pbo(options.source_path, verify_sha1=False)
                _extracted, ext_diags = src_archive.extract_entries(
                    src_archive.entries, staging_dir, skip_pboprefix=True
                )
                diags.extend(ext_diags)
            except PboError as exc:
                diags.append(exc.diagnostic)
                return _fail_result()

            sqm_file = next(
                (c for c in staging_dir.iterdir() if c.is_file() and c.name.lower() == "mission.sqm"),
                None,
            )
            if sqm_file is None:
                diags.append(make_diag("INVD-DIAG-107", technical_details="No mission.sqm after extract."))
                return _fail_result()
            source_sqm_sha256 = _sha256_file(sqm_file)

        elif target.kind == TargetKind.UNPACKED_MISSION_DIR:
            try:
                _copy_directory_clean(options.source_path, staging_dir)
            except OSError as exc:
                diags.append(
                    make_diag("INVD-DIAG-001", technical_details=f"Failed staging directory: {exc}")
                )
                return _fail_result()

            sqm_file = next(
                (c for c in staging_dir.iterdir() if c.is_file() and c.name.lower() == "mission.sqm"),
                None,
            )
            if sqm_file is None:
                diags.append(make_diag("INVD-DIAG-107", technical_details="No mission.sqm after copy."))
                return _fail_result()
            source_sqm_sha256 = _sha256_file(sqm_file)

        else:
            return _fail_result()

        summary_meta["mission_sqm_sha256"] = source_sqm_sha256

        # Re-patch idempotency teardown: if source already had a manifest, cleanly
        # strip old sentinel blocks, wipe old invd/, and strip old stringtable block!
        prior_manifest = target.already_patched_manifest
        existing_invd_dir = next(
            (c for c in staging_dir.iterdir() if c.is_dir() and c.name.lower() == "invd"),
            None,
        )
        if prior_manifest is not None:
            hinted = list((prior_manifest.get("injected_sentinels") or {}).keys())
            strip_all_sentinels_in_dir(staging_dir, hinted_files=hinted)
            if existing_invd_dir is not None:
                shutil.rmtree(existing_invd_dir, ignore_errors=True)
            remove_invd_stringtable_package(
                staging_dir,
                created_by_patcher=bool(prior_manifest.get("stringtable_created_by_patcher", False)),
            )
            (staging_dir / MANIFEST_FILENAME).unlink(missing_ok=True)
        elif existing_invd_dir is not None:
            # Unmanaged invd\ directory without our manifest -> INVD-DIAG-314 FATAL!
            diags.append(
                make_diag(
                    "INVD-DIAG-314",
                    technical_details=(
                        f"Source mission already contains an unmanaged '{existing_invd_dir.name}\\' "
                        f"directory without '{MANIFEST_FILENAME}'."
                    ),
                )
            )
            return _fail_result()

        # ------------------------------------------------------------------
        # Stage 3: Copy Payload, Bake Settings, Splice Configs & Stringtable
        # ------------------------------------------------------------------
        _emit_progress(3, "Injecting Inventory Dumper payload & merging configs...", 0.55)

        dest_invd = staging_dir / "invd"
        shutil.copytree(
            payload_dir,
            dest_invd,
            ignore=shutil.ignore_patterns("payload_manifest.json", "*.bak", "*.tmp"),
        )

        # Write canonical invd\invd_settings.sqf if custom settings were provided
        # (never mutates mission-root cba_settings.sqf!).
        if canonical_settings_sqf is not None:
            (dest_invd / "invd_settings.sqf").write_text(
                canonical_settings_sqf, encoding="utf-8"
            )

        # Merge description.ext & local includes via zero-regex Arma lexer
        merge_res = merge_mission_configs(
            mission_dir=staging_dir,
            payload_version=payload_version,
            external_files=option_a_externals,
            append_briefing_tag=options.append_briefing_tag,
            mission_label=target.label,
        )
        diags.extend(merge_res.diagnostics)
        summary_meta["config_merge_plan"] = merge_res.merge_plan
        if not merge_res.success:
            return _fail_result(manual_guide=merge_res.manual_guide_text)

        # Merge stringtable.xml (fault-tolerant </Project> insertion + <Original>)
        payload_st_path = next(
            (
                cand
                for cand in (
                    payload_dir / "stringtable_package.xml",
                    payload_dir / "stringtable.xml",
                    payload_dir.parent / "stringtable_package.xml",
                    payload_dir.parent / "stringtable.xml",
                )
                if cand.is_file()
            ),
            None,
        )
        st_result = merge_stringtable(staging_dir, payload_stringtable_path=payload_st_path)
        diags.extend(st_result.diagnostics)

        # Write clean .invd_patch_manifest.json at mission root (strict version isolation).
        manifest_payload = {
            "schema_version": MANIFEST_SCHEMA_VERSION,
            "author": "MichaelJMAD",
            "patcher_version": patcher_version,
            "invd_version": payload_version,
            "invd_build": payload_build,
            "patched_at_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source_name": options.source_path.name,
            "source_sha256": source_file_sha256,
            "mission_sqm_sha256": source_sqm_sha256,
            "target_kind": target.kind.value,
            "selected_map": options.selected_map,
            "include_mode": options.include_mode.value,
            "antistasi_mission_group": antistasi_mission_group,
            "settings_sha256": summary_meta["settings_sha256"],
            "injected_sentinels": merge_res.injection_map,
            "stringtable_created_by_patcher": st_result.created_new,
        }
        (staging_dir / MANIFEST_FILENAME).write_text(
            json.dumps(manifest_payload, indent=2) + "\n", encoding="utf-8"
        )

        # Capture exact expected invd\ file list before packing for Stage 5 check.
        expected_invd_files = _collect_payload_rel_files(dest_invd)

        # ------------------------------------------------------------------
        # Stage 4: Pack Into Hidden Sibling Temp File (Atomic Staging)
        # ------------------------------------------------------------------
        _emit_progress(4, "Sealing new uncompressed Arma 3 .pbo archive...", 0.75)

        out_dir = Path(options.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        final_output_pbo = out_dir / out_filename
        # # [ARMA GOTCHA]
        # Pack into a hidden sibling `.invd_tmp_<pid>` on the SAME filesystem
        # volume so final `os.replace()` is an atomic rename and never leaves a
        # partial `.pbo` if Arma 3 locks the folder or post-flight fails.
        tmp_pbo_path = out_dir / f".{out_filename}.invd_tmp_{os.getpid()}"

        try:
            _count, packed_sha1_hex, packed_sha256_hex = pack_pbo(staging_dir, tmp_pbo_path)
        except PboError as exc:
            tmp_pbo_path.unlink(missing_ok=True)
            diags.append(exc.diagnostic)
            return _fail_result()

        # ------------------------------------------------------------------
        # Stage 5: Post-Flight Verification on `.invd_tmp` BEFORE Commit!
        # ------------------------------------------------------------------
        _emit_progress(5, "Verifying sealed .pbo integrity, mission.sqm & configs...", 0.90)

        post_fatals: list[DiagnosticItem] = []
        try:
            verified_archive = open_pbo(tmp_pbo_path, verify_sha1=True)
            if verified_archive.sha1_footer_hex != packed_sha1_hex:
                post_fatals.append(
                    make_diag(
                        "INVD-DIAG-501",
                        technical_details=(
                            f"Re-read SHA-1 footer {verified_archive.sha1_footer_hex} != "
                            f"packed digest {packed_sha1_hex}."
                        ),
                    )
                )

            # 502: Assert mission.sqm raw-byte SHA-256 identity!
            packed_sqm = verified_archive.get_entry("mission.sqm")
            if packed_sqm is None:
                post_fatals.append(
                    make_diag(
                        "INVD-DIAG-502",
                        technical_details="Packed PBO is missing mission.sqm.",
                    )
                )
            else:
                packed_sqm_sha = hashlib.sha256(
                    verified_archive.read_entry_bytes(packed_sqm)
                ).hexdigest()
                if packed_sqm_sha != source_sqm_sha256:
                    post_fatals.append(
                        make_diag(
                            "INVD-DIAG-502",
                            technical_details=(
                                f"mission.sqm SHA-256 changed: source={source_sqm_sha256}, "
                                f"packed={packed_sqm_sha}."
                            ),
                        )
                    )

            # 503, 504, 507: Config syntax, zero parent escapes, Antistasi missionGroup!
            cfg_verify_diags = verify_packed_configs(
                archive=verified_archive,
                is_antistasi=is_antistasi_pack,
                expected_mission_group=antistasi_mission_group,
                include_mode=options.include_mode,
                option_a_external_files=option_a_externals,
            )
            post_fatals.extend(cfg_verify_diags)

            # 505: Verify every copied invd\ payload file exists & is non-zero bytes!
            for rel_invd in expected_invd_files:
                entry = verified_archive.get_entry(rel_invd)
                if entry is None or entry.uncompressed_size == 0:
                    post_fatals.append(
                        make_diag(
                            "INVD-DIAG-505",
                            technical_details=(
                                f"Required payload asset '{rel_invd}' is missing or 0 bytes "
                                f"inside packed archive."
                            ),
                        )
                    )
                    break

        except PboError as exc:
            post_fatals.append(
                make_diag(
                    "INVD-DIAG-501",
                    technical_details=f"Re-opening packed temp PBO failed: {exc}",
                )
            )

        if post_fatals:
            diags.extend(post_fatals)
            tmp_pbo_path.unlink(missing_ok=True)
            return _fail_result()

        # Atomic commit: rename verified temp PBO to final destination!
        try:
            os.replace(tmp_pbo_path, final_output_pbo)
        except OSError as exc:
            tmp_pbo_path.unlink(missing_ok=True)
            diags.append(
                make_diag(
                    "INVD-DIAG-401",
                    technical_details=f"Atomic os.replace() failed: {exc}",
                )
            )
            return _fail_result()

        # Optional sibling unpacked mission copy (e.g., for Eden Editor inspection)
        unpacked_out: Optional[Path] = None
        if options.keep_unpacked_copy:
            unpacked_target = out_dir / server_template
            if unpacked_target.exists():
                if options.overwrite_existing:
                    shutil.rmtree(unpacked_target, ignore_errors=True)
            if not unpacked_target.exists():
                shutil.copytree(staging_dir, unpacked_target)
                unpacked_out = unpacked_target

        final_size = final_output_pbo.stat().st_size
        summary_meta["output_sha256"] = packed_sha256_hex
        summary_meta["output_pbo_sha1"] = packed_sha1_hex
        summary_meta["output_size_bytes"] = final_size

        diags.append(
            make_diag(
                "INVD-DIAG-506",
                technical_details=(
                    f"Committed '{final_output_pbo.name}' ({final_size:,} bytes) | "
                    f"PBO SHA-1={packed_sha1_hex} | "
                    f"mission.sqm SHA-256={source_sqm_sha256}."
                ),
            )
        )
        _emit_progress(6, "Patched mission sealed & verified!", 1.0)

        report_txt = export_diagnostics_report(diags, summary_meta)
        return PatchResult(
            success=True,
            output_pbo=final_output_pbo,
            unpacked_dir=unpacked_out,
            output_size_bytes=final_size,
            output_sha256=packed_sha256_hex,
            server_cfg_template=server_template,
            server_cfg_snippet=server_snippet,
            diagnostics=diags,
            manual_guide_text=None,
            diagnostics_report_text=report_txt,
            has_warnings=any(d.severity == Severity.WARNING for d in diags),
        )


def _derive_unpatched_filename(patched_pbo: Path) -> str:
    """Derive a clean non-destructive unpatched `.pbo` filename from a patched `.pbo`."""
    stem = patched_pbo.stem
    if "." in stem:
        template, world = stem.rsplit(".", 1)
    else:
        template, world = stem, "Altis"

    # Strip `_ID` discriminator if present (e.g., `Antistasi_ID_Altis` -> `Antistasi_Altis`
    # or `KP_Liberation_ID` -> `KP_Liberation`).
    cleaned = re.sub(r"_ID(?=_|$)", "", template, count=1, flags=re.IGNORECASE)
    if cleaned.lower() == template.lower() or not cleaned:
        cleaned = f"{template}_unpatched"
    return f"{cleaned}.{world}.pbo"


def run_unpatch(patched_pbo: Path, output_dir: Path) -> PatchResult:
    """Cleanly strip Inventory Dumper from a patched `.pbo` into a brand-new copy.

    Removes all `INVD_PATCHER_START/END` sentinel blocks from `description.ext`
    and local `.hpp` headers, deletes the `invd\\` payload directory and
    `.invd_patch_manifest.json`, removes `<Package name="InventoryDumper">` from
    `stringtable.xml`, and seals a fresh verified `.pbo` atomically without ever
    modifying ``patched_pbo`` in place.

    Args:
        patched_pbo: Path to an existing patched mission `.pbo`.
        output_dir: Safe destination folder for the restored clean `.pbo`.

    Returns:
        ``PatchResult`` describing the restored archive and cryptographic hashes.
    """
    src_pbo = Path(patched_pbo)
    out_dir = Path(output_dir)
    out_name = _derive_unpatched_filename(src_pbo)
    server_template = out_name[:-4] if out_name.lower().endswith(".pbo") else out_name
    server_snippet = build_server_cfg_snippet(server_template)
    diags: list[DiagnosticItem] = []

    def _fail() -> PatchResult:
        report_txt = export_diagnostics_report(
            diags,
            {
                "patcher_version": _read_patcher_version(),
                "source_path": str(src_pbo),
                "target_kind": "unpatch",
                "output_pbo": str(out_dir / out_name),
                "server_cfg_template": server_template,
            },
        )
        return PatchResult(
            success=False,
            output_pbo=None,
            unpacked_dir=None,
            output_size_bytes=0,
            output_sha256="",
            server_cfg_template=server_template,
            server_cfg_snippet=server_snippet,
            diagnostics=diags,
            diagnostics_report_text=report_txt,
            has_warnings=any(d.severity == Severity.WARNING for d in diags),
        )

    forbidden = _check_forbidden_output_zone(out_dir, out_name, src_pbo)
    if forbidden is not None:
        diags.append(make_diag("INVD-DIAG-003", technical_details=forbidden))
        return _fail()

    try:
        archive = open_pbo(src_pbo, verify_sha1=True)
    except PboError as exc:
        diags.append(exc.diagnostic)
        return _fail()

    diags.extend(archive.diagnostics)

    with tempfile.TemporaryDirectory(prefix="invd_unpatch_") as tmp_str:
        staging_dir = Path(tmp_str)
        try:
            archive.extract_entries(archive.entries, staging_dir, skip_pboprefix=True)
        except PboError as exc:
            diags.append(exc.diagnostic)
            return _fail()

        sqm_file = next(
            (c for c in staging_dir.iterdir() if c.is_file() and c.name.lower() == "mission.sqm"),
            None,
        )
        if sqm_file is None:
            diags.append(
                make_diag("INVD-DIAG-107", technical_details="No mission.sqm inside archive.")
            )
            return _fail()
        source_sqm_sha256 = _sha256_file(sqm_file)

        # Read manifest if present for exact cleanup hints.
        manifest_path = staging_dir / MANIFEST_FILENAME
        manifest_data: dict[str, Any] = {}
        if manifest_path.is_file():
            try:
                parsed = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
                if isinstance(parsed, dict):
                    manifest_data = parsed
            except (OSError, json.JSONDecodeError):
                pass

        hinted_files = list((manifest_data.get("injected_sentinels") or {}).keys())
        strip_all_sentinels_in_dir(staging_dir, hinted_files=hinted_files)

        invd_dir = next(
            (c for c in staging_dir.iterdir() if c.is_dir() and c.name.lower() == "invd"),
            None,
        )
        if invd_dir is not None:
            shutil.rmtree(invd_dir, ignore_errors=True)

        remove_invd_stringtable_package(
            staging_dir,
            created_by_patcher=bool(manifest_data.get("stringtable_created_by_patcher", False)),
        )
        manifest_path.unlink(missing_ok=True)

        # Pack to sibling temp file and post-flight verify SHA-1 & mission.sqm SHA-256.
        out_dir.mkdir(parents=True, exist_ok=True)
        final_pbo = out_dir / out_name
        tmp_pbo = out_dir / f".{out_name}.invd_tmp_{os.getpid()}"

        try:
            _count, sha1_hex, sha256_hex = pack_pbo(staging_dir, tmp_pbo)
            verified = open_pbo(tmp_pbo, verify_sha1=True)
            v_sqm = verified.get_entry("mission.sqm")
            if v_sqm is None or hashlib.sha256(verified.read_entry_bytes(v_sqm)).hexdigest() != source_sqm_sha256:
                tmp_pbo.unlink(missing_ok=True)
                diags.append(
                    make_diag(
                        "INVD-DIAG-502",
                        technical_details="Unpatched mission.sqm SHA-256 verification failed.",
                    )
                )
                return _fail()
            os.replace(tmp_pbo, final_pbo)
        except (PboError, OSError) as exc:
            tmp_pbo.unlink(missing_ok=True)
            diags.append(
                make_diag("INVD-DIAG-401", technical_details=f"Unpatch pack/commit failed: {exc}")
            )
            return _fail()

        final_size = final_pbo.stat().st_size
        diags.append(
            make_diag(
                "INVD-DIAG-506",
                technical_details=(
                    f"Cleanly unpatched '{src_pbo.name}' -> '{final_pbo.name}' "
                    f"({final_size:,} bytes, mission.sqm SHA-256={source_sqm_sha256})."
                ),
            )
        )
        report_txt = export_diagnostics_report(
            diags,
            {
                "patcher_version": _read_patcher_version(),
                "source_path": str(src_pbo),
                "target_kind": "unpatch",
                "output_pbo": str(final_pbo),
                "server_cfg_template": server_template,
                "mission_sqm_sha256": source_sqm_sha256,
                "output_sha256": sha256_hex,
                "output_pbo_sha1": sha1_hex,
                "output_size_bytes": final_size,
            },
        )
        return PatchResult(
            success=True,
            output_pbo=final_pbo,
            unpacked_dir=None,
            output_size_bytes=final_size,
            output_sha256=sha256_hex,
            server_cfg_template=server_template,
            server_cfg_snippet=server_snippet,
            diagnostics=diags,
            manual_guide_text=None,
            diagnostics_report_text=report_txt,
            has_warnings=any(d.severity == Severity.WARNING for d in diags),
        )
