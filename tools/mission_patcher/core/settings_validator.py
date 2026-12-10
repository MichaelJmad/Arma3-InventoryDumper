"""Zero-trust allowlist parser and canonical SQF emitter for Inventory Dumper settings.

Validates user-supplied custom settings exported from Arma 3 (either the native
`INVD_SETTINGS_EXPORT_V1` declarative array format or legacy CBA `force
ivn_dumper_* = ...;` lines) strictly against the 27-setting allowlist schema
(24 global server rules + 3 client UI/audio preferences).

Safety Guarantee:
    NEVER executes SQF, Python `eval`, or shell code. Any unrecognized setting
    key, out-of-range value, wrong literal type, or executable SQF expression
    (such as `call`, `compile`, `spawn`, `{...}`, or `remoteExec`) is rejected
    immediately with `INVD-DIAG-320`.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional, Union

from core.diagnostics import make_diag
from core.models import DiagnosticItem


@dataclass(frozen=True)
class SettingSpec:
    """Strict type, scope, default, and bounds contract for a single setting."""

    key: str
    scope: str  # "global" (server-synced) or "client" (local default)
    kind: str  # "bool", "int_enum", "int", or "float"
    default: Union[bool, int, float]
    min_val: Optional[float] = None
    max_val: Optional[float] = None
    allowed_values: Optional[tuple[int, ...]] = None


# Canonical 27-setting schema mirroring addons/main/XEH_preInit.sqf verbatim:
# 24 global server rules + 3 client preferences (useCustomProgressBar,
# enableTransferSound, enableAmmoSound).
SETTINGS_SPECS: tuple[SettingSpec, ...] = (
    # 1. General & Interaction
    SettingSpec("ivn_dumper_interactionType", "global", "int_enum", 0, 0, 5, (0, 1, 2, 3, 4, 5)),
    SettingSpec("ivn_dumper_ignoreLocked", "global", "bool", True),
    SettingSpec("ivn_dumper_interruptOnAction", "global", "bool", True),
    SettingSpec("ivn_dumper_useCustomProgressBar", "client", "bool", True),
    # 2. Timing & Interruption
    SettingSpec("ivn_dumper_dumpDuration", "global", "float", 3.0, 0.0, 30.0),
    SettingSpec("ivn_dumper_enableDumpScaling", "global", "bool", True),
    SettingSpec("ivn_dumper_enableCollectScaling", "global", "bool", True),
    SettingSpec("ivn_dumper_timeGround", "global", "float", 0.5, 0.0, 5.0),
    SettingSpec("ivn_dumper_timeBody", "global", "float", 1.5, 0.0, 10.0),
    SettingSpec("ivn_dumper_timeVehicle", "global", "float", 3.0, 0.0, 15.0),
    SettingSpec("ivn_dumper_maxDuration", "global", "float", 30.0, 1.0, 60.0),
    # 3. Dump Module
    SettingSpec("ivn_dumper_enableDump", "global", "bool", True),
    # 4. Collect Module
    SettingSpec("ivn_dumper_enableCollect", "global", "bool", True),
    SettingSpec("ivn_dumper_collectRadius", "global", "int", 15, 1, 50),
    SettingSpec("ivn_dumper_collectGround", "global", "bool", True),
    SettingSpec("ivn_dumper_collectBodies", "global", "bool", True),
    SettingSpec("ivn_dumper_collectVehicles", "global", "bool", False),
    # 5. Transfer Module
    SettingSpec("ivn_dumper_enableTransferWalk", "global", "bool", True),
    SettingSpec("ivn_dumper_enableTransferRadius", "global", "bool", True),
    SettingSpec("ivn_dumper_transferRadius", "global", "float", 25.0, 5.0, 50.0),
    SettingSpec("ivn_dumper_enableTransferSound", "client", "bool", True),
    # 6. Capacity / Weight Override
    SettingSpec("ivn_dumper_enableCapacityOverride", "global", "bool", True),
    SettingSpec("ivn_dumper_capacityMultiplier", "global", "float", 2.0, 1.0, 10.0),
    # 7. Ammo & Magazine Logistics
    SettingSpec("ivn_dumper_enableAmmoModule", "global", "bool", True),
    SettingSpec("ivn_dumper_enableTacticalModes", "global", "bool", True),
    SettingSpec("ivn_dumper_strictTracerCheck", "global", "bool", True),
    SettingSpec("ivn_dumper_enableAmmoSound", "client", "bool", True),
)

SETTINGS_BY_KEY: dict[str, SettingSpec] = {spec.key: spec for spec in SETTINGS_SPECS}
SETTINGS_BY_LOWER: dict[str, SettingSpec] = {spec.key.lower(): spec for spec in SETTINGS_SPECS}

# Legacy CBA setting line pattern: optional one or two `force` prefixes,
# `ivn_dumper_*` variable, `=`, boolean or numeric literal, and semicolon.
_CBA_LINE_RE = re.compile(
    r"""
    ^\s*
    (?:force\s+){0,2}                         # Optional CBA `force` / `force force`
    (?P<key>ivn_dumper_[A-Za-z0-9_]+)         # Setting identifier
    \s*=\s*
    (?P<val>
        true | false                          # SQF boolean literal
        | -?\d+(?:\.\d+)?                     # Integer or decimal number
    )
    \s*;\s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Declarative array tokenizer: permits ONLY brackets, commas, booleans,
