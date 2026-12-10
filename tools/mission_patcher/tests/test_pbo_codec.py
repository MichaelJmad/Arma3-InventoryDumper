"""Unit tests for the streaming Bohemia PBO codec and Arma 3 LZSS engine.

Validates uncompressed & LZSS (`0x43707273`) PBO round-trips, pre-window `0x20`
semantics, dual size/checksum error rejection (`INVD-DIAG-203`), streaming SHA-1
footer checks (`104`/`105`/`106`), encryption & obfuscation guards (`101`-`103`),
PBO-Slip path-traversal blocking (`201`), and non-Latin1 packing guards (`402`).

Safety Guarantee:
    All tests operate strictly inside pytest's temporary `tmp_path` directory.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

import pytest

from core.pbo_codec import (
    PBO_PACK_COMPRESSED,
    PBO_PACK_ENCRYPTED,
    PBO_VERS_MAGIC,
    PboError,
    compress_lzss,
    decompress_lzss,
    open_pbo,
    pack_pbo,
    pack_pbo_from_memory,
    validate_pbo_entry_path,
)


def test_lzss_round_trip_text_binary_and_rle() -> None:
    """Bohemia LZSS compress/decompress round-trips repetitive, binary, and empty buffers."""
    samples = [
        b"",
        b"A",
        b"A" * 64,  # Overlapping RLE match (rlen > rpos)
        b"class CfgFunctions { class A { file = \"scripts\"; }; };\r\n" * 40,
        bytes(range(256)) * 5 + b"\x00\xff\x20" * 100,
    ]
    for sample in samples:
        compressed = compress_lzss(sample)
        decompressed = decompress_lzss(compressed, len(sample), entry_name="sample.bin")
        assert decompressed == sample


def test_lzss_prewindow_space_fill_semantics() -> None:
    """Negative relative pointers before byte 0 decode as ASCII space (`0x20`)."""
    # Craft a minimal valid Bohemia LZSS stream starting with a back-reference
    # pointing 5 bytes before byte 0 for length 5 (5 ASCII spaces) + literal '!'.
    # Flags: bit 0 = 0 (pointer), bit 1 = 1 (literal '!') -> flags = 0b00000010 = 0x02.
    rpos = 5
    rlen = 5
    b0 = rpos & 0xFF
    b1 = ((rpos >> 4) & 0xF0) | ((rlen - 3) & 0x0F)
    expected = b"     !"
    csum = sum(expected) & 0xFFFFFFFF
    stream = bytes([0x02, b0, b1, ord("!")]) + struct.pack("<I", csum)

    assert decompress_lzss(stream, len(expected), entry_name="spaces.txt") == expected


def test_lzss_checksum_and_size_mismatch_rejected() -> None:
    """Corrupted 32-bit checksum or wrong expected_size raises INVD-DIAG-203."""
    raw = b"Inventory Dumper LZSS checksum test payload " * 10
    compressed = bytearray(compress_lzss(raw))

    # Flip last byte of the 4-byte checksum
    bad_csum = bytes(compressed[:-1]) + bytes([compressed[-1] ^ 0xFF])
    with pytest.raises(PboError) as exc_info:
        decompress_lzss(bad_csum, len(raw), entry_name="bad_csum.sqf")
    assert exc_info.value.diagnostic.code == "INVD-DIAG-203"

    # Wrong expected_size
    with pytest.raises(PboError) as exc_size:
        decompress_lzss(bytes(compressed), len(raw) + 5, entry_name="bad_len.sqf")
    assert exc_size.value.diagnostic.code == "INVD-DIAG-203"


def test_pack_pbo_clean_vers_header_and_sha1_verification(tmp_path: Path) -> None:
    """Packed mission PBO has empty Vers header, strips $PBOPREFIX$, and passes SHA-1."""
    stage = tmp_path / "mission"
    (stage / "sub").mkdir(parents=True)
    (stage / "mission.sqm").write_bytes(b"version=54;\nclass Mission {};\n")
    (stage / "sub" / "init.sqf").write_text("diag_log 'ok';\n", encoding="utf-8")
    (stage / "$PBOPREFIX$").write_text("should\\be\\stripped", encoding="latin-1")

    out_pbo = tmp_path / "out.Altis.pbo"
    count, sha1_hex, sha256_hex = pack_pbo(stage, out_pbo)

    assert count == 2
    assert len(sha1_hex) == 40
    assert len(sha256_hex) == 64

    archive = open_pbo(out_pbo, verify_sha1=True)
    assert archive.properties == {}
    assert archive.prefix == ""
    assert archive.sha1_footer_hex == sha1_hex
    assert archive.get_entry("$PBOPREFIX$") is None
    assert archive.get_entry("sub\\init.sqf") is not None


def test_pbo_corrupted_sha1_and_legacy_footer(tmp_path: Path) -> None:
    """Detects corrupted SHA-1 (104), legacy missing footer (105), and bad trailer (106)."""
    good_pbo = pack_pbo_from_memory(
        [("mission.sqm", b"class Mission {};\n")],
        tmp_path / "good.pbo",
    )

    # Corrupt 1 byte in footer -> INVD-DIAG-104
    bad_sha_path = tmp_path / "corrupt_sha.pbo"
    raw = bytearray(good_pbo.read_bytes())
    raw[-1] ^= 0x01
    bad_sha_path.write_bytes(raw)
    with pytest.raises(PboError) as exc_104:
        open_pbo(bad_sha_path, verify_sha1=True)
    assert exc_104.value.diagnostic.code == "INVD-DIAG-104"

    # Legacy footerless PBO -> WARNING INVD-DIAG-105
    legacy_pbo = pack_pbo_from_memory(
        [("mission.sqm", b"class Mission {};\n")],
        tmp_path / "legacy.pbo",
        omit_sha1_footer=True,
    )
    arch = open_pbo(legacy_pbo, verify_sha1=True)
    assert any(d.code == "INVD-DIAG-105" for d in arch.diagnostics)

    # Malformed 7-byte trailer -> FATAL INVD-DIAG-106
    bad_trailer = tmp_path / "bad_trailer.pbo"
    bad_trailer.write_bytes(legacy_pbo.read_bytes() + b"GARBAGE")
    with pytest.raises(PboError) as exc_106:
        open_pbo(bad_trailer, verify_sha1=True)
    assert exc_106.value.diagnostic.code == "INVD-DIAG-106"


def test_pbo_rejects_encrypted_unknown_fourcc_duplicate_and_pboslip(tmp_path: Path) -> None:
    """Rejects .ebo/Encr (101), unknown fourcc (102), duplicate entries (103), and PBO-Slip (201)."""
    # 1. .ebo file -> 101
    ebo = tmp_path / "dlc.ebo"
    ebo.write_bytes(b"fake")
    with pytest.raises(PboError) as exc_ebo:
        open_pbo(ebo)
    assert exc_ebo.value.diagnostic.code == "INVD-DIAG-101"

    def _write_raw_single_entry(name: bytes, fourcc: int, payload: bytes, path: Path) -> Path:
        hdr = bytearray()
        hdr.extend(name + b"\x00")
        hdr.extend(struct.pack("<5I", fourcc, len(payload), 0, 0, len(payload)))
        hdr.append(0)
        hdr.extend(struct.pack("<5I", 0, 0, 0, 0, 0))
        combined = bytes(hdr) + payload
        path.write_bytes(combined + b"\x00" + hashlib.sha1(combined).digest())
        return path

    # 2. Encr fourcc -> 101
    encr_pbo = _write_raw_single_entry(b"mission.sqm", PBO_PACK_ENCRYPTED, b"abc", tmp_path / "encr.pbo")
    with pytest.raises(PboError) as exc_encr:
        open_pbo(encr_pbo)
    assert exc_encr.value.diagnostic.code == "INVD-DIAG-101"

    # 3. Unknown fourcc -> 102
    unk_pbo = _write_raw_single_entry(b"mission.sqm", 0x12345678, b"abc", tmp_path / "unk.pbo")
    with pytest.raises(PboError) as exc_unk:
        open_pbo(unk_pbo)
    assert exc_unk.value.diagnostic.code == "INVD-DIAG-102"

    # 4. Duplicate case-insensitive entries (obfuscation) -> 103
    dup_pbo = pack_pbo_from_memory(
        [("Mission.sqm", b"a"), ("mission.sqm", b"b")],
        tmp_path / "dup.pbo",
    )
    with pytest.raises(PboError) as exc_dup:
        open_pbo(dup_pbo)
    assert exc_dup.value.diagnostic.code == "INVD-DIAG-103"

    # 5. PBO-Slip path traversal -> 201
    for evil in ("..\\escape.txt", "/etc/passwd", "C:\\Windows\\evil.dll", "a\\..\\b.sqf"):
        with pytest.raises(PboError) as exc_slip:
            validate_pbo_entry_path(evil)
        assert exc_slip.value.diagnostic.code == "INVD-DIAG-201"


def test_pbo_lzss_archive_extraction_emits_diag_202(tmp_path: Path) -> None:
    """Extracting a PBO with Bohemia LZSS compressed entries decompresses cleanly with INVD-DIAG-202."""
    script_body = ("// Wasteland server init\n" + "diag_log 'tick';\n" * 50).encode("utf-8")
    pbo_path = pack_pbo_from_memory(
        [
            ("mission.sqm", b"version=54;\nclass Mission {};\n"),
            ("server\\init.sqf", script_body),
        ],
        tmp_path / "wasteland.Stratis.pbo",
        compress_names={"server\\init.sqf"},
    )

    archive = open_pbo(pbo_path, verify_sha1=True)
    init_entry = archive.get_entry("server\\init.sqf")
    assert init_entry is not None
    assert init_entry.packing_method == PBO_PACK_COMPRESSED

    stage = tmp_path / "extracted"
    _files, diags = archive.extract_entries(archive.entries, stage)
    assert any(d.code == "INVD-DIAG-202" for d in diags)
    assert (stage / "server" / "init.sqf").read_bytes() == script_body


def test_pack_pbo_rejects_non_latin1_filename(tmp_path: Path) -> None:
    """Non-Latin1 filenames inside staging directory fail cleanly with INVD-DIAG-402."""
    stage = tmp_path / "unicode_mission"
    stage.mkdir()
    (stage / "mission.sqm").write_text("class Mission {};\n", encoding="utf-8")
    (stage / "миссия_тест.sqf").write_text("// Cyrillic filename\n", encoding="utf-8")

    with pytest.raises(PboError) as exc_402:
        pack_pbo(stage, tmp_path / "out.Altis.pbo")
    assert exc_402.value.diagnostic.code == "INVD-DIAG-402"
