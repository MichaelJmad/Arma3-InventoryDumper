"""Dual GUI and headless CLI entry point for the Inventory Dumper Mission Patcher.

Launches the 4-step CustomTkinter desktop wizard by default (when started with
no ``--cli`` flag) or executes the full non-destructive mission patching and
unpatching pipeline cleanly from the command line for dedicated server hosts
and automation scripts.

Safety Guarantee:
    Source mission ``.pbo`` files, unpacked mission folders, and Steam Workshop
    mods are treated strictly as read-only inputs. Patched or unpatched outputs
    are always written as brand-new files via atomic verification swaps.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import argparse
import inspect
import json
import sys
from pathlib import Path
from typing import Any, Sequence

# ==============================================================================
# BOOTSTRAP PATHS & PYINSTALLER RESOURCE HELPER
# ==============================================================================


def _ensure_package_root_on_path() -> Path:
    """Add the ``mission_patcher`` root directory to ``sys.path`` if needed.

    Returns:
        Resolved base directory for source execution or PyInstaller ``_MEIPASS``.
    """
    frozen_base = getattr(sys, "_MEIPASS", None)
    base_dir = Path(frozen_base) if frozen_base else Path(__file__).resolve().parent
    base_str = str(base_dir)
    if base_str not in sys.path:
        sys.path.insert(0, base_str)
    return base_dir


_BASE_DIR = _ensure_package_root_on_path()


def resource_path(relative_path: str) -> Path:
    """Resolve a bundled read-only asset path for both dev and PyInstaller runs.

    # [ARMA GOTCHA] PyInstaller ``--onefile`` unpacks bundled ``config.json``,
    # ``version.json``, and baseline ``mission_template`` files into a temporary
    # ``sys._MEIPASS`` directory at runtime instead of alongside the ``.exe``.
    # Always resolve read-only app assets through this helper.

    Args:
        relative_path: Path relative to the ``mission_patcher`` root folder.

    Returns:
        Absolute ``Path`` pointing to the resolved resource.
    """
    frozen_base = getattr(sys, "_MEIPASS", None)
    root = Path(frozen_base) if frozen_base else Path(__file__).resolve().parent
    return root / relative_path


def _load_version_string() -> str:
    """Read the patcher semantic version dynamically from ``version.json``."""
    try:
        data = json.loads(resource_path("version.json").read_text(encoding="utf-8"))
        raw = str(data.get("currentVersion", "1.0.0")).strip()
        return raw if raw.lower().startswith("v") else f"v{raw}"
    except Exception:
        return "v1.0.0"


def _find_bundled_payload_dir() -> Path | None:
    """Locate an optional offline ``mission_template/invd`` directory if present."""
    candidates = [
        resource_path("mission_template/invd"),
        resource_path("mission_template"),
        _BASE_DIR.parent.parent / "mission_template" / "invd",
        _BASE_DIR.parent.parent / "mission_template",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            if (candidate / "cfgFunctions.hpp").is_file():
                return candidate
            if (candidate / "invd" / "cfgFunctions.hpp").is_file():
                return candidate / "invd"
    return None


# ==============================================================================
# ARGUMENT PARSER
# ==============================================================================


def build_arg_parser() -> argparse.ArgumentParser:
    """Construct the command-line argument parser for GUI and ``--cli`` modes.

    Returns:
        Configured ``argparse.ArgumentParser`` instance.
    """
    parser = argparse.ArgumentParser(
        prog="InventoryDumper_MissionPatcher",
        description=(
            "Inventory Dumper Mission Patcher — non-destructively embed "
            "Inventory Dumper into Arma 3 mission .pbo files and Antistasi maps. "
            "Run without --cli to launch the desktop wizard."
        ),
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Run in headless command-line mode instead of opening the GUI.",
    )
    parser.add_argument(
        "--source",
        type=Path,
        help="Path to the source mission .pbo, unpacked folder, or Antistasi map pack .pbo.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Safe destination folder where the brand-new patched .pbo will be written.",
    )
    parser.add_argument(
        "--map",
        dest="map_name",
        type=str,
        default=None,
        help="Map folder or terrain name when patching a multi-map pack (e.g. Antistasi_Altis.Altis or Altis).",
    )
    parser.add_argument(
        "--suffix",
        type=str,
        default="_ID",
        help="Suffix inserted into the output mission filename (default: _ID).",
    )
    parser.add_argument(
        "--settings",
        type=Path,
        default=None,
        help="Optional path to an exported invd_settings.sqf file.",
    )
    parser.add_argument(
        "--include-mode",
        choices=["bundle_option_b", "vfs_prefix_option_a"],
        default="bundle_option_b",
        help=(
            "Antistasi header strategy: bundle_option_b (default, self-contained) "
            "or vfs_prefix_option_a (experimental addon VFS rewrite)."
        ),
    )
    parser.add_argument(
        "--payload-dir",
        type=Path,
        default=None,
        help="Optional explicit local path to the Inventory Dumper invd/ payload folder.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Allow atomically overwriting an existing output .pbo with the same name.",
    )
    parser.add_argument(
        "--keep-unpacked",
        action="store_true",
        help="Also export a sibling unpacked mission folder alongside the sealed .pbo.",
    )
    parser.add_argument(
        "--no-briefing-tag",
        action="store_true",
        help="Do not append [InvD] to the mission's lobby briefingName.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Skip GitHub Releases checks and use local cache or bundled payload only.",
    )
    parser.add_argument(
        "--unpatch",
        action="store_true",
        help="Cleanly remove an existing Inventory Dumper patch into a new restored copy.",
    )
    parser.add_argument(
        "--report-out",
        type=Path,
        default=None,
        help="Optional path to save a privacy-redacted plain-text diagnostics report.",
    )
    parser.add_argument(
        "--list-maps",
        action="store_true",
        help="List all maps discovered inside --source (for multi-map PBOs) and exit.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print additional informational diagnostic lines.",
    )
    return parser


# ==============================================================================
# HEADLESS CLI EXECUTION
# ==============================================================================


def _invoke_matching(func: Any, **candidates: Any) -> Any:
    """Call a ``core`` function passing only arguments supported by its signature."""
    sig = inspect.signature(func)
    params = sig.parameters
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return func(**{k: v for k, v in candidates.items() if v is not None})
    bound = {k: v for k, v in candidates.items() if k in params}
    return func(**bound)


def _print_diagnostics(diagnostics: Sequence[Any], verbose: bool = False) -> None:
    """Print structured diagnostics cleanly to stdout/stderr."""
    from core.models import Severity

    for item in diagnostics:
        if item.severity == Severity.INFO and not verbose:
            continue
        sev = getattr(item.severity, "name", str(item.severity))
        stream = sys.stderr if item.severity == Severity.FATAL else sys.stdout
        print(f"  [{item.stage}][{sev}][{item.code}] {item.title}", file=stream)
        if item.what_happened:
            print(f"      What happened : {item.what_happened}", file=stream)
        if item.why_it_matters and item.severity != Severity.INFO:
            print(f"      Why it matters: {item.why_it_matters}", file=stream)
        if item.how_to_fix and item.severity != Severity.INFO:
            print(f"      How to fix    : {item.how_to_fix}", file=stream)
        if verbose and item.technical_details:
            print(f"      Details       : {item.technical_details}", file=stream)


def _match_map_entry(maps: Sequence[Any], query: str) -> Any | None:
    """Match a user ``--map`` argument against discovered ``MapEntry`` objects.

    Matches exact ``folder_name`` first, then case-insensitive ``world_name``,
    ``template_name``, or ``display_title`` so both ``Antistasi_Altis.Altis``
    and ``Altis`` work effortlessly on the command line.

    Args:
        maps: List of ``MapEntry`` instances from ``DetectedTarget.maps``.
        query: User-provided ``--map`` string.

    Returns:
        Matching ``MapEntry``, or ``None`` if unmatched.
    """
    q = query.strip().lower()
    if not q:
        return None

    for entry in maps:
        if entry.folder_name.lower() == q:
            return entry
    for entry in maps:
        if entry.world_name.lower() == q or entry.template_name.lower() == q:
            return entry
    for entry in maps:
        if q in entry.folder_name.lower() or q in entry.display_title.lower():
            return entry
    return None


def _write_cli_report(
    report_out: Path,
    diagnostics: list[Any],
    target_summary: dict[str, Any],
    prebuilt_text: str = "",
) -> None:
    """Save the redacted support diagnostics report to ``--report-out``."""
    from core.diagnostics import export_diagnostics_report

    report_out.parent.mkdir(parents=True, exist_ok=True)
    if prebuilt_text.strip():
        report_out.write_text(prebuilt_text, encoding="utf-8")
        print(f"Diagnostics report saved: {report_out}")
        return

    _invoke_matching(
        export_diagnostics_report,
        diagnostics=diagnostics,
        target_summary=target_summary,
        output_path=report_out,
    )
    print(f"Diagnostics report saved: {report_out}")


def run_cli(args: argparse.Namespace) -> int:
    """Execute the headless CLI workflow and return a standard exit code.

    Args:
        args: Parsed ``argparse.Namespace`` from ``build_arg_parser()``.

    Returns:
        ``0`` on success, ``1`` on fatal diagnostic or argument error.
    """
    from core.detector import build_output_filename, inspect_source
    from core.models import IncludeMode, PatchOptions, Severity, TargetKind
    from core.patch_pipeline import run_patch, run_preflight, run_unpatch
    from core.payload_updater import resolve_payload
    from core.settings_validator import validate_settings_text

    version_str = _load_version_string()
    print(f"Inventory Dumper Mission Patcher {version_str} (CLI Mode)")
    print("=" * 64)

    if args.source is None:
        print("ERROR: --source is required in --cli mode.", file=sys.stderr)
        return 1

    source_path: Path = args.source.expanduser().resolve()
    if not source_path.exists():
        print(f"ERROR: Source path does not exist: {source_path}", file=sys.stderr)
        return 1

    # 1. Inspect source mission or map pack
    target = inspect_source(source_path)
    print(f"Source  : {target.label} ({target.kind.value})")
    print(f"Summary : {target.subtitle}")

    if args.list_maps:
        if not target.maps:
            print("No inner map folders found (this is a single-mission source).")
            return 0
        print(f"\nDiscovered {len(target.maps)} map(s):")
        for entry in target.maps:
            bin_tag = " [binary mission.sqm]" if entry.is_binary_sqm else ""
            print(f"  - {entry.folder_name:<40} ({entry.world_name}){bin_tag}")
        return 0

    if target.kind == TargetKind.REJECTED or any(
        d.severity == Severity.FATAL for d in target.diagnostics
    ):
        print("\nInspection failed with fatal diagnostic(s):", file=sys.stderr)
        _print_diagnostics(target.diagnostics, verbose=True)
        if args.report_out:
            _write_cli_report(
                args.report_out,
                list(target.diagnostics),
                {"patcher_version": version_str, "source_path": str(source_path)},
            )
        return 1

    # Resolve safe output directory
    if args.output_dir is not None:
        output_dir = args.output_dir.expanduser().resolve()
    else:
        desktop = Path.home() / "Desktop"
        output_dir = (
            desktop / "Patched_Missions"
            if desktop.is_dir()
            else Path.home() / "Patched_Missions"
        )

    # 2. Handle --unpatch workflow
    if args.unpatch:
        print(f"Mode    : Unpatch / Clean Restore -> {output_dir}")
        result = _invoke_matching(
            run_unpatch,
            source_path=source_path,
            output_dir=output_dir,
            overwrite=args.overwrite,
            overwrite_existing=args.overwrite,
        )
        _print_diagnostics(result.diagnostics, verbose=args.verbose)
        if args.report_out:
            _write_cli_report(
                args.report_out,
                list(result.diagnostics),
                {
                    "patcher_version": version_str,
                    "source_path": str(source_path),
                    "output_pbo": str(result.output_pbo or ""),
                },
                prebuilt_text=result.diagnostics_report_text,
            )
        if result.success and result.output_pbo:
            print(f"\nSUCCESS: Clean unpatched copy saved -> {result.output_pbo}")
            return 0
        print("\nFAILED: Unpatch could not complete.", file=sys.stderr)
        return 1

    # 3. Resolve map selection for multi-map packs
    selected_map_entry = None
    is_multi = target.kind in (
        TargetKind.ANTISTASI_MAPPACK,
        TargetKind.MULTI_MISSION_ADDON,
    )
    if is_multi:
        if not args.map_name:
            print(
                "\nERROR: --map is required for multi-map packs. "
                "Use --list-maps to inspect available maps.",
                file=sys.stderr,
            )
            sample = ", ".join(m.folder_name for m in target.maps[:8])
            if sample:
                print(f"Examples: {sample}", file=sys.stderr)
            return 1
        selected_map_entry = _match_map_entry(target.maps, args.map_name)
        if selected_map_entry is None:
            print(
                f"\nERROR: Map '{args.map_name}' was not found inside {source_path.name}. "
                "Run with --list-maps to see exact map names.",
                file=sys.stderr,
            )
            return 1
        print(f"Map     : {selected_map_entry.folder_name} ({selected_map_entry.display_title})")

    # 4. Resolve mission payload (GitHub latest / cache / bundled / explicit override)
    payload_override = args.payload_dir.expanduser().resolve() if args.payload_dir else None
    payload_status = _invoke_matching(
        resolve_payload,
        config_path=resource_path("config.json"),
        bundled_payload_dir=_find_bundled_payload_dir(),
        bundled_dir=_find_bundled_payload_dir(),
        override_payload_dir=payload_override,
        override_dir=payload_override,
        payload_dir=payload_override,
        offline=args.offline,
    )
    print(f"Payload : v{payload_status.version} ({payload_status.source}) — {payload_status.message}")
    if not payload_status.ready or payload_status.payload_dir is None:
        _print_diagnostics(payload_status.diagnostics, verbose=True)
        print(
            "ERROR: No usable Inventory Dumper payload could be resolved. "
            "Connect to the internet or pass --payload-dir.",
            file=sys.stderr,
        )
        return 1

    # 5. Validate optional custom invd_settings.sqf
    custom_settings_text: str | None = None
    custom_settings_path: Path | None = None
    if args.settings is not None:
        custom_settings_path = args.settings.expanduser().resolve()
        if not custom_settings_path.is_file():
            print(
                f"ERROR: Custom settings file not found: {custom_settings_path}",
                file=sys.stderr,
            )
            return 1
        raw_settings = custom_settings_path.read_text(encoding="utf-8", errors="replace")
        is_valid, payload_dict, settings_diags = validate_settings_text(raw_settings)
        _print_diagnostics(settings_diags, verbose=args.verbose)
        if not is_valid:
            print("ERROR: Custom settings file failed safety validation.", file=sys.stderr)
            return 1
        custom_settings_text = (
            payload_dict.get("canonical_sqf", raw_settings)
            if isinstance(payload_dict, dict)
            else raw_settings
        )
        print(f"Settings: Valid custom settings loaded from {custom_settings_path.name}")

    # 6. Compute canonical Arma 3 single-dot output filename
    if selected_map_entry is not None:
        source_stem = selected_map_entry.template_name
        world_name = selected_map_entry.world_name
    elif target.maps:
        source_stem = target.maps[0].template_name
        world_name = target.maps[0].world_name
    else:
        raw_name = source_path.name[:-4] if source_path.name.lower().endswith(".pbo") else source_path.name
        if "." in raw_name:
            source_stem, world_name = raw_name.rsplit(".", 1)
        else:
            source_stem, world_name = raw_name, "Altis"

    output_filename, name_diags = build_output_filename(
        source_stem=source_stem,
        world_name=world_name,
        suffix=args.suffix,
        is_antistasi=(target.kind == TargetKind.ANTISTASI_MAPPACK),
    )
    _print_diagnostics(name_diags, verbose=args.verbose)
    if any(d.severity == Severity.FATAL for d in name_diags):
        return 1

    include_mode = (
        IncludeMode.VFS_PREFIX_OPTION_A
        if args.include_mode == "vfs_prefix_option_a"
        else IncludeMode.BUNDLE_OPTION_B
    )

    options = PatchOptions(
        source_path=source_path,
        output_dir=output_dir,
        output_filename=output_filename,
        selected_map=(
            selected_map_entry.folder_name if selected_map_entry is not None else None
        ),
        include_mode=include_mode,
        custom_settings_text=custom_settings_text,
        custom_settings_path=custom_settings_path,
        payload_dir=Path(payload_status.payload_dir),
        overwrite_existing=args.overwrite,
        keep_unpacked_copy=args.keep_unpacked,
        append_briefing_tag=not args.no_briefing_tag,
        verbose=args.verbose,
    )

    # 7. Run Pre-Flight verification
    print(f"Output  : {output_dir / output_filename}")
    print("\nRunning Pre-Flight Checks...")
    preflight = run_preflight(options)
    _print_diagnostics(preflight.checks, verbose=args.verbose)
    if not preflight.can_proceed:
        print("\nPRE-FLIGHT BLOCKED: Resolve the fatal item(s) above and retry.", file=sys.stderr)
        if args.report_out:
            _write_cli_report(
                args.report_out,
                list(preflight.checks),
                {
                    "patcher_version": version_str,
                    "payload_version": f"{payload_status.version} (build {payload_status.build})",
                    "source_path": str(source_path),
                    "target_kind": target.kind.value,
                    "selected_map": options.selected_map or "N/A",
                    "include_mode": include_mode.value,
                },
            )
        return 1

    # 8. Execute 6-stage patching pipeline
    print("\nPatching Mission...")

    def _cli_progress(*cb_args: Any, **cb_kwargs: Any) -> None:
        if "message" in cb_kwargs:
            print(f"  -> {cb_kwargs['message']}")
        elif len(cb_args) >= 4:
            print(f"  -> [{cb_args[0]}/{cb_args[1]}] {cb_args[2]}: {cb_args[3]}")
        elif len(cb_args) >= 2:
            print(f"  -> {cb_args[-1]}")
        elif cb_args:
            print(f"  -> {cb_args[0]}")

    patch_sig = inspect.signature(run_patch)
    patch_kwargs: dict[str, Any] = {}
    for cb_name in ("progress_callback", "on_progress", "callback"):
        if cb_name in patch_sig.parameters:
            patch_kwargs[cb_name] = _cli_progress
            break

    result = run_patch(options, **patch_kwargs)
    _print_diagnostics(result.diagnostics, verbose=args.verbose)

    if args.report_out:
        _write_cli_report(
            args.report_out,
            list(result.diagnostics),
            {
                "patcher_version": version_str,
                "payload_version": f"{payload_status.version} (build {payload_status.build})",
                "source_path": str(source_path),
                "target_kind": target.kind.value,
                "selected_map": options.selected_map or "N/A",
                "include_mode": include_mode.value,
                "output_pbo": str(result.output_pbo or ""),
                "server_cfg_template": result.server_cfg_template,
                "output_sha256": result.output_sha256,
                "output_size_bytes": result.output_size_bytes,
            },
            prebuilt_text=result.diagnostics_report_text,
        )

    if not result.success:
        if result.manual_guide_text:
            guide_path = output_dir / "MANUAL_INTEGRATION_GUIDE.txt"
            try:
                output_dir.mkdir(parents=True, exist_ok=True)
                guide_path.write_text(result.manual_guide_text, encoding="utf-8")
                print(f"\nTailored Manual Integration Guide written to: {guide_path}", file=sys.stderr)
            except OSError:
                pass
        print("\nFAILED: Patching halted cleanly. Original files were not modified.", file=sys.stderr)
        return 1

    print("\n" + "=" * 64)
    print("SUCCESS — PATCHED MISSION READY FOR YOUR SERVER")
    print("=" * 64)
    print(f"Output PBO  : {result.output_pbo}")
    print(f"Size        : {result.output_size_bytes:,} bytes")
    print(f"SHA-256     : {result.output_sha256}")
    if result.unpacked_dir:
        print(f"Unpacked Dir: {result.unpacked_dir}")
    print("\nReady-to-paste server.cfg snippet (note: .pbo omitted automatically):")
    print("-" * 64)
    print(result.server_cfg_snippet)
    print("-" * 64)
    return 0


# ==============================================================================
# MAIN DISPATCH
# ==============================================================================


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point selecting between the desktop GUI and headless ``--cli`` mode.

    Args:
        argv: Optional sequence of command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit status code (``0`` on success, ``1`` on failure).
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.cli:
        return run_cli(args)

    # Import CustomTkinter lazily so headless --cli servers do not require Tk
    from ui.app import launch_gui

    return launch_gui(offline=args.offline)


if __name__ == "__main__":
    raise SystemExit(main())
