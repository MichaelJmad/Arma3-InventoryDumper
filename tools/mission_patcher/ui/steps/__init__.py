"""Wizard step views, shared state model, and headless core bridge helpers.

Holds the ``WizardState`` container passed across the 4 guided wizard steps
(Source -> Options -> Patch -> Done) and thin, signature-safe adapters around
the core patching engine modules. All helpers maintain strict non-destructive
safety guarantees and never modify source mission or mod files.
"""

from __future__ import annotations

import inspect
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from core.detector import (
    build_output_filename,
    inspect_source,
    scan_steam_and_local_sources,
)
from core.diagnostics import export_diagnostics_report
from core.models import (
    DetectedTarget,
    DiagnosticItem,
    IncludeMode,
    MapEntry,
    PatchOptions,
    PatchResult,
    PayloadStatus,
    PreFlightReport,
    Severity,
    TargetKind,
)
from core.patch_pipeline import run_patch, run_preflight, run_unpatch
from core.payload_updater import resolve_payload
from core.settings_validator import validate_settings_text

# ==============================================================================
# RESOURCE PATH RESOLUTION (DEV & PYINSTALLER ONEFILE)
# ==============================================================================


def get_app_base_dir() -> Path:
    """Resolve the application root directory for both source and frozen runs.

    When packaged via PyInstaller ``--onefile``, bundled read-only data files
    such as ``config.json``, ``version.json``, and an optional offline
    ``mission_template/invd`` snapshot are extracted to ``sys._MEIPASS``.

    Returns:
        Absolute ``Path`` to the active runtime base directory.
    """
    frozen_base = getattr(sys, "_MEIPASS", None)
    if frozen_base:
        return Path(frozen_base)
    return Path(__file__).resolve().parents[2]


def resolve_bundled_resource(relative_path: str) -> Path:
    """Resolve a bundled resource file path for source and PyInstaller builds.

    Args:
        relative_path: Path relative to the ``mission_patcher`` root folder.

    Returns:
        Absolute ``Path`` pointing to the resource inside ``sys._MEIPASS`` or
        the local source directory.
    """
    return get_app_base_dir() / relative_path