# numbers, and double-quoted strings (rejecting any code blocks or identifiers).
_ARRAY_TOKEN_RE = re.compile(
    r"""
    \s*(?:
        (?P<LBRACKET>\[)                      # Open SQF array
        | (?P<RBRACKET>\])                    # Close SQF array
        | (?P<COMMA>,)                        # Array element delimiter
        | (?P<SEMI>;)                         # Optional trailing statement semicolon
        | (?P<STRING>"(?:""|[^"\r\n])*")      # Arma doubled-quote string literal
        | (?P<BOOL>\b(?:true|false)\b)        # Case-insensitive SQF boolean
        | (?P<NUMBER>-?\d+(?:\.\d+)?)         # Numeric literal
        | (?P<BAD>\S)                         # Anything else triggers rejection
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)


def _strip_sqf_comments(text: str) -> str:
    """Remove `//` and `/* ... */` comments while respecting Arma `""` strings.

    # [ARMA GOTCHA]
    # Arma SQF/config string literals escape quotes by doubling them (`""`),
    # NOT via backslash (`\"`). Stripping comments without honoring `""` strings
    # would corrupt strings containing `//` or `/*`.
    """
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            out.append(ch)
            i += 1
            while i < n:
                out.append(text[i])
                if text[i] == '"':
                    if i + 1 < n and text[i + 1] == '"':
                        out.append(text[i + 1])
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] not in ("\r", "\n"):
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            if end == -1:
                return text  # Let parser reject unterminated comment
            # Preserve newlines for accurate diagnostics
            out.append("\n" * text[i : end + 2].count("\n"))
            i = end + 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _parse_sqf_literal_array(cleaned_text: str) -> Any:
    """Strictly parse a nested SQF data array without executing any code.

    Raises:
        ValueError: If any unexpected token, identifier, `{...}` code block,
            or syntax error is encountered.
    """
    tokens: list[tuple[str, str]] = []
    pos = 0
    n = len(cleaned_text)
    while pos < n:
        match = _ARRAY_TOKEN_RE.match(cleaned_text, pos)
        if not match:
            break
        pos = match.end()
        kind = match.lastgroup
        if kind is None:
            continue
        if kind == "BAD":
            raise ValueError(
                f"Disallowed token or executable SQF syntax near '{match.group('BAD')}'."
            )
        tokens.append((kind, match.group(kind)))

    if not tokens:
        raise ValueError("Settings input is empty.")

    idx = 0

    def parse_value() -> Any:
        nonlocal idx
        if idx >= len(tokens):
            raise ValueError("Unexpected end of declarative settings array.")
        kind, val = tokens[idx]
        if kind == "LBRACKET":
            idx += 1
            items: list[Any] = []
            if idx < len(tokens) and tokens[idx][0] == "RBRACKET":
                idx += 1
                return items
            while True:
                items.append(parse_value())
                if idx >= len(tokens):
                    raise ValueError("Unterminated '[' array in settings.")
                if tokens[idx][0] == "COMMA":
                    idx += 1
                    continue
                if tokens[idx][0] == "RBRACKET":
                    idx += 1
                    return items
                raise ValueError(f"Expected ',' or ']' in array, got {tokens[idx][1]!r}.")
        if kind == "STRING":
            idx += 1
            # Unescape Arma doubled quotes (`""` -> `"`).
            return val[1:-1].replace('""', '"')
        if kind == "BOOL":
            idx += 1
            return val.lower() == "true"
        if kind == "NUMBER":
            idx += 1
            return float(val) if "." in val else int(val)
        raise ValueError(f"Unexpected token {val!r} in settings array.")

    result = parse_value()
    # Allow a single optional trailing semicolon after the root array.
    if idx < len(tokens) and tokens[idx][0] == "SEMI":
        idx += 1
    if idx != len(tokens):
        raise ValueError(f"Unexpected trailing token {tokens[idx][1]!r} after settings array.")
    return result


def _coerce_and_validate_value(spec: SettingSpec, raw_val: Any) -> Union[bool, int, float]:
    """Validate a single setting's literal type and bounds against ``spec``."""
    if spec.kind == "bool":
        if not isinstance(raw_val, bool):
            raise ValueError(
                f"Setting '{spec.key}' requires true/false boolean, got {raw_val!r}."
            )
        return raw_val

    # In Python, `isinstance(True, int)` is True — reject booleans for numeric keys!
    if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
        raise ValueError(
            f"Setting '{spec.key}' requires a numeric value, got {raw_val!r}."
        )

    if spec.kind == "int_enum":
        if isinstance(raw_val, float):
            if not raw_val.is_integer():
                raise ValueError(
                    f"Setting '{spec.key}' must be an integer option, got {raw_val!r}."
                )
            int_val = int(raw_val)
        else:
            int_val = raw_val
        if spec.allowed_values is not None and int_val not in spec.allowed_values:
            raise ValueError(
                f"Setting '{spec.key}' value {int_val} outside allowed options "
                f"{spec.allowed_values}."
            )
        return int_val

    if spec.kind == "int":
        if isinstance(raw_val, float):
            if not raw_val.is_integer():
                raise ValueError(
                    f"Setting '{spec.key}' must be a whole number, got {raw_val!r}."
                )
            num_val: Union[int, float] = int(raw_val)
        else:
            num_val = raw_val
    else:
        num_val = float(raw_val)

    if spec.min_val is not None and num_val < spec.min_val:
        raise ValueError(
            f"Setting '{spec.key}' value {num_val} is below minimum {spec.min_val}."
        )
    if spec.max_val is not None and num_val > spec.max_val:
        raise ValueError(
            f"Setting '{spec.key}' value {num_val} exceeds maximum {spec.max_val}."
        )
    return num_val


def _extract_pairs_from_array(parsed: Any) -> dict[str, Any]:
    """Extract key-value pairs from a validated `INVD_SETTINGS_EXPORT_V1` array."""
    if not isinstance(parsed, list) or not parsed:
        raise ValueError("Top-level settings export must be a non-empty SQF array.")

    # Format A: ["INVD_SETTINGS_EXPORT_V1", [globalPairs...], [clientPairs...]]
    if isinstance(parsed[0], str):
        if parsed[0] != "INVD_SETTINGS_EXPORT_V1":
            raise ValueError(
                f"Unsupported settings export header {parsed[0]!r}; "
                f"expected 'INVD_SETTINGS_EXPORT_V1'."
            )
        if len(parsed) != 3 or not isinstance(parsed[1], list) or not isinstance(parsed[2], list):
            raise ValueError(
                "INVD_SETTINGS_EXPORT_V1 array must have format "
                "['INVD_SETTINGS_EXPORT_V1', [globalPairs], [clientPairs]]."
            )
        pair_groups = [parsed[1], parsed[2]]
    # Format B: [[globalPairs...], [clientPairs...]] (2-tuple)
    elif (
        len(parsed) == 2
        and isinstance(parsed[0], list)
        and isinstance(parsed[1], list)
        and (not parsed[0] or isinstance(parsed[0][0], list))
        and (not parsed[1] or isinstance(parsed[1][0], list))
    ):
        pair_groups = [parsed[0], parsed[1]]
    # Format C: flat [[key, value], ...]
    elif all(isinstance(item, list) and len(item) == 2 and isinstance(item[0], str) for item in parsed):
        pair_groups = [parsed]
    else:
        raise ValueError("Unrecognized declarative settings array structure.")

    collected: dict[str, Any] = {}
    for group in pair_groups:
        for pair in group:
            if not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[0], str):
                raise ValueError(f"Each setting entry must be a [key, value] pair; got {pair!r}.")
            raw_key, raw_val = pair
            spec = SETTINGS_BY_LOWER.get(raw_key.strip().lower())
            if spec is None:
                raise ValueError(f"Unknown or disallowed setting key: {raw_key!r}.")
            collected[spec.key] = _coerce_and_validate_value(spec, raw_val)

    return collected


