"""Streaming Bohemia Interactive PBO binary codec and Arma 3 LZSS engine.

Reads, validates, extracts, and packs Arma 3 `.pbo` archives in pure Python
without invoking external binaries. Supports uncompressed (`0x0`) and Bohemia
LZSS (`Cprs` / `0x43707273`) entries, streaming 1 MB chunked SHA-1 footer
verification, duplicate-entry obfuscation detection, PBO-Slip path-traversal
defense, and raw-byte passthrough for binarized `\\x00raP` files.

Safety Guarantee:
    Read operations never mutate source `.pbo` archives. Extraction validates
    every archive path against PBO-Slip traversal before touching disk. Newly
    packed mission PBOs always omit addon `prefix` headers and `$PBOPREFIX$`
    files so Arma 3 loads them cleanly from `mpmissions/`.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import hashlib
import os
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, Iterable, Optional

from core.diagnostics import make_diag
from core.models import DiagnosticItem, Severity

# Bohemia Interactive PBO four-character packing identifiers (uint32 LE).
PBO_PACK_UNCOMPRESSED = 0x00000000
PBO_VERS_MAGIC = 0x56657273  # 'Vers' header property block marker
PBO_PACK_COMPRESSED = 0x43707273  # 'Cprs' Bohemia LZSS compressed payload
PBO_PACK_ENCRYPTED = 0x456E6372  # 'Encr' encrypted archive (rejected)

# Binarized Arma 3 config / mission.sqm magic header (`\x00raP`).
RAP_BINARY_MAGIC = b"\x00raP"

# Streaming chunk size (1 MB) so 150 MB+ map packs hash at constant memory.
STREAM_CHUNK_SIZE = 1024 * 1024

# Drive-letter prefix detector for PBO-Slip defense (e.g., "C:\..." or "D:foo").
_DRIVE_PREFIX_RE = re.compile(
    r"""
    ^[A-Za-z]:          # Leading Windows drive specifier
    """,
    re.VERBOSE,
)


class PboError(Exception):
    """Structured exception carrying an ``INVD-DIAG-*`` diagnostic item."""

    def __init__(self, diagnostic: DiagnosticItem) -> None:
        super().__init__(f"[{diagnostic.code}] {diagnostic.title}: {diagnostic.technical_details}")
        self.diagnostic = diagnostic


@dataclass
class PboEntry:
    """Metadata for a single file entry inside a parsed Bohemia PBO archive.

    Attributes:
        filename: Exact Latin-1 relative path recorded in the PBO header table.
        packing_method: Packing fourcc (`0x0` uncompressed or `0x43707273` LZSS).
        original_size: Uncompressed byte size (meaningful when compressed).
        reserved: Reserved uint32 field from Bohemia PBO header.
        timestamp: Unix epoch mtime stored in the header.
        data_size: Stored byte size inside the PBO data section.
        data_offset: Byte offset from start of the `.pbo` file to entry bytes.
    """

    filename: str
    packing_method: int
    original_size: int
    reserved: int
    timestamp: int
    data_size: int
    data_offset: int

    @property
    def is_compressed(self) -> bool:
        """Return True when this entry uses Bohemia LZSS (`Cprs`) compression."""
        return self.packing_method == PBO_PACK_COMPRESSED

    @property
    def uncompressed_size(self) -> int:
        """Return the logical byte size once decompressed."""
        if self.is_compressed:
            return self.original_size
        return self.data_size


@dataclass
class PboArchive:
    """Parsed read-only index of a Bohemia Interactive `.pbo` archive.

    Attributes:
        path: Filesystem path to the `.pbo` archive.
        properties: Key-value metadata decoded from the `Vers` header block.
        entries: Ordered list of file entries as declared in the header table.
        data_start: Byte offset where the data payload section begins.
        data_end: Byte offset immediately following the last entry's bytes.
        file_size: Total `.pbo` byte length on disk.
        sha1_footer_hex: Lowercase hex SHA-1 from the 21-byte footer, if present.
        diagnostics: Warnings/informational findings recorded while opening.
    """

    path: Path
    properties: dict[str, str]
    entries: list[PboEntry]
    data_start: int
    data_end: int
    file_size: int
    sha1_footer_hex: Optional[str] = None
    diagnostics: list[DiagnosticItem] = field(default_factory=list)
    _lower_index: dict[str, PboEntry] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self) -> None:
        self._lower_index = {entry.filename.lower(): entry for entry in self.entries}

    @property
    def prefix(self) -> str:
        """Return the addon VFS prefix from `Vers` properties or `$PBOPREFIX$`."""
        for key, value in self.properties.items():
            if key.lower() == "prefix" and value.strip():
                return value.strip().strip("\\/")
        pbo_prefix_entry = self.get_entry("$PBOPREFIX$")
        if pbo_prefix_entry is not None and pbo_prefix_entry.data_size <= 512:
            try:
                raw = self.read_entry_bytes(pbo_prefix_entry)
                decoded = raw.decode("latin-1", errors="ignore").strip().strip("\\/")
                if decoded:
                    return decoded
            except PboError:
                pass
        return ""

    def get_entry(self, rel_path: str) -> Optional[PboEntry]:
        """Look up an entry case-insensitively using either slash style.

        Args:
            rel_path: Relative archive path (forward or backslashes accepted).

        Returns:
            Matching ``PboEntry`` or ``None`` if absent.
        """
        norm = rel_path.replace("/", "\\").lstrip("\\").lower()
        return self._lower_index.get(norm)

    def peek_entry_bytes(self, entry: PboEntry, max_bytes: int = 16) -> bytes:
        """Read the leading bytes of an entry for magic-header inspection.

        For compressed entries, full decompression is used so callers always
        inspect the true logical leading bytes (e.g., ``\\x00raP``).

        Args:
            entry: Target ``PboEntry`` from this archive.
            max_bytes: Maximum number of leading bytes to return.

        Returns:
            Up to ``max_bytes`` leading logical bytes of the entry.
        """
        if entry.is_compressed:
            return self.read_entry_bytes(entry)[:max_bytes]
        with self.path.open("rb") as fh:
            fh.seek(entry.data_offset)
            return fh.read(min(entry.data_size, max_bytes))

    def read_entry_bytes(self, entry: PboEntry) -> bytes:
        """Read and, if necessary, LZSS-decompress a single archive entry.

        Args:
            entry: Target ``PboEntry`` belonging to this archive.

        Returns:
            Uncompressed raw bytes for ``entry``.

        Raises:
            PboError: With ``INVD-DIAG-203`` if LZSS size or checksum fails, or
                ``INVD-DIAG-106`` if the entry extends past EOF.
        """
        with self.path.open("rb") as fh:
            fh.seek(entry.data_offset)
            raw = fh.read(entry.data_size)

        if len(raw) != entry.data_size:
            raise PboError(
                make_diag(
                    "INVD-DIAG-106",
                    technical_details=(
                        f"Truncated entry '{entry.filename}': expected "
                        f"{entry.data_size} bytes, got {len(raw)}."
                    ),
                )
            )

        if entry.is_compressed:
            return decompress_lzss(raw, entry.original_size, entry_name=entry.filename)
        return raw

    def extract_entries(
        self,
        entries: Iterable[PboEntry],
        dest_root: Path,
        strip_prefix: str = "",
        skip_pboprefix: bool = True,
    ) -> tuple[list[Path], list[DiagnosticItem]]:
        """Extract selected entries safely into an isolated staging directory.

        Args:
            entries: Iterable of ``PboEntry`` objects to write to disk.
            dest_root: Target staging directory (must be isolated temp folder).
            strip_prefix: Optional leading subfolder prefix to strip (e.g.,
                ``"Antistasi_Altis.Altis\\"``).
            skip_pboprefix: Omit ``$PBOPREFIX$`` files when extracting standalone
                mission trees.

        Returns:
            Tuple of ``(extracted_paths, diagnostics)``.

        Raises:
            PboError: With ``INVD-DIAG-201`` on PBO-Slip path traversal or
                ``INVD-DIAG-203`` on LZSS decompression failure.
        """
        dest_resolved = dest_root.resolve()
        dest_resolved.mkdir(parents=True, exist_ok=True)
        extracted: list[Path] = []
        diags: list[DiagnosticItem] = []
        lzss_count = 0

        norm_strip = strip_prefix.replace("/", "\\")
        if norm_strip and not norm_strip.endswith("\\"):
            norm_strip += "\\"
        norm_strip_low = norm_strip.lower()

        with self.path.open("rb") as fh:
            for entry in entries:
                safe_entry_path = validate_pbo_entry_path(entry.filename)
                rel = safe_entry_path

                if norm_strip_low:
                    if not rel.lower().startswith(norm_strip_low):
                        continue
                    rel = rel[len(norm_strip):]
                    if not rel:
                        continue

                if skip_pboprefix and rel.lower() == "$pboprefix$":
                    continue

                # Re-validate after prefix stripping and verify resolved path
                # stays strictly inside dest_root (defense-in-depth).
                rel = validate_pbo_entry_path(rel)
                target = (dest_resolved / Path(*rel.split("\\"))).resolve()
                try:
                    target.relative_to(dest_resolved)
                except ValueError as exc:
                    raise PboError(
                        make_diag(
                            "INVD-DIAG-201",
                            technical_details=(
                                f"Entry '{entry.filename}' resolved outside staging "
                                f"root '{dest_resolved}'."
                            ),
                        )
                    ) from exc

                fh.seek(entry.data_offset)
                raw = fh.read(entry.data_size)
                if len(raw) != entry.data_size:
                    raise PboError(
                        make_diag(
                            "INVD-DIAG-106",
                            technical_details=(
                                f"Truncated data while extracting '{entry.filename}'."
                            ),
                        )
                    )

                if entry.is_compressed:
                    payload = decompress_lzss(
                        raw, entry.original_size, entry_name=entry.filename
                    )
                    lzss_count += 1
                else:
                    payload = raw

                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
                extracted.append(target)

        if lzss_count > 0:
            diags.append(
                make_diag(
                    "INVD-DIAG-202",
                    technical_details=(
                        f"Decompressed and checksum-verified {lzss_count} Bohemia LZSS "
                        f"(0x43707273) archive entries."
                    ),
                )
            )

        return extracted, diags


def validate_pbo_entry_path(raw_path: str) -> str:
    """Validate and normalize a PBO internal filename against PBO-Slip attacks.

    # [ARMA GOTCHA]
    # Bohemia PBO entry names use Windows backslashes (`\\`) encoded in Latin-1
    # without any leading slash. Malicious or malformed PBOs can embed `..\\`,
    # leading slashes, or Windows drive letters (`C:`) to escape extraction dirs.

    Args:
        raw_path: Raw relative path read from a PBO header table.

    Returns:
        Normalized backslash-separated relative path safe for local extraction.

    Raises:
        PboError: With ``INVD-DIAG-201`` if the path attempts traversal or is illegal.
    """
    if not raw_path or "\x00" in raw_path:
        raise PboError(
            make_diag(
                "INVD-DIAG-201",
                technical_details=f"Empty or NUL-containing PBO entry path: {raw_path!r}",
            )
        )

    if raw_path.startswith(("\\", "/")) or _DRIVE_PREFIX_RE.match(raw_path):
        raise PboError(
            make_diag(
                "INVD-DIAG-201",
                technical_details=f"Absolute or drive-qualified PBO entry blocked: {raw_path!r}",
            )
        )

    normalized = raw_path.replace("/", "\\")
    parts = normalized.split("\\")
    for part in parts:
        if part in ("", ".", "..") or ":" in part:
            raise PboError(
                make_diag(
                    "INVD-DIAG-201",
                    technical_details=f"Illegal traversal component in PBO entry: {raw_path!r}",
                )
            )

    return normalized


def decompress_lzss(
    compressed: bytes,
    expected_size: int,
    entry_name: str = "<stream>",
) -> bytes:
    """Decompress a Bohemia Interactive Arma 3 LZSS (`0x43707273`) stream.

    # [ARMA GOTCHA]
    # Arma's LZSS variant (`SSCompress`) differs from textbook Okumura LZSS in
    # three critical ways:
    #   1. Back-reference pointers are 12-bit RELATIVE offsets backward from the
    #      current output position (`cur - rpos`), not absolute ring indices.
    #   2. Any negative index before byte 0 reads ASCII space (`0x20`).
    #   3. The stream terminates with a 4-byte little-endian unsigned 32-bit
    #      additive byte checksum (`sum(output) & 0xFFFFFFFF`), which we enforce
    #      strictly alongside exact `expected_size` length equality.

    Args:
        compressed: Raw compressed entry bytes (including trailing 4-byte checksum).
        expected_size: Exact uncompressed byte length declared in PBO header.
        entry_name: Entry name used in diagnostic messages on integrity failure.

    Returns:
        Verified uncompressed byte buffer of length ``expected_size``.

    Raises:
        PboError: With ``INVD-DIAG-203`` if truncated, malformed, length-mismatched,
            or checksum-mismatched.
    """
    if expected_size < 0:
        raise PboError(
            make_diag(
                "INVD-DIAG-203",
                technical_details=f"Negative expected_size ({expected_size}) for '{entry_name}'.",
            )
        )

    if len(compressed) < 4:
        raise PboError(
            make_diag(
                "INVD-DIAG-203",
                technical_details=(
                    f"LZSS stream for '{entry_name}' is shorter than the mandatory "
                    f"4-byte checksum ({len(compressed)} bytes)."
                ),
            )
        )

    out = bytearray()
    src_len = len(compressed)
    data_limit = src_len - 4  # Reserve trailing 4 bytes for uint32 checksum
    pos = 0

    while len(out) < expected_size:
        if pos >= data_limit:
            raise PboError(
                make_diag(
                    "INVD-DIAG-203",
                    technical_details=(
                        f"Unexpected end of LZSS stream for '{entry_name}' at "
                        f"{len(out)}/{expected_size} output bytes."
                    ),
                )
            )

        flags = compressed[pos]
        pos += 1

        for bit_idx in range(8):
            if len(out) >= expected_size:
                break

            if (flags >> bit_idx) & 1:
                # Bit = 1: literal raw byte
                if pos >= data_limit:
                    raise PboError(
                        make_diag(
                            "INVD-DIAG-203",
                            technical_details=(
                                f"Truncated LZSS literal byte in '{entry_name}' "
                                f"at offset {pos}."
                            ),
                        )
                    )
                out.append(compressed[pos])
                pos += 1
            else:
                # Bit = 0: 2-byte relative backward reference pointer
                if pos + 2 > data_limit:
                    raise PboError(
                        make_diag(
                            "INVD-DIAG-203",
                            technical_details=(
                                f"Truncated LZSS back-reference in '{entry_name}' "
                                f"at offset {pos}."
                            ),
                        )
                    )
                b0 = compressed[pos]
                b1 = compressed[pos + 1]
                pos += 2

                # 12-bit relative backward distance: low 8 bits in b0, high 4 bits in b1[7:4].
                rpos = b0 | ((b1 & 0xF0) << 4)
                # Match length: low 4 bits of b1 biased by +3 (range 3..18 bytes).
                rlen = (b1 & 0x0F) + 3

                if rpos == 0:
                    raise PboError(
                        make_diag(
                            "INVD-DIAG-203",
                            technical_details=(
                                f"Invalid zero LZSS relative pointer in '{entry_name}' "
                                f"at output byte {len(out)}."
                            ),
                        )
                    )

                if len(out) + rlen > expected_size:
                    raise PboError(
                        make_diag(
                            "INVD-DIAG-203",
                            technical_details=(
                                f"LZSS match overflows declared original_size in "
                                f"'{entry_name}' ({len(out) + rlen} > {expected_size})."
                            ),
                        )
                    )

                # Byte-by-byte copy naturally supports BOTH negative pre-window
                # space-fill (`0x20`) AND overlapping RLE self-copies (`rlen > rpos`).
                start_index = len(out) - rpos
                for step in range(rlen):
                    src_index = start_index + step
                    if src_index < 0:
                        out.append(0x20)
                    else:
                        out.append(out[src_index])

    if len(out) != expected_size:
        raise PboError(
            make_diag(
                "INVD-DIAG-203",
                technical_details=(
                    f"LZSS output length mismatch for '{entry_name}': "
                    f"got {len(out)}, expected {expected_size}."
                ),
            )
        )

    # Trailing 4 bytes must sit immediately after the compressed payload.
    if pos != data_limit:
        raise PboError(
            make_diag(
                "INVD-DIAG-203",
                technical_details=(
                    f"Trailing garbage or misaligned checksum in LZSS stream for "
                    f"'{entry_name}': consumed {pos}, expected {data_limit}."
                ),
            )
        )

    (expected_csum,) = struct.unpack_from("<I", compressed, data_limit)
    actual_csum = sum(out) & 0xFFFFFFFF
    if actual_csum != expected_csum:
        raise PboError(
            make_diag(
                "INVD-DIAG-203",
                technical_details=(
                    f"LZSS checksum mismatch for '{entry_name}': "
                    f"computed 0x{actual_csum:08X}, expected 0x{expected_csum:08X}."
                ),
            )
        )

    return bytes(out)


def compress_lzss(data: bytes) -> bytes:
    """Compress raw bytes into Bohemia Interactive Arma 3 LZSS (`0x43707273`) format.

    Used by automated unit tests and round-trip verification harnesses to build
    spec-compliant compressed PBO payloads.

    Args:
        data: Uncompressed raw byte buffer.

    Returns:
        Bohemia LZSS compressed stream with trailing 4-byte unsigned additive
        checksum.
    """
    out = bytearray()
    n = len(data)
    pos = 0

    while pos < n:
        flag_pos = len(out)
        out.append(0)  # Placeholder for 8-item flag byte
        flags = 0

        for bit_idx in range(8):
            if pos >= n:
                break

            best_len = 0
            best_dist = 0
            max_match = min(18, n - pos)

            if max_match >= 3:
                window_start = max(0, pos - 4095)
                # Search backward for longest match within the 12-bit window.
                # Includes overlapping matches (start + k >= pos) because the
                # decoder appends byte-by-byte.
                candidate_prefix = data[pos : pos + 3]
                search_start = window_start
                while search_start < pos:
                    found = data.find(candidate_prefix, search_start, pos + 2)
                    if found == -1 or found >= pos:
                        break
                    dist = pos - found
                    if dist <= 4095:
                        match_len = 3
                        while (
                            match_len < max_match
                            and data[found + (match_len % dist)] == data[pos + match_len]
                        ):
                            match_len += 1
                        if match_len > best_len:
                            best_len = match_len
                            best_dist = dist
                            if best_len == max_match:
                                break
                    search_start = found + 1

            if best_len >= 3:
                # Bit = 0: 2-byte relative backward pointer
                b0 = best_dist & 0xFF
                b1 = ((best_dist >> 4) & 0xF0) | ((best_len - 3) & 0x0F)
                out.append(b0)
                out.append(b1)
                pos += best_len
            else:
                # Bit = 1: literal byte
                flags |= 1 << bit_idx
                out.append(data[pos])
                pos += 1

        out[flag_pos] = flags

    checksum = sum(data) & 0xFFFFFFFF
    out.extend(struct.pack("<I", checksum))
    return bytes(out)


def _read_cstring(fh: BinaryIO, max_len: int = 4096) -> str:
    """Read a NUL-terminated Latin-1 string from a binary stream."""
    buf = bytearray()
    while True:
        ch = fh.read(1)
        if not ch:
            raise PboError(
                make_diag(
                    "INVD-DIAG-106",
                    technical_details="Unexpected EOF while reading PBO header string.",
                )
            )
        if ch == b"\x00":
            return buf.decode("latin-1")
        buf.extend(ch)
        if len(buf) > max_len:
            raise PboError(
                make_diag(
                    "INVD-DIAG-106",
                    technical_details=f"PBO header string exceeded {max_len} bytes.",
                )
            )


def _compute_stream_sha1(fh: BinaryIO, length: int) -> bytes:
    """Hash ``length`` bytes from offset 0 in constant 1 MB streaming chunks."""
    fh.seek(0)
    hasher = hashlib.sha1()
    remaining = length
    while remaining > 0:
        chunk = fh.read(min(STREAM_CHUNK_SIZE, remaining))
        if not chunk:
            break
        hasher.update(chunk)
        remaining -= len(chunk)
    return hasher.digest()


def open_pbo(path: Path, verify_sha1: bool = True) -> PboArchive:
    """Open, parse, and validate a Bohemia Interactive `.pbo` archive read-only.

    Enforces encryption rejection (`INVD-DIAG-101`), unknown fourcc rejection
    (`INVD-DIAG-102`), duplicate case-insensitive obfuscation rejection
    (`INVD-DIAG-103`), streaming SHA-1 trailer validation (`104`/`105`/`106`),
    and PBO-Slip path validation (`201`).

    Args:
        path: Path to the source `.pbo` archive.
        verify_sha1: When True, verify the 21-byte SHA-1 footer via 1 MB streaming.

    Returns:
        Parsed ``PboArchive`` ready for inspection and selective extraction.

    Raises:
        PboError: On any fatal structural, security, or checksum violation.
    """
    pbo_path = Path(path)
    if pbo_path.suffix.lower() == ".ebo":
        raise PboError(
            make_diag(
                "INVD-DIAG-101",
                technical_details=f"File '{pbo_path.name}' uses encrypted .ebo extension.",
            )
        )

    try:
        file_size = pbo_path.stat().st_size
        fh_ctx = pbo_path.open("rb")
    except OSError as exc:
        raise PboError(
            make_diag(
                "INVD-DIAG-001",
                technical_details=f"Unable to open '{pbo_path}': {exc}",
            )
        ) from exc

    properties: dict[str, str] = {}
    raw_entries: list[tuple[str, int, int, int, int, int]] = []
    seen_lower: set[str] = set()
    diags: list[DiagnosticItem] = []

    with fh_ctx as fh:
        # Parse variable-length Bohemia PBO directory table until NUL terminator.
        while True:
            name = _read_cstring(fh)
            meta = fh.read(20)
            if len(meta) < 20:
                raise PboError(
                    make_diag(
                        "INVD-DIAG-106",
                        technical_details="Truncated 20-byte PBO header entry.",
                    )
                )
            packing_method, orig_size, reserved, timestamp, data_size = struct.unpack(
                "<5I", meta
            )

            # Vers property block (empty filename + 'Vers' fourcc).
            if name == "" and packing_method == PBO_VERS_MAGIC:
                while True:
                    prop_key = _read_cstring(fh)
                    if prop_key == "":
                        break
                    prop_val = _read_cstring(fh)
                    properties[prop_key] = prop_val
                continue

            # Header directory terminator (empty filename + zeroed metadata).
            if name == "" and packing_method == 0 and data_size == 0:
                break

            # Enforce supported packing methods strictly.
            if packing_method == PBO_PACK_ENCRYPTED:
                raise PboError(
                    make_diag(
                        "INVD-DIAG-101",
                        technical_details=(
                            f"Entry '{name}' uses Bohemia encrypted fourcc 0x456E6372."
                        ),
                    )
                )
            if packing_method not in (PBO_PACK_UNCOMPRESSED, PBO_PACK_COMPRESSED):
                raise PboError(
                    make_diag(
                        "INVD-DIAG-102",
                        technical_details=(
                            f"Entry '{name}' uses unsupported packing fourcc "
                            f"0x{packing_method:08X}."
                        ),
                    )
                )

            # Validate path safety & reject case-insensitive duplicate obfuscation.
            norm_name = validate_pbo_entry_path(name)
            norm_low = norm_name.lower()
            if norm_low in seen_lower:
                raise PboError(
                    make_diag(
                        "INVD-DIAG-103",
                        technical_details=(
                            f"Duplicate case-insensitive PBO entry detected: '{name}'."
                        ),
                    )
                )
            seen_lower.add(norm_low)
            raw_entries.append(
                (norm_name, packing_method, orig_size, reserved, timestamp, data_size)
            )

        data_start = fh.tell()
        entries: list[PboEntry] = []
        cursor = data_start
        for norm_name, packing_method, orig_size, reserved, timestamp, data_size in raw_entries:
            entries.append(
                PboEntry(
                    filename=norm_name,
                    packing_method=packing_method,
                    original_size=orig_size,
                    reserved=reserved,
                    timestamp=timestamp,
                    data_size=data_size,
                    data_offset=cursor,
                )
            )
            cursor += data_size

        data_end = cursor
        if data_end > file_size:
            raise PboError(
                make_diag(
                    "INVD-DIAG-106",
                    technical_details=(
                        f"PBO entries exceed file size ({data_end} > {file_size} bytes)."
                    ),
                )
            )

        # Inspect and verify trailing SHA-1 footer.
        trailer_len = file_size - data_end
        sha1_hex: Optional[str] = None

        if trailer_len == 0:
            diags.append(
                make_diag(
                    "INVD-DIAG-105",
                    technical_details=(
                        f"Archive '{pbo_path.name}' ends cleanly at data_end={data_end} "
                        f"without a 21-byte SHA-1 footer."
                    ),
                )
            )
        elif trailer_len == 21:
            fh.seek(data_end)
            trailer = fh.read(21)
            if trailer[0] != 0x00:
                raise PboError(
                    make_diag(
                        "INVD-DIAG-106",
                        technical_details=(
                            f"Expected leading 0x00 byte before SHA-1 footer, "
                            f"found 0x{trailer[0]:02X}."
                        ),
                    )
                )
            expected_sha1 = trailer[1:21]
            sha1_hex = expected_sha1.hex()
            if verify_sha1:
                actual_sha1 = _compute_stream_sha1(fh, data_end)
                if actual_sha1 != expected_sha1:
                    raise PboError(
                        make_diag(
                            "INVD-DIAG-104",
                            technical_details=(
                                f"SHA-1 mismatch in '{pbo_path.name}': "
                                f"computed {actual_sha1.hex()}, footer {sha1_hex}."
                            ),
                        )
                    )
        else:
            raise PboError(
                make_diag(
                    "INVD-DIAG-106",
                    technical_details=(
                        f"Unexpected trailing byte count after PBO data block: "
                        f"{trailer_len} bytes (expected 0 or 21)."
                    ),
                )
            )

    return PboArchive(
        path=pbo_path,
        properties=properties,
        entries=entries,
        data_start=data_start,
        data_end=data_end,
        file_size=file_size,
        sha1_footer_hex=sha1_hex,
        diagnostics=diags,
    )


def pack_pbo(
    source_dir: Path,
    output_pbo: Path,
    properties: Optional[dict[str, str]] = None,
) -> tuple[int, str, str]:
    """Pack a mission staging directory into a clean, uncompressed Arma 3 `.pbo`.

    # [ARMA GOTCHA]
    # Standalone mission PBOs in `mpmissions/` MUST NOT carry an addon `prefix`
    # property or a `$PBOPREFIX$` file; otherwise Arma 3 treats paths as addon
    # VFS references instead of mission-relative paths. Every internal path MUST
    # use Windows backslashes (`\\`) encoded strictly in Latin-1.

    Args:
        source_dir: Staged mission directory containing `mission.sqm` at root.
        output_pbo: Destination path for the newly written `.pbo` file.
        properties: Optional `Vers` key-value properties (defaults to empty clean
            `Vers` header for standalone mission PBOs).

    Returns:
        Tuple of ``(file_count, pbo_sha1_hex, output_file_sha256_hex)``.

    Raises:
        PboError: With ``INVD-DIAG-402`` on non-Latin1 paths or ``INVD-DIAG-401``
            on filesystem write failures.
    """
    src_root = Path(source_dir)
    out_path = Path(output_pbo)

    files_to_pack: list[tuple[str, Path, int, int]] = []
    for root, _dirs, filenames in os.walk(src_root):
        for fname in filenames:
            low = fname.lower()
            if low.endswith((".pbo", ".bisign", ".bak")) or low == "$pboprefix$":
                continue
            full_path = Path(root) / fname
            rel_posix = full_path.relative_to(src_root).as_posix()
            norm_path = rel_posix.replace("/", "\\")

            # Enforce strict Bohemia Latin-1 path encoding before writing anything.
            try:
                norm_path.encode("latin-1")
            except UnicodeEncodeError as exc:
                raise PboError(
                    make_diag(
                        "INVD-DIAG-402",
                        technical_details=(
                            f"Path '{norm_path}' cannot be encoded in Latin-1 for PBO header."
                        ),
                    )
                ) from exc

            stat = full_path.stat()
            files_to_pack.append((norm_path, full_path, int(stat.st_mtime), stat.st_size))

    # Deterministic case-insensitive ordering for reproducible builds.
    files_to_pack.sort(key=lambda item: item[0].lower())

    header = bytearray()
    # Entry 0: Clean Vers header block (no addon prefix unless explicitly given).
    header.append(0)
    header.extend(struct.pack("<5I", PBO_VERS_MAGIC, 0, 0, 0, 0))
    if properties:
        for prop_k, prop_v in properties.items():
            header.extend(prop_k.encode("latin-1") + b"\x00")
            header.extend(prop_v.encode("latin-1") + b"\x00")
    header.append(0)  # Terminate Vers property key-value list

    # File entry directory table (all uncompressed 0x0).
    for norm_path, _full_path, mtime, size in files_to_pack:
        header.extend(norm_path.encode("latin-1") + b"\x00")
        header.extend(struct.pack("<5I", PBO_PACK_UNCOMPRESSED, 0, 0, mtime, size))

    # Directory table terminator entry.
    header.append(0)
    header.extend(struct.pack("<5I", 0, 0, 0, 0, 0))

    pbo_sha1 = hashlib.sha1()
    file_sha256 = hashlib.sha256()

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("wb") as out_fh:
            out_fh.write(header)
            pbo_sha1.update(header)
            file_sha256.update(header)

            for _norm_path, full_path, _mtime, _size in files_to_pack:
                with full_path.open("rb") as in_fh:
                    while True:
                        chunk = in_fh.read(STREAM_CHUNK_SIZE)
                        if not chunk:
                            break
                        out_fh.write(chunk)
                        pbo_sha1.update(chunk)
                        file_sha256.update(chunk)

            sha1_digest = pbo_sha1.digest()
            footer = b"\x00" + sha1_digest
            out_fh.write(footer)
            file_sha256.update(footer)
    except OSError as exc:
        raise PboError(
            make_diag(
                "INVD-DIAG-401",
                technical_details=f"Failed writing PBO '{out_path}': {exc}",
            )
        ) from exc

    return len(files_to_pack), sha1_digest.hex(), file_sha256.hexdigest()


def pack_pbo_from_memory(
    entries: list[tuple[str, bytes]],
    output_pbo: Path,
    properties: Optional[dict[str, str]] = None,
    compress_names: Optional[set[str]] = None,
    omit_sha1_footer: bool = False,
) -> Path:
    """Build a `.pbo` directly from in-memory `(path, bytes)` entries.

    Primarily used to assemble realistic test archives (including Bohemia LZSS
    entries, addon `prefix` headers, and legacy footerless PBOs).

    Args:
        entries: Sequence of ``(relative_path, raw_bytes)`` tuples.
        output_pbo: Destination `.pbo` path.
        properties: Optional `Vers` property dictionary.
        compress_names: Optional set of lowercase relative paths to compress
            using Bohemia LZSS (`0x43707273`).
        omit_sha1_footer: When True, omit the 21-byte SHA-1 trailer to simulate
            a legacy PBO archive.

    Returns:
        Path to the created `.pbo` file.
    """
    compress_set = {name.replace("/", "\\").lower() for name in (compress_names or set())}
    prepared: list[tuple[str, int, int, bytes]] = []
    for raw_name, raw_bytes in entries:
        norm = raw_name.replace("/", "\\")
        if norm.lower() in compress_set:
            cbytes = compress_lzss(raw_bytes)
            prepared.append((norm, PBO_PACK_COMPRESSED, len(raw_bytes), cbytes))
        else:
            prepared.append((norm, PBO_PACK_UNCOMPRESSED, 0, raw_bytes))

    header = bytearray()
    header.append(0)
    header.extend(struct.pack("<5I", PBO_VERS_MAGIC, 0, 0, 0, 0))
    if properties:
        for prop_k, prop_v in properties.items():
            header.extend(prop_k.encode("latin-1") + b"\x00")
            header.extend(prop_v.encode("latin-1") + b"\x00")
    header.append(0)

    body = bytearray()
    for norm, pm, orig_sz, payload in prepared:
        header.extend(norm.encode("latin-1") + b"\x00")
        header.extend(struct.pack("<5I", pm, orig_sz, 0, 0, len(payload)))
        body.extend(payload)

    header.append(0)
    header.extend(struct.pack("<5I", 0, 0, 0, 0, 0))

    combined = bytes(header) + bytes(body)
    out_path = Path(output_pbo)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as fh:
        fh.write(combined)
        if not omit_sha1_footer:
            fh.write(b"\x00" + hashlib.sha1(combined).digest())
    return out_path
