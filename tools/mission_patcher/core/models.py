"""Typed data models for the Inventory Dumper Mission Patcher.

Defines the immutable-friendly enums and dataclasses shared between the
headless patching engine (`core/`) and the desktop wizard / CLI frontends.

Safety Guarantee:
    This module holds pure data definitions only and performs zero filesystem,
    registry, or network I/O.

Author:
    MichaelJMAD
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional


class Severity(str, Enum):
    """Diagnostic severity levels mapped to traffic-light UI indicators."""

    INFO = "INFO"
    WARNING = "WARNING"
    FATAL = "FATAL"


class TargetKind(str, Enum):
    """Classification of a user-selected mission or mod pack source."""

    ANTISTASI_MAPPACK = "antistasi_mappack"
    MULTI_MISSION_ADDON = "multi_mission_addon"
    STANDALONE_MISSION_PBO = "standalone_mission_pbo"
    UNPACKED_MISSION_DIR = "unpacked_mission_dir"
    REJECTED = "rejected"


class IncludeMode(str, Enum):
    """Strategy for resolving parent-escaping `#include` paths in map packs."""

    BUNDLE_OPTION_B = "bundle_option_b"
    VFS_PREFIX_OPTION_A = "vfs_prefix_option_a"


@dataclass
class DiagnosticItem:
    """Structured diagnostic emitted during any stage of the patching pipeline.

    Attributes:
        code: Canonical diagnostic code (e.g., ``INVD-DIAG-101``).
        stage: Pipeline stage name (e.g., ``PREFLIGHT``, ``INSPECT``).
        severity: ``INFO``, ``WARNING``, or ``FATAL``.
        title: Short plain-English headline suitable for UI cards.
        what_happened: Plain-English explanation of the observed condition.
        why_it_matters: Practical impact on Arma 3 servers or players.
        how_to_fix: Actionable plain-English remediation instructions.
        technical_details: Optional developer/RPT details (path, offset, hash).
        recovery_action: Optional UI action identifier (e.g., ``pick_different_folder``).
    """

    code: str
    stage: str
    severity: Severity
    title: str
    what_happened: str
    why_it_matters: str
    how_to_fix: str
    technical_details: str = ""
    recovery_action: Optional[str] = None


@dataclass
class MapEntry:
    """Metadata describing a single mission map inside a multi-mission PBO.

    Attributes:
        folder_name: Exact PBO directory name (e.g., ``Antistasi_Altis.Altis``).
        template_name: Mission stem before the world dot (e.g., ``Antistasi_Altis``).
        world_name: Exact Arma 3 world class name (e.g., ``Altis``).
        display_title: Friendly human-readable label for the map picker.
        is_binary_sqm: True when ``mission.sqm`` starts with ``\\x00raP``.
        file_count: Total files belonging to this map subfolder.
        total_bytes: Total uncompressed byte size across this map's files.
    """

    folder_name: str
    template_name: str
    world_name: str
    display_title: str
    is_binary_sqm: bool
    file_count: int
    total_bytes: int


@dataclass
class DetectedTarget:
    """Inspection result for a candidate mission file, folder, or map pack.

    Attributes:
        path: Resolved filesystem path to the inspected source.
        label: Primary user-facing title for source cards.
        subtitle: Secondary descriptive line (map count, size, origin).
        kind: Classified ``TargetKind``.
        source_origin: Discovery origin (e.g., ``steam_workshop``, ``local_mpmissions``).
        pbo_prefix: Addon VFS prefix from the PBO ``Vers`` header, if present.
        maps: List of discovered map entries (multi-mission packs or single entry).
        is_steam_workshop: True if path resides inside a Steam Workshop tree.
        already_patched_manifest: Parsed ``.invd_patch_manifest.json`` if present.
        diagnostics: Findings collected during inspection.
    """

    path: Path
    label: str
    subtitle: str
    kind: TargetKind
    source_origin: str
    pbo_prefix: str = ""
    maps: list[MapEntry] = field(default_factory=list)
    is_steam_workshop: bool = False
    already_patched_manifest: Optional[dict] = None
    diagnostics: list[DiagnosticItem] = field(default_factory=list)


@dataclass
class PatchOptions:
    """User-selected configuration for a single mission patching run.

    Attributes:
        source_path: Read-only input ``.pbo`` file or unpacked mission directory.
        output_dir: Destination folder for the newly sealed ``.pbo``.
        output_filename: Desired ``<Stem>.<World>.pbo`` filename.
        selected_map: Required folder name when patching a multi-mission pack.
        include_mode: Antistasi parent-include resolution mode (Option B default).
        custom_settings_text: Optional pasted settings text (V1 array or CBA lines).
        custom_settings_path: Optional path to a user ``invd_settings.sqf`` file.
        payload_dir: Optional explicit override pointing to the ``invd/`` payload dir.
        overwrite_existing: Allow atomically replacing an existing output file.
        keep_unpacked_copy: Also export a sibling unpacked mission folder.
        append_briefing_tag: Append ``[InvD]`` to literal ``briefingName`` strings.
        verbose: Include extra informational entries in reports and logs.
    """

    source_path: Path
    output_dir: Path
    output_filename: str
    selected_map: Optional[str] = None
    include_mode: IncludeMode = IncludeMode.BUNDLE_OPTION_B
    custom_settings_text: Optional[str] = None
    custom_settings_path: Optional[Path] = None
    payload_dir: Optional[Path] = None
    overwrite_existing: bool = False
    keep_unpacked_copy: bool = False
    append_briefing_tag: bool = True
    verbose: bool = False


@dataclass
class PreFlightReport:
    """Result of non-destructive pre-flight validation prior to patching.

    Attributes:
        target: Inspected source target metadata.
        checks: Ordered list of traffic-light ``DiagnosticItem`` checks.
        can_proceed: True only when zero ``FATAL`` diagnostics exist.
        estimated_output_name: Validated/sanitized ``<Stem>.<World>.pbo`` name.
        server_cfg_template: Exact Arma 3 ``server.cfg`` template value (no ``.pbo``).
    """

    target: DetectedTarget
    checks: list[DiagnosticItem]
    can_proceed: bool
    estimated_output_name: str
    server_cfg_template: str


@dataclass
class PatchResult:
    """Outcome of a full patching or unpatching pipeline execution.

    Attributes:
        success: True when all stages including post-flight verification passed.
        output_pbo: Final committed ``.pbo`` path on success, else ``None``.
        unpacked_dir: Optional sibling unpacked folder when requested.
        output_size_bytes: Final committed ``.pbo`` byte size.
        output_sha256: Lowercase hex SHA-256 digest of the committed ``.pbo``.
        server_cfg_template: Exact ``template`` value (omitting ``.pbo``).
        server_cfg_snippet: Ready-to-paste Arma 3 ``server.cfg`` ``class Missions`` block.
        diagnostics: Complete ordered log of all emitted diagnostics.
        manual_guide_text: Tailored plain-English manual instructions on refusal.
        diagnostics_report_text: Privacy-redacted support diagnostic report.
        has_warnings: True when one or more ``WARNING`` diagnostics were emitted.
    """

    success: bool
    output_pbo: Optional[Path]
    unpacked_dir: Optional[Path]
    output_size_bytes: int
    output_sha256: str
    server_cfg_template: str
    server_cfg_snippet: str
    diagnostics: list[DiagnosticItem]
    manual_guide_text: Optional[str] = None
    diagnostics_report_text: str = ""
    has_warnings: bool = False


@dataclass
class PayloadStatus:
    """Resolution status of the Inventory Dumper mission payload bundle.

    Attributes:
        ready: True if a verified ``invd/`` payload directory is usable.
        version: Semantic version string of the resolved payload.
        build: Integer build number of the resolved payload.
        source: Where the payload came from (``github_latest``, ``cache``, ``bundled``, etc.).
        payload_dir: Path to the resolved ``invd/`` payload directory, or ``None``.
        message: Plain-English status summary for the UI status pill.
        available_cached_versions: Cached payload versions available for pinning.
        diagnostics: Any warnings or errors produced during payload resolution.
    """

    ready: bool
    version: str
    build: int
    source: str
    payload_dir: Optional[Path]
    message: str
    available_cached_versions: list[str] = field(default_factory=list)
    diagnostics: list[DiagnosticItem] = field(default_factory=list)