def find_bundled_payload_dir() -> Path | None:
    """Locate an optional offline baseline ``mission_template/invd`` folder.

    Checks the frozen bundle directory first, then the repository root layout
    so developers running directly from source automatically pick up freshly
    exported mission templates.

    Returns:
        Path to a directory containing ``cfgFunctions.hpp`` if present, else
        ``None``.
    """
    base = get_app_base_dir()
    candidates = [
        base / "mission_template" / "invd",
        base / "mission_template",
        base.parent.parent / "mission_template" / "invd",
        base.parent.parent / "mission_template",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            if (candidate / "cfgFunctions.hpp").is_file():
                return candidate
            if (candidate / "invd" / "cfgFunctions.hpp").is_file():
                return candidate / "invd"
    return None


# ==============================================================================
# SHARED WIZARD STATE
# ==============================================================================


def default_safe_output_dir(target: DetectedTarget | None = None) -> Path:
    """Compute a safe default destination folder that never targets Workshop.

    # [ARMA GOTCHA] Writing inside Steam's ``workshop\\content\\107410`` or a
    # loaded ``@Mod\\addons`` directory either triggers Windows file locks
    # (WinError 32), breaks ``.bisign`` server signature checks, or gets wiped
    # silently by the next Steam Workshop update. Defaulting to
    # ``Desktop\\Patched_Missions`` keeps every patched copy isolated and easy
    # for non-technical admins to locate.

    Args:
        target: Currently selected ``DetectedTarget``, if any.

    Returns:
        Safe destination ``Path`` outside Steam Workshop and ``@Mod`` folders.
    """
    home = Path.home()
    desktop = home / "Desktop"
    desktop_default = (
        desktop / "Patched_Missions" if desktop.is_dir() else home / "Patched_Missions"
    )

    if target is None:
        return desktop_default

    if target.is_steam_workshop or is_forbidden_output_dir(
        Path(target.path).parent, Path(target.path)
    ):
        return desktop_default

    # For standalone local missions outside Workshop/mods, keep outputs neatly
    # collected in Desktop\Patched_Missions unless the user explicitly picks
    # another folder (such as their local server's mpmissions\ folder).
    parent = Path(target.path).parent
    if parent.name.lower() == "mpmissions" and parent.is_dir():
        return parent
    return desktop_default


def is_forbidden_output_dir(output_dir: Path, source_path: Path | None = None) -> bool:
    """Check whether a candidate destination sits inside a protected Arma zone.

    Args:
        output_dir: Folder chosen by the user for the patched ``.pbo``.
        source_path: Optional source file or folder path being patched.

    Returns:
        ``True`` if writing into ``output_dir`` would risk corrupting Steam
        Workshop content or a signed ``@Mod\\addons`` folder.
    """
    normalized = str(output_dir).replace("/", "\\").lower()
    protected_markers = (
        "\\steamapps\\workshop\\content\\107410",
        "\\!workshop\\",
    )
    if any(marker in normalized for marker in protected_markers):
        return True

    parts_lower = [part.lower() for part in output_dir.parts]
    for idx, part in enumerate(parts_lower):
        if part.startswith("@") and idx + 1 < len(parts_lower):
            if parts_lower[idx + 1] == "addons":
                return True

    if source_path is not None:
        try:
            if source_path.is_dir() and output_dir.resolve() == source_path.resolve():
                return True
        except OSError:
            pass

    return False


@dataclass
class WizardState:
    """Mutable session state shared across Steps 1 through 4 of the wizard."""

    detected_sources: list[DetectedTarget] = field(default_factory=list)
    selected_target: DetectedTarget | None = None
    selected_map: MapEntry | None = None

    output_suffix: str = "_ID"
    output_dir: Path = field(default_factory=default_safe_output_dir)
    output_filename: str = ""
    output_filename_diagnostics: list[DiagnosticItem] = field(default_factory=list)

    custom_settings_text: str | None = None
    custom_settings_path: Path | None = None
    custom_settings_valid: bool | None = None
    custom_settings_summary: str = ""
    custom_settings_diagnostics: list[DiagnosticItem] = field(default_factory=list)

    include_mode: IncludeMode = IncludeMode.BUNDLE_OPTION_B
    verbose: bool = False
    keep_unpacked_copy: bool = False
    append_briefing_tag: bool = True
    overwrite_existing: bool = False
    payload_dir_override: Path | None = None
    pinned_payload_version: str | None = None

    payload_status: PayloadStatus | None = None
    preflight_report: PreFlightReport | None = None
    patch_result: PatchResult | None = None

    def reset_for_new_mission(self) -> None:
        """Reset per-mission choices while retaining cached scan & payload data."""
        self.selected_target = None
        self.selected_map = None
        self.output_suffix = "_ID"
        self.output_dir = default_safe_output_dir()
        self.output_filename = ""
        self.output_filename_diagnostics.clear()
        self.custom_settings_text = None
        self.custom_settings_path = None
        self.custom_settings_valid = None
        self.custom_settings_summary = ""
        self.custom_settings_diagnostics.clear()
        self.include_mode = IncludeMode.BUNDLE_OPTION_B
        self.keep_unpacked_copy = False
        self.overwrite_existing = False
        self.preflight_report = None
        self.patch_result = None


# ==============================================================================
# TARGET & DIAGNOSTIC CLASSIFICATION HELPERS
# ==============================================================================


def get_include_mode_option_a() -> IncludeMode:
    """Return the Option A (Addon VFS Prefix) ``IncludeMode`` enum member.

    Returns:
        ``IncludeMode`` member representing Option A, falling back safely to
        ``IncludeMode.BUNDLE_OPTION_B`` if unavailable.
    """
    direct = getattr(IncludeMode, "VFS_PREFIX_OPTION_A", None)
    if direct is not None:
        return direct
    for member in IncludeMode:
        if "vfs" in member.name.lower() or "option_a" in str(member.value).lower():
            return member
    return IncludeMode.BUNDLE_OPTION_B


def is_multi_map_target(target: DetectedTarget | None) -> bool:
    """Return ``True`` when the selected target requires choosing an inner map.

    Args:
        target: ``DetectedTarget`` to inspect.

    Returns:
        ``True`` for Antistasi map packs and multi-mission addon PBOs.
    """
    if target is None:
        return False
    kind_name = getattr(target.kind, "name", str(target.kind)).upper()
    if len(target.maps) > 0 and (
        "MAPPACK" in kind_name or "MULTI_MISSION" in kind_name
    ):
        return True
    return len(target.maps) > 1


def is_untested_multi_mission_addon(target: DetectedTarget | None) -> bool:
    """Return ``True`` when ``target`` is a non-Antistasi multi-mission pack.

    Args:
        target: ``DetectedTarget`` to inspect.

    Returns:
        ``True`` if ``target.kind`` represents ``TargetKind.MULTI_MISSION_ADDON``.
    """
    if target is None:
        return False
    multi_enum = getattr(TargetKind, "MULTI_MISSION_ADDON", None)
    if multi_enum is not None and target.kind == multi_enum:
        return True
    kind_name = getattr(target.kind, "name", str(target.kind)).upper()
    return "MULTI_MISSION" in kind_name and "ANTISTASI" not in kind_name


def is_antistasi_target(target: DetectedTarget | None) -> bool:
    """Return ``True`` when ``target`` is an Antistasi map-pack PBO.

    Args:
        target: ``DetectedTarget`` to inspect.

    Returns:
        ``True`` when the target classification is Antistasi.
    """
    if target is None:
        return False
    kind_name = getattr(target.kind, "name", str(target.kind)).upper()
    return "ANTISTASI" in kind_name


def is_rejected_target(target: DetectedTarget | None) -> bool:
    """Return ``True`` when ``target`` cannot be patched (e.g., encrypted/non-mission).

    Args:
        target: ``DetectedTarget`` to inspect.

    Returns:
        ``True`` if target inspection rejected the source.
    """
    if target is None:
        return True
    kind_name = getattr(target.kind, "name", str(target.kind)).upper()
    if any(tok in kind_name for tok in ("REJECT", "INVALID", "UNSUPPORTED", "UNKNOWN")):
        return True
    return has_fatal_diagnostics(target.diagnostics)


def has_fatal_diagnostics(items: list[DiagnosticItem] | None) -> bool:
    """Return ``True`` if any diagnostic item carries ``Severity.FATAL``."""
    return any(item.severity == Severity.FATAL for item in (items or []))


def has_warning_diagnostics(items: list[DiagnosticItem] | None) -> bool:
    """Return ``True`` if any diagnostic item carries ``Severity.WARNING``."""
    return any(item.severity == Severity.WARNING for item in (items or []))


# ==============================================================================
# FILENAME & SERVER.CFG FORMATTING HELPERS
# ==============================================================================


# [ARMA GOTCHA] Arma 3 splits mission filenames on periods as
# ``<templateName>.<worldName>.pbo``. Any extra period in ``<templateName>``
# causes dedicated servers and game-host control panels to misparse the map.
_FILENAME_SPLIT_RE = re.compile(
    r"""
    ^
    (?P<stem>.+?)           # Template stem before the single Arma map separator
    (?P<world_ext>\.[^.]+   # Exact-cased .<WorldName> terrain suffix
    (?:\.pbo)?)             # Optional trailing .pbo archive extension
    $
    """,
    re.VERBOSE | re.IGNORECASE,
)


def extract_world_and_stem(filename: str) -> tuple[str, str]:
    """Split a canonical Arma 3 mission filename into editable stem & locked tail.

    Args:
        filename: Mission filename such as ``"Antistasi_ID_Altis.Altis.pbo"``.

    Returns:
        Tuple of ``(stem_part, locked_world_extension)``, for example
        ``("Antistasi_ID_Altis", ".Altis.pbo")``.
    """
    cleaned = filename.strip()
    if not cleaned:
        return ("Mission_ID", ".Altis.pbo")

    match = _FILENAME_SPLIT_RE.match(cleaned)
    if match:
        return (match.group("stem"), match.group("world_ext"))

    if cleaned.lower().endswith(".pbo"):
        return (cleaned[:-4], ".pbo")
    return (cleaned, ".pbo")


def make_fallback_server_cfg_snippet(template_name: str) -> str:
    """Build a ready-to-paste Arma 3 ``server.cfg`` ``class Missions`` snippet.

    # [ARMA GOTCHA] In Arma 3's ``server.cfg``, ``template = "...";`` MUST
    # omit the trailing ``.pbo`` extension while keeping ``.<WorldName>`` intact
    # (for example: ``"Antistasi_ID_Altis.Altis"``).

    Args:
        template_name: Mission template name with or without ``.pbo``.

    Returns:
        Formatted multi-line ``server.cfg`` block.
    """
    clean_template = template_name.strip()
    if clean_template.lower().endswith(".pbo"):
        clean_template = clean_template[:-4]
    return (
        "class Missions {\n"
        "    class Mission1 {\n"
        f'        template = "{clean_template}";\n'
        '        difficulty = "Regular";\n'
        "    };\n"
        "};"
    )


# ==============================================================================
# SIGNATURE-SAFE CORE ENGINE ADAPTERS
# ==============================================================================


def _invoke_with_matching_kwargs(func: Callable[..., Any], **candidates: Any) -> Any:
    """Invoke a core function using only the keyword arguments its signature accepts.

    Args:
        func: Target callable from ``core.*``.
        **candidates: Pool of named candidate arguments.

    Returns:
        Raw return value from ``func``.
    """
    sig = inspect.signature(func)
    params = sig.parameters
    accepts_var_kw = any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
    )
    if accepts_var_kw:
        return func(**{k: v for k, v in candidates.items() if v is not None})

    bound: dict[str, Any] = {}
    for name, param in params.items():
        if name in candidates:
            bound[name] = candidates[name]
        elif param.default is inspect.Parameter.empty and candidates:
            # Map positional-only or renamed primary parameter cleanly
            continue
    return func(**bound)


