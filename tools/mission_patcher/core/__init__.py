"""Core headless engine for the Inventory Dumper Mission Patcher.

This package contains the pure, UI-independent mission inspection, PBO
compression/decompression, Antistasi map extraction, Arma 3 config splicing,
settings validation, payload auto-updating, and atomic patching pipeline.

Safety Guarantee:
    No module in this package ever modifies a user's source `.pbo`, source
    mission directory, Steam Workshop directory, or mod addon folder in place.
    All mutations occur inside isolated temporary staging directories and are
    committed atomically only after full post-flight verification passes.

Author:
    MichaelJMAD
"""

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

__all__ = [
    "DetectedTarget",
    "DiagnosticItem",
    "IncludeMode",
    "MapEntry",
    "PatchOptions",
    "PatchResult",
    "PayloadStatus",
    "PreFlightReport",
    "Severity",
    "TargetKind",
]
