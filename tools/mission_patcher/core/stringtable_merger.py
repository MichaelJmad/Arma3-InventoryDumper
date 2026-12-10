"""Fault-tolerant Arma 3 `stringtable.xml` merger and `<Original>` normalizer.

Injects Inventory Dumper's `<Package name="InventoryDumper">` block into a
mission's root `stringtable.xml` without breaking malformed community XML
comments (such as Antistasi's `<!--> ... </-->`), while preserving exact
filename casing, UTF-8 BOM, and line endings.

Safety Guarantee:
    Never overwrites or erases existing mission translation packages. If an
    existing `stringtable.xml` is structurally damaged or missing a closing
    `</Project>` tag, it is left 100% untouched and `INVD-DIAG-315` is emitted
    so Inventory Dumper's built-in SQF localization fallback handles display
    strings seamlessly.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from core.diagnostics import make_diag
from core.models import DiagnosticItem

# Matches any existing `<Package name="InventoryDumper">...</Package>` block
# for idempotent replacement on re-patch or removal on unpatch.
_EXISTING_INVD_PKG_RE = re.compile(
    r"""
    [ \t]*                                    # Optional leading indentation
    <Package\b[^>]*                           # Opening Package tag
    \bname\s*=\s*["']InventoryDumper["']      # Exact InventoryDumper package name
    [^>]*>                                    # Rest of opening tag
    .*?                                       # Inner keys/containers
    </Package>                                # Matching closing Package tag
    [ \t]*\r?\n?                              # Trailing newline cleanup
    """,
    re.IGNORECASE | re.DOTALL | re.VERBOSE,
)

# Matches the closing `</Project>` tag (case-insensitive) for fault-tolerant insertion.
_CLOSE_PROJECT_RE = re.compile(
    r"""
    </\s*Project\s*>
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Matches `<Key ID="...">...</Key>` blocks inside the payload's clean stringtable.xml
# so we can ensure every key carries BOTH `<Original>` and `<English>`.
_KEY_BLOCK_RE = re.compile(
    r"""
    (?P<open><Key\b[^>]*>)                    # Opening Key tag with ID attribute
    (?P<body>.*?)                             # Language children
    (?P<close></Key>)                         # Closing Key tag
    """,
    re.IGNORECASE | re.DOTALL | re.VERBOSE,
)

_ORIGINAL_TAG_RE = re.compile(
    r"""
    <Original\b[^>]*>.*?</Original>
    """,
    re.IGNORECASE | re.DOTALL | re.VERBOSE,
)

_ENGLISH_TAG_RE = re.compile(
    r"""
    (?P<indent>[ \t]*)<English\b[^>]*>(?P<text>.*?)</English>
    """,
    re.IGNORECASE | re.DOTALL | re.VERBOSE,
)

_PACKAGE_INNER_RE = re.compile(
    r"""
    <Package\b[^>]*>(?P<inner>.*?)</Package>
    """,
    re.IGNORECASE | re.DOTALL | re.VERBOSE,
)


@dataclass
class StringtableMergeResult:
    """Outcome summary returned by ``merge_stringtable``."""

    merged: bool
    created_new: bool
    target_filename: Optional[str]
    diagnostics: list[DiagnosticItem]


def _find_existing_stringtable(mission_dir: Path) -> Optional[Path]:
    """Locate root `stringtable.xml` case-insensitively, preserving disk casing."""
    try:
        for child in mission_dir.iterdir():
            if child.is_file() and child.name.lower() == "stringtable.xml":
                return child
    except OSError:
        return None
    return None


def normalize_invd_package_xml(payload_stringtable_xml: str) -> str:
    """Normalize payload keys into a `<Package name="InventoryDumper">` block.

    # [ARMA GOTCHA]
    # Arma 3 falls back to `<Original>` whenever a player's client language
    # (German, French, Russian, etc.) lacks an explicit translation tag. If a
    # `<Key>` only contains `<English>` and no `<Original>`, non-English clients
    # render completely blank scroll/ACE menu entries! This normalizer guarantees
    # every key carries both `<Original>` and `<English>`.

    Args:
        payload_stringtable_xml: Raw XML text from the payload's `stringtable.xml`.

    Returns:
        Clean `<Package name="InventoryDumper">...</Package>` XML snippet.
    """
    inner_blocks = [m.group("inner") for m in _PACKAGE_INNER_RE.finditer(payload_stringtable_xml)]
    combined_inner = "\n".join(inner_blocks) if inner_blocks else payload_stringtable_xml

    def _ensure_original(match: re.Match[str]) -> str:
        open_tag = match.group("open")
        body = match.group("body")
        close_tag = match.group("close")
        if _ORIGINAL_TAG_RE.search(body):
            return match.group(0)
        eng_match = _ENGLISH_TAG_RE.search(body)
        if not eng_match:
            return match.group(0)
        indent = eng_match.group("indent")
        eng_text = eng_match.group("text")
        original_line = f"{indent}<Original>{eng_text}</Original>\n"
        insert_pos = eng_match.start()
        new_body = body[:insert_pos] + original_line + body[insert_pos:]
        return f"{open_tag}{new_body}{close_tag}"

    normalized_inner = _KEY_BLOCK_RE.sub(_ensure_original, combined_inner).strip("\r\n")
    return (
        '    <Package name="InventoryDumper">\n'
        f"{normalized_inner}\n"
        "    </Package>\n"
    )


def merge_stringtable(
    mission_dir: Path,
    payload_stringtable_path: Optional[Path] = None,
    payload_stringtable_xml: Optional[str] = None,
) -> StringtableMergeResult:
    """Merge Inventory Dumper translations into a mission's root `stringtable.xml`.

    Uses fault-tolerant text splicing right before the closing `</Project>` tag
    rather than a strict DOM round-trip so community missions containing quirks
    like `<!--> ... </-->` survive completely intact.

    Args:
        mission_dir: Staged mission root directory.
        payload_stringtable_path: Path to the payload's `stringtable.xml`.
        payload_stringtable_xml: Direct XML string override (used in unit tests).

    Returns:
        ``StringtableMergeResult`` detailing whether the file was created,
        merged, or skipped safely with ``INVD-DIAG-315``.
    """
    diags: list[DiagnosticItem] = []

    raw_payload_xml = payload_stringtable_xml
    if raw_payload_xml is None and payload_stringtable_path is not None:
        if payload_stringtable_path.is_file():
            raw_payload_xml = payload_stringtable_path.read_text(
                encoding="utf-8-sig", errors="replace"
            )

    if not raw_payload_xml or not raw_payload_xml.strip():
        return StringtableMergeResult(
            merged=False,
            created_new=False,
            target_filename=None,
            diagnostics=diags,
        )

    package_block = normalize_invd_package_xml(raw_payload_xml)
    existing_path = _find_existing_stringtable(mission_dir)

    # Case 1: Mission has no existing stringtable.xml -> create a clean one.
    if existing_path is None:
        out_path = mission_dir / "stringtable.xml"
        full_xml = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<Project name="Mission">\n'
            f"{package_block}"
            "</Project>\n"
        )
        out_path.write_text(full_xml, encoding="utf-8")
        return StringtableMergeResult(
            merged=True,
            created_new=True,
            target_filename=out_path.name,
            diagnostics=diags,
        )

    # Case 2: Existing stringtable.xml -> preserve casing, BOM, and line endings.
    raw_bytes = existing_path.read_bytes()
    has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw_bytes.decode("latin-1")
        except Exception as exc:
            diags.append(
                make_diag(
                    "INVD-DIAG-315",
                    technical_details=(
                        f"Could not decode existing '{existing_path.name}': {exc}"
                    ),
                )
            )
            return StringtableMergeResult(
                merged=False,
                created_new=False,
                target_filename=existing_path.name,
                diagnostics=diags,
            )

    # Detect CRLF vs LF style so diffs remain clean.
    newline = "\r\n" if "\r\n" in text else "\n"

    # Idempotently strip any previous `<Package name="InventoryDumper">` block.
    cleaned_text = _EXISTING_INVD_PKG_RE.sub("", text)

    # Locate the final `</Project>` closing tag without running a brittle XML parser.
    project_matches = list(_CLOSE_PROJECT_RE.finditer(cleaned_text))
    if not project_matches:
        diags.append(
            make_diag(
                "INVD-DIAG-315",
                technical_details=(
                    f"Existing '{existing_path.name}' has no closing </Project> tag; "
                    f"left file completely untouched."
                ),
            )
        )
        return StringtableMergeResult(
            merged=False,
            created_new=False,
            target_filename=existing_path.name,
            diagnostics=diags,
        )

    last_close = project_matches[-1]
    insert_at = last_close.start()
    styled_pkg = package_block.replace("\r\n", "\n").replace("\n", newline)

    prefix = cleaned_text[:insert_at]
    if prefix and not prefix.endswith(("\n", "\r")):
        prefix += newline

    merged_text = prefix + styled_pkg + cleaned_text[insert_at:]
    out_bytes = (b"\xef\xbb\xbf" if has_bom else b"") + merged_text.encode("utf-8")
    existing_path.write_bytes(out_bytes)

    return StringtableMergeResult(
        merged=True,
        created_new=False,
        target_filename=existing_path.name,
        diagnostics=diags,
    )


def remove_invd_stringtable_package(
    mission_dir: Path,
    created_by_patcher: bool = False,
) -> bool:
    """Remove the injected `<Package name="InventoryDumper">` block during unpatch.

    Args:
        mission_dir: Staged mission directory being unpatched.
        created_by_patcher: If True and no other `<Package>` blocks remain,
            delete the patcher-created `stringtable.xml` completely.

    Returns:
        True if `stringtable.xml` was modified or removed.
    """
    existing_path = _find_existing_stringtable(mission_dir)
    if existing_path is None:
        return False

    raw_bytes = existing_path.read_bytes()
    has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    text = raw_bytes.decode("utf-8-sig", errors="replace")

    stripped, count = _EXISTING_INVD_PKG_RE.subn("", text)
    if count == 0:
        return False

    # If the patcher originally created stringtable.xml and no other packages exist,
    # remove the entire file cleanly.
    if created_by_patcher and "<package" not in stripped.lower():
        existing_path.unlink(missing_ok=True)
        return True

    out_bytes = (b"\xef\xbb\xbf" if has_bom else b"") + stripped.encode("utf-8")
    existing_path.write_bytes(out_bytes)
    return True