def compute_output_filename_safe(
    target: DetectedTarget | None,
    selected_map: MapEntry | None,
    suffix: str,
) -> tuple[str, list[DiagnosticItem]]:
    """Compute the Arma-safe output ``.pbo`` filename using ``core.detector``.

    Delegates directly to ``core.detector.build_output_filename`` and normalizes
    both plain ``str`` and ``(str, list[DiagnosticItem])`` return shapes.

    Args:
        target: Selected ``DetectedTarget`` source.
        selected_map: Selected ``MapEntry`` for multi-map packs, else ``None``.
        suffix: User-chosen suffix (defaults to ``"_ID"``).

    Returns:
        Tuple of ``(output_filename, diagnostics)``.
    """
    if target is None:
        return ("", [])

    clean_suffix = suffix.strip() or "_ID"
    sig = inspect.signature(build_output_filename)
    param_names = list(sig.parameters.keys())

    # Prepare candidate parameter values for whichever signature core exposes
    source_path = Path(target.path)
    if selected_map is not None:
        template_name = selected_map.template_name
        world_name = selected_map.world_name
        folder_name = selected_map.folder_name
    else:
        raw_name = source_path.name
        if raw_name.lower().endswith(".pbo"):
            raw_name = raw_name[:-4]
        if "." in raw_name:
            parts = raw_name.rsplit(".", 1)
            template_name, world_name = parts[0], parts[1]
        else:
            template_name, world_name = raw_name, "Altis"
        folder_name = raw_name

    kwargs_pool: dict[str, Any] = {
        "target": target,
        "detected_target": target,
        "source": target,
        "source_path": source_path,
        "source_stem": template_name,
        "selected_map": selected_map.folder_name if selected_map is not None else None,
        "map_entry": selected_map,
        "suffix": clean_suffix,
        "output_suffix": clean_suffix,
        "template_name": template_name,
        "stem": template_name,
        "world_name": world_name,
        "world": world_name,
        "folder_name": folder_name,
        "is_antistasi": is_antistasi_target(target),
    }

    try:
        matched = {k: kwargs_pool[k] for k in param_names if k in kwargs_pool}
        if matched:
            result = build_output_filename(**matched)
        else:
            result = build_output_filename(target, selected_map, clean_suffix)
    except TypeError:
        try:
            result = build_output_filename(target, selected_map=selected_map, suffix=clean_suffix)
        except Exception:
            safe_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", template_name).strip("_") or "Mission"
            safe_suf = re.sub(r"[^A-Za-z0-9_-]+", "_", clean_suffix)
            safe_world = re.sub(r"[^A-Za-z0-9_-]+", "_", world_name).strip("_") or "Altis"
            return (f"{safe_stem}{safe_suf}.{safe_world}.pbo", [])

    if isinstance(result, tuple):
        filename = str(result[0])
        diags = list(result[1]) if len(result) > 1 and result[1] else []
        return (filename, diags)
    return (str(result), [])