def _extract_pairs_from_cba_lines(cleaned_text: str) -> dict[str, Any]:
    """Parse legacy `force ivn_dumper_X = Y;` lines with strict line-by-line checks."""
    collected: dict[str, Any] = {}
    for line_no, raw_line in enumerate(cleaned_text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        match = _CBA_LINE_RE.match(stripped)
        if not match:
            raise ValueError(
                f"Disallowed or invalid CBA setting line {line_no}: {stripped!r}."
            )
        raw_key = match.group("key")
        raw_val_str = match.group("val")
        spec = SETTINGS_BY_LOWER.get(raw_key.lower())
        if spec is None:
            raise ValueError(f"Unknown or disallowed setting key on line {line_no}: {raw_key!r}.")

        if raw_val_str.lower() in ("true", "false"):
            parsed_val: Any = raw_val_str.lower() == "true"
        elif "." in raw_val_str:
            parsed_val = float(raw_val_str)
        else:
            parsed_val = int(raw_val_str)

        collected[spec.key] = _coerce_and_validate_value(spec, parsed_val)

    if not collected:
        raise ValueError("No valid Inventory Dumper settings were found in the input.")
    return collected


def _format_sqf_value(value: Union[bool, int, float]) -> str:
    """Format a validated Python primitive into canonical SQF literal text."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    return f"{value:g}"


def render_canonical_settings_sqf(
    globals_map: dict[str, Union[bool, int, float]],
    clients_map: dict[str, Union[bool, int, float]],
) -> str:
    """Emit a deterministic, side-effect-free `invd\\invd_settings.sqf` file.

    Args:
        globals_map: Validated dictionary of all 24 global server settings.
        clients_map: Validated dictionary of all 3 client preference defaults.

    Returns:
        Canonical SQF text evaluating to the `INVD_SETTINGS_EXPORT_V1` array.
    """
    global_lines = [
        f'        ["{spec.key}", {_format_sqf_value(globals_map[spec.key])}]'
        for spec in SETTINGS_SPECS
        if spec.scope == "global"
    ]
    client_lines = [
        f'        ["{spec.key}", {_format_sqf_value(clients_map[spec.key])}]'
        for spec in SETTINGS_SPECS
        if spec.scope == "client"
    ]

    return (
        "// INVD_SETTINGS_EXPORT_V1\n"
        "// Author: MichaelJMAD\n"
        "// Inventory Dumper: Logistics Edition - Baked Mission Settings\n"
        "// Declarative 2-tuple: [GlobalServerSettings (24), ClientDefaultPreferences (3)]\n"
        "// Pure declarative SQF data array — never modifies mission-root cba_settings.sqf.\n"
        "[\n"
        "    [\n"
        + ",\n".join(global_lines)
        + "\n    ],\n"
        "    [\n"
        + ",\n".join(client_lines)
        + "\n    ]\n"
        "]\n"
    )


def validate_settings_text(
    text: str,
) -> tuple[bool, Optional[dict[str, Any]], list[DiagnosticItem]]:
    """Validate user-provided Inventory Dumper settings using a zero-trust allowlist.

    Supports both native `INVD_SETTINGS_EXPORT_V1` declarative arrays and legacy
    `force ivn_dumper_X = Y;` CBA lines. Rejects unknown keys, out-of-range values,
    and arbitrary SQF code with ``INVD-DIAG-320``. Missing keys from older or
    partial exports are filled with safe defaults accompanied by ``INVD-DIAG-321``.

    Args:
        text: Raw pasted settings text or contents of an `invd_settings.sqf` file.

    Returns:
        Tuple of ``(is_valid, payload_dict_or_none, diagnostics)``. On success,
        ``payload_dict`` contains ``{"globals": dict, "clients": dict,
        "override_count": int, "canonical_sqf": str}``.
    """
    diags: list[DiagnosticItem] = []

    if text is None or not text.strip():
        diags.append(
            make_diag(
                "INVD-DIAG-320",
                technical_details="Custom settings input is blank.",
            )
        )
        return False, None, diags

    # Strip UTF-8 BOM if pasted/loaded from Notepad.
    normalized_text = text.lstrip("\ufeff")
    cleaned = _strip_sqf_comments(normalized_text).strip()
    if not cleaned:
        diags.append(
            make_diag(
                "INVD-DIAG-320",
                technical_details="Custom settings input contains only comments.",
            )
        )
        return False, None, diags

    try:
        if cleaned.startswith("["):
            parsed_raw = _parse_sqf_literal_array(cleaned)
            provided = _extract_pairs_from_array(parsed_raw)
        else:
            provided = _extract_pairs_from_cba_lines(cleaned)
    except ValueError as exc:
        diags.append(
            make_diag(
                "INVD-DIAG-320",
                technical_details=str(exc),
            )
        )
        return False, None, diags

    # Merge validated entries onto the canonical 27-setting default baseline.
    globals_map: dict[str, Union[bool, int, float]] = {}
    clients_map: dict[str, Union[bool, int, float]] = {}
    missing_keys: list[str] = []
    override_count = 0

    for spec in SETTINGS_SPECS:
        if spec.key in provided:
            val = provided[spec.key]
            if val != spec.default:
                override_count += 1
        else:
            val = spec.default
            missing_keys.append(spec.key)

        if spec.scope == "global":
            globals_map[spec.key] = val
        else:
            clients_map[spec.key] = val

    if missing_keys:
        diags.append(
            make_diag(
                "INVD-DIAG-321",
                technical_details=(
                    f"Provided {len(provided)}/{len(SETTINGS_SPECS)} settings; "
                    f"filled {len(missing_keys)} omitted key(s) with defaults: "
                    f"{', '.join(missing_keys[:6])}"
                    + ("..." if len(missing_keys) > 6 else "")
                ),
            )
        )

    canonical_sqf = render_canonical_settings_sqf(globals_map, clients_map)
    return (
        True,
        {
            "globals": globals_map,
            "clients": clients_map,
            "override_count": override_count,
            "canonical_sqf": canonical_sqf,
        },
        diags,
    )