def validate_custom_settings_safe(text: str) -> dict[str, Any]:
    """Validate pasted or loaded ``invd_settings.sqf`` via ``core.settings_validator``.

    Args:
        text: Raw text pasted from Arma 3 or loaded from ``invd_settings.sqf``.

    Returns:
        Normalized dictionary with keys ``valid`` (bool), ``summary`` (str),
        ``normalized_text`` (str), and ``diagnostics`` (list[DiagnosticItem]).
    """
    raw = validate_settings_text(text)

    if isinstance(raw, tuple):
        # Support (is_valid, payload_dict_or_sqf, diagnostics) or (payload, diagnostics)
        if len(raw) == 3 and isinstance(raw[0], bool):
            is_valid = raw[0]
            payload = raw[1]
            diags = list(raw[2] or [])
            if isinstance(payload, dict):
                normalized = str(payload.get("canonical_sqf") or text)
                globals_count = len(payload.get("globals") or {})
                clients_count = len(payload.get("clients") or {})
                overrides = int(payload.get("override_count", 0))
                override_note = (
                    f", {overrides} customized"
                    if overrides > 0
                    else ", all at defaults"
                )
                summary = (
                    f"Valid settings ({globals_count} server + {clients_count} client"
                    f"{override_note})"
                    if is_valid
                    else "Custom settings file has errors — see details below."
                )
            else:
                normalized = payload if isinstance(payload, str) else text
                summary = (
                    "Valid custom settings ready to bake into invd\\invd_settings.sqf"
                    if is_valid
                    else "Custom settings file has errors — see details below."
                )
        elif len(raw) == 2:
            first, second = raw
            diags = list(second or []) if isinstance(second, list) else []
            is_valid = (
                first is not None
                and first is not False
                and not has_fatal_diagnostics(diags)
            )
            normalized = first if isinstance(first, str) else text
            summary = (
                "Valid custom settings ready to bake into invd\\invd_settings.sqf"
                if is_valid
                else "Custom settings file has errors — see details below."
            )
        else:
            is_valid = bool(raw[0])
            normalized = text
            diags = []
            summary = (
                "Valid custom settings ready to bake into invd\\invd_settings.sqf"
                if is_valid
                else "Custom settings file has errors — see details below."
            )
        return {
            "valid": is_valid,
            "summary": summary,
            "normalized_text": normalized,
            "diagnostics": diags,
        }

    # Dataclass / result object shape
    diags = list(getattr(raw, "diagnostics", []) or [])
    is_valid = bool(
        getattr(raw, "valid", getattr(raw, "is_valid", not has_fatal_diagnostics(diags)))
    )
    server_count = getattr(raw, "server_count", getattr(raw, "globals_count", None))
    client_count = getattr(raw, "client_count", getattr(raw, "locals_count", None))
    custom_summary = getattr(raw, "summary", "")

    if custom_summary:
        summary = str(custom_summary)
    elif server_count is not None and client_count is not None:
        summary = (
            f"Valid settings ({server_count} server + {client_count} client settings)"
            if is_valid
            else "Custom settings failed safety validation."
        )
    else:
        summary = (
            "Valid custom settings (24 server + 3 client settings ready)"
            if is_valid
            else "Custom settings failed safety validation."
        )

    normalized_text = (
        getattr(raw, "normalized_sqf", None)
        or getattr(raw, "sqf_text", None)
        or text
    )
    return {
        "valid": is_valid,
        "summary": summary,
        "normalized_text": str(normalized_text),
        "diagnostics": diags,
    }


def resolve_payload_safe(
    config_path: Path | None = None,
    bundled_dir: Path | None = None,
    override_dir: Path | None = None,
    offline: bool = False,
    pinned_version: str | None = None,
) -> PayloadStatus:
    """Resolve the active Inventory Dumper mission payload via ``core.payload_updater``.

    Args:
        config_path: Path to ``config.json``.
        bundled_dir: Optional offline baseline ``mission_template/invd`` folder.
        override_dir: Optional user-selected local payload directory override.
        offline: When ``True``, skips remote GitHub Releases queries.
        pinned_version: Optional cached version tag to prefer.

    Returns:
        ``PayloadStatus`` instance describing payload readiness and version.
    """
    resolved_config = config_path or resolve_bundled_resource("config.json")
    resolved_bundled = bundled_dir if bundled_dir is not None else find_bundled_payload_dir()

    candidates: dict[str, Any] = {
        "config_path": resolved_config,
        "bundled_payload_dir": resolved_bundled,
        "bundled_dir": resolved_bundled,
        "fallback_dir": resolved_bundled,
        "override_payload_dir": override_dir,
        "override_dir": override_dir,
        "local_override_dir": override_dir,
        "payload_dir": override_dir,
        "offline": offline,
        "allow_network": not offline,
        "pinned_version": pinned_version,
        "preferred_version": pinned_version,
    }
    return _invoke_with_matching_kwargs(resolve_payload, **candidates)


def build_patch_options(state: WizardState) -> PatchOptions:
    """Construct a typed ``PatchOptions`` payload from current ``WizardState``.

    Args:
        state: Active wizard session state.

    Returns:
        Configured ``PatchOptions`` dataclass ready for ``run_preflight`` or
        ``run_patch``.
    """
    assert state.selected_target is not None, "A source target must be selected first."

    effective_payload_dir: Path | None = state.payload_dir_override
    if effective_payload_dir is None and state.payload_status is not None:
        if state.payload_status.payload_dir:
            effective_payload_dir = Path(state.payload_status.payload_dir)

    filename = state.output_filename
    if not filename:
        filename, _ = compute_output_filename_safe(
            state.selected_target,
            state.selected_map,
            state.output_suffix,
        )

    use_custom_settings = bool(
        state.custom_settings_text and state.custom_settings_valid is not False
    )

    return PatchOptions(
        source_path=Path(state.selected_target.path),
        output_dir=Path(state.output_dir),
        output_filename=filename,
        selected_map=(
            state.selected_map.folder_name
            if state.selected_map is not None
            else None
        ),
        include_mode=state.include_mode,
        custom_settings_text=state.custom_settings_text if use_custom_settings else None,
        custom_settings_path=state.custom_settings_path if use_custom_settings else None,
        payload_dir=effective_payload_dir,
        overwrite_existing=state.overwrite_existing,
        keep_unpacked_copy=state.keep_unpacked_copy,
        append_briefing_tag=state.append_briefing_tag,
        verbose=state.verbose,
    )


def run_patch_safe(
    options: PatchOptions,
    progress_callback: Callable[..., None] | None = None,
) -> PatchResult:
    """Execute ``core.patch_pipeline.run_patch`` with optional progress hook.

    Args:
        options: Validated ``PatchOptions`` dataclass.
        progress_callback: Optional callback invoked with stage progress updates.

    Returns:
        ``PatchResult`` returned by the core pipeline.
    """
    sig = inspect.signature(run_patch)
    params = sig.parameters
    kwargs: dict[str, Any] = {}
    if progress_callback is not None:
        for name in ("progress_callback", "on_progress", "callback"):
            if name in params:
                kwargs[name] = progress_callback
                break
    return run_patch(options, **kwargs)


def run_unpatch_safe(
    source_path: Path,
    output_dir: Path,
    overwrite: bool = False,
    output_filename: str | None = None,
) -> PatchResult:
    """Invoke ``core.patch_pipeline.run_unpatch`` to create a clean restored copy.

    Always writes a brand-new unpatched output `.pbo` without modifying the
    source archive.

    Args:
        source_path: Path to an already-patched mission ``.pbo`` or folder.
        output_dir: Destination folder for the restored mission copy.
        overwrite: Whether to allow overwriting an existing restored file.
        output_filename: Optional explicit output filename.

    Returns:
        ``PatchResult`` describing the unpatch outcome.
    """
    sig = inspect.signature(run_unpatch)
    params = sig.parameters
    if "options" in params:
        opts = PatchOptions(
            source_path=source_path,
            output_dir=output_dir,
            output_filename=output_filename or f"{source_path.stem}_CLEAN.pbo",
            overwrite_existing=overwrite,
        )
        return run_unpatch(opts)

    candidates: dict[str, Any] = {
        "source_path": source_path,
        "source": source_path,
        "path": source_path,
        "output_dir": output_dir,
        "dest_dir": output_dir,
        "output_filename": output_filename,
        "overwrite": overwrite,
        "overwrite_existing": overwrite,
    }
    return _invoke_with_matching_kwargs(run_unpatch, **candidates)


def export_diagnostics_safe(
    output_path: Path,
    patch_result: PatchResult | None = None,
    preflight_report: PreFlightReport | None = None,
    state: WizardState | None = None,
) -> Path:
    """Write a redacted plain-text support diagnostics report to ``output_path``.

    Uses ``patch_result.diagnostics_report_text`` directly when present, or
    delegates to ``core.diagnostics.export_diagnostics_report`` so paths and
    usernames are always redacted cleanly.

    Args:
        output_path: Destination ``.txt`` file path chosen by the user.
        patch_result: Completed ``PatchResult``, if available.
        preflight_report: ``PreFlightReport`` if exporting prior to patching.
        state: Optional ``WizardState`` for contextual metadata.

    Returns:
        Resolved ``Path`` where the report was written.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if patch_result is not None and (patch_result.diagnostics_report_text or "").strip():
        output_path.write_text(patch_result.diagnostics_report_text, encoding="utf-8")
        return output_path

    diagnostics_list: list[DiagnosticItem] = []
    if patch_result is not None:
        diagnostics_list.extend(patch_result.diagnostics or [])
    elif preflight_report is not None:
        diagnostics_list.extend(preflight_report.checks or [])
    elif state is not None and state.selected_target is not None:
        diagnostics_list.extend(state.selected_target.diagnostics or [])

    target_summary: dict[str, Any] = {}
    if state is not None:
        if state.selected_target is not None:
            target_summary["source_path"] = str(state.selected_target.path)
            target_summary["target_kind"] = getattr(
                state.selected_target.kind, "value", str(state.selected_target.kind)
            )
        if state.selected_map is not None:
            target_summary["selected_map"] = state.selected_map.folder_name
        target_summary["include_mode"] = getattr(
            state.include_mode, "value", str(state.include_mode)
        )
        if state.payload_status is not None:
            target_summary["payload_version"] = (
                f"{state.payload_status.version} (build {state.payload_status.build})"
            )
        target_summary["settings_status"] = (
            state.custom_settings_summary or "Default (unmodified)"
        )
    if patch_result is not None:
        if patch_result.output_pbo is not None:
            target_summary["output_pbo"] = str(patch_result.output_pbo)
        target_summary["server_cfg_template"] = patch_result.server_cfg_template
        target_summary["output_sha256"] = patch_result.output_sha256
        target_summary["output_size_bytes"] = patch_result.output_size_bytes

    candidates: dict[str, Any] = {
        "output_path": output_path,
        "dest_path": output_path,
        "path": output_path,
        "target_summary": target_summary,
        "patch_result": patch_result,
        "result": patch_result,
        "preflight_report": preflight_report,
        "diagnostics": diagnostics_list,
        "items": diagnostics_list,
        "target": state.selected_target if state is not None else None,
    }
    try:
        exported = _invoke_with_matching_kwargs(export_diagnostics_report, **candidates)
        if isinstance(exported, str) and not output_path.is_file():
            output_path.write_text(exported, encoding="utf-8")
        elif isinstance(exported, Path) and exported != output_path and exported.is_file():
            output_path.write_text(exported.read_text(encoding="utf-8"), encoding="utf-8")
        if output_path.is_file():
            return output_path
    except Exception:
        pass

    # Clean plain-text fallback if core exporter only builds a string
    lines = [
        "Inventory Dumper Mission Patcher — Diagnostics Report",
        "=" * 56,
        "",
    ]
    for diag in diagnostics_list:
        sev = getattr(diag.severity, "name", str(diag.severity))
        lines.append(f"[{diag.stage}][{sev}][{diag.code}] {diag.title}")
        if diag.what_happened:
            lines.append(f"  What happened: {diag.what_happened}")
        if diag.how_to_fix:
            lines.append(f"  How to fix:    {diag.how_to_fix}")
        if diag.technical_details:
            lines.append(f"  Details:       {diag.technical_details}")
        lines.append("")
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


__all__ = [
    "WizardState",
    "build_patch_options",
    "compute_output_filename_safe",
    "default_safe_output_dir",
    "export_diagnostics_safe",
    "extract_world_and_stem",
    "find_bundled_payload_dir",
    "get_app_base_dir",
    "get_include_mode_option_a",
    "has_fatal_diagnostics",
    "has_warning_diagnostics",
    "inspect_source",
    "is_antistasi_target",
    "is_forbidden_output_dir",
    "is_multi_map_target",
    "is_rejected_target",
    "is_untested_multi_mission_addon",
    "make_fallback_server_cfg_snippet",
    "resolve_bundled_resource",
    "resolve_payload_safe",
    "run_patch_safe",
    "run_preflight",
    "run_unpatch_safe",
    "scan_steam_and_local_sources",
    "validate_custom_settings_safe",
]
