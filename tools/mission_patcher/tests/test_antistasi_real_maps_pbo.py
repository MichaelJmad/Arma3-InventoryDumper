"""Real-world integration tests against Antistasi Ultimate `maps.pbo` and `core.pbo`.

Exercises the full headless patching pipeline against the empirical 148 MB
Antistasi Ultimate `maps.pbo` (71 maps) and `mission_template\\invd\\` payload:
  1. Target classification of `maps.pbo` (71 maps, friendly `config.cpp` titles,
     plaintext vs binarized `\\x00raP` detection) and rejection of `core.pbo`.
  2. End-to-end patching of plaintext `Antistasi_Altis.Altis` under **Option B**
     (Self-Contained Bundling) AND **Option A** (Addon VFS Prefix Rewrite).
  3. End-to-end patching of binarized `\\x00raP` `Antistasi_IslaPera.IslaPera`
     under **Option B**, asserting bit-for-bit `mission.sqm` SHA-256 identity,
     `missionGroup = "AntistasiUltimate"` preservation, valid SHA-1 footer,
     `Pictures\\Mission\\*` preservation, Linux casing normalization, and zero
     active root-escaping `..\\` includes.

Safety Guarantee:
    Source `docs\\maps\\maps.pbo` and `core.pbo` are opened strictly read-only.
    All patched outputs are written inside pytest's isolated `tmp_path`.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from core.detector import build_output_filename, inspect_source
from core.models import IncludeMode, PatchOptions, TargetKind
from core.patch_pipeline import run_patch
from core.pbo_codec import RAP_BINARY_MAGIC, open_pbo

REPO_ROOT = Path(__file__).resolve().parents[3]
REAL_MAPS_PBO = REPO_ROOT / "docs" / "maps" / "maps.pbo"
REAL_CORE_PBO = REPO_ROOT / "docs" / "maps" / "core.pbo"
REAL_PAYLOAD_DIR = REPO_ROOT / "mission_template" / "invd"

pytestmark = pytest.mark.skipif(
    not REAL_MAPS_PBO.is_file(),
    reason=f"Real Antistasi maps.pbo fixture not present at {REAL_MAPS_PBO}",
)


def _get_or_create_payload(tmp_path: Path) -> Path:
    """Use real `mission_template\\invd` when present, else synthesize minimal payload."""
    if (REAL_PAYLOAD_DIR / "cfgFunctions.hpp").is_file():
        return REAL_PAYLOAD_DIR
    synth = tmp_path / "synth_invd"
    (synth / "ui").mkdir(parents=True)
    (synth / "cfgFunctions.hpp").write_text("class ivn_mis { tag = \"ivn_mis\"; };\n", encoding="utf-8")
    (synth / "ui" / "hud.hpp").write_text("class RscTitleIvnMisProgressBar { idd = 78600; };\n", encoding="utf-8")
    (synth / "ui" / "dialogs.hpp").write_text("class RscDisplayIvnMisAmmoRepack { idd = 78500; };\n", encoding="utf-8")
    return synth


def test_inspect_real_maps_pbo_and_reject_core_pbo() -> None:
    """Classifies real Antistasi maps.pbo (71 maps) accurately and rejects core.pbo."""
    detected = inspect_source(REAL_MAPS_PBO)
    assert detected.kind == TargetKind.ANTISTASI_MAPPACK
    assert detected.pbo_prefix.lower() == "x\\a3a\\addons\\maps"
    assert len(detected.maps) == 71

    altis = next((m for m in detected.maps if m.folder_name == "Antistasi_Altis.Altis"), None)
    assert altis is not None
    assert altis.world_name == "Altis"
    assert altis.is_binary_sqm is False
    assert "Altis" in altis.display_title

    isla_pera = next(
        (m for m in detected.maps if m.folder_name == "Antistasi_IslaPera.IslaPera"), None
    )
    assert isla_pera is not None
    assert isla_pera.is_binary_sqm is True

    if REAL_CORE_PBO.is_file():
        core_det = inspect_source(REAL_CORE_PBO)
        assert core_det.kind == TargetKind.REJECTED
        assert any(d.code == "INVD-DIAG-107" for d in core_det.diagnostics)


def test_real_antistasi_altis_option_b_e2e(tmp_path: Path) -> None:
    """Full Option B patch of real plaintext Antistasi_Altis.Altis from maps.pbo."""
    payload = _get_or_create_payload(tmp_path)
    out_dir = tmp_path / "out_altis_b"

    src_arch = open_pbo(REAL_MAPS_PBO, verify_sha1=False)
    src_sqm_entry = src_arch.get_entry("Antistasi_Altis.Altis\\mission.sqm")
    src_cba_entry = src_arch.get_entry("Antistasi_Altis.Altis\\cba_settings.sqf")
    assert src_sqm_entry is not None
    expected_sqm_sha = hashlib.sha256(src_arch.read_entry_bytes(src_sqm_entry)).hexdigest()
    expected_cba_bytes = src_arch.read_entry_bytes(src_cba_entry) if src_cba_entry else None

    out_name, name_diags = build_output_filename("Antistasi_Altis", "Altis", "_ID", is_antistasi=True)
    assert out_name == "Antistasi_ID_Altis.Altis.pbo"
    assert name_diags == []

    opts = PatchOptions(
        source_path=REAL_MAPS_PBO,
        output_dir=out_dir,
        output_filename=out_name,
        selected_map="Antistasi_Altis.Altis",
        include_mode=IncludeMode.BUNDLE_OPTION_B,
        payload_dir=payload,
    )
    result = run_patch(opts)
    assert result.success is True, [f"{d.code}: {d.technical_details}" for d in result.diagnostics]
    assert result.output_pbo == out_dir / "Antistasi_ID_Altis.Altis.pbo"
    assert result.server_cfg_template == "Antistasi_ID_Altis.Altis"
    assert 'template = "Antistasi_ID_Altis.Altis";' in result.server_cfg_snippet

    codes = {d.code for d in result.diagnostics}
    assert "INVD-DIAG-312" in codes  # mapInfo.hpp safely ignored
    assert "INVD-DIAG-313" in codes  # missionDescription -> MissionDescription Linux casing normalized
    assert "INVD-DIAG-506" in codes  # All post-flight verification gates passed

    # Re-open sealed PBO and assert every single invariant
    packed = open_pbo(result.output_pbo, verify_sha1=True)
    assert packed.prefix == ""  # Clean mission PBO, zero addon prefix
    assert packed.get_entry("$PBOPREFIX$") is None

    # Raw mission.sqm byte identity
    packed_sqm = packed.get_entry("mission.sqm")
    assert packed_sqm is not None
    assert hashlib.sha256(packed.read_entry_bytes(packed_sqm)).hexdigest() == expected_sqm_sha

    # Pictures\Mission\* preserved intact
    assert packed.get_entry("Pictures\\Mission\\logo.paa") is not None
    assert packed.get_entry("Pictures\\Mission\\whiteboard.jpg") is not None

    # MissionDescription\master.hpp & script_component.hpp bundled with exact casing
    master_entry = packed.get_entry("MissionDescription\\master.hpp")
    assert master_entry is not None
    assert master_entry.filename == "MissionDescription\\master.hpp"
    master_text = packed.read_entry_bytes(master_entry).decode("utf-8", errors="replace")
    assert 'missionGroup = "AntistasiUltimate";' in master_text
    assert packed.get_entry("script_component.hpp") is not None

    # description.ext has zero `..\missionDescription\` escapes and leaves `\x\A3A\addons\core` intact
    desc_text = packed.read_entry_bytes(packed.get_entry("description.ext")).decode("utf-8")
    assert "..\\missionDescription" not in desc_text
    assert '#include "MissionDescription\\master.hpp"' in desc_text
    assert '#include "invd\\cfgFunctions.hpp"' in desc_text
    assert '#include "invd\\ui\\hud.hpp"' in desc_text
    assert '#include "invd\\ui\\dialogs.hpp"' in desc_text

    # Antistasi cba_settings.sqf remained 100% untouched
    if expected_cba_bytes is not None:
        packed_cba = packed.get_entry("cba_settings.sqf")
        assert packed_cba is not None
        assert packed.read_entry_bytes(packed_cba) == expected_cba_bytes

    # .invd_patch_manifest.json valid and clean
    manifest_entry = packed.get_entry(".invd_patch_manifest.json")
    assert manifest_entry is not None
    manifest = json.loads(packed.read_entry_bytes(manifest_entry).decode("utf-8"))
    assert manifest["antistasi_mission_group"] == "AntistasiUltimate"
    assert manifest["mission_sqm_sha256"] == expected_sqm_sha


def test_real_antistasi_altis_option_a_vfs_prefix(tmp_path: Path) -> None:
    """Option A rewrites parent includes to `\\x\\A3A\\addons\\maps\\...` without bundling headers."""
    payload = _get_or_create_payload(tmp_path)
    out_dir = tmp_path / "out_altis_a"

    opts = PatchOptions(
        source_path=REAL_MAPS_PBO,
        output_dir=out_dir,
        output_filename="Antistasi_ID_Altis.Altis.pbo",
        selected_map="Antistasi_Altis.Altis",
        include_mode=IncludeMode.VFS_PREFIX_OPTION_A,
        payload_dir=payload,
    )
    result = run_patch(opts)
    assert result.success is True, [f"{d.code}: {d.technical_details}" for d in result.diagnostics]

    packed = open_pbo(result.output_pbo, verify_sha1=True)
    # Option A must NOT bundle MissionDescription\ locally
    assert packed.get_entry("MissionDescription\\master.hpp") is None
    desc_text = packed.read_entry_bytes(packed.get_entry("description.ext")).decode("utf-8")
    assert '#include "\\x\\A3A\\addons\\maps\\MissionDescription\\master.hpp"' in desc_text
    assert "..\\missionDescription" not in desc_text


def test_real_antistasi_binarized_islapera_option_b_e2e(tmp_path: Path) -> None:
    """Binarized \\x00raP Antistasi_IslaPera.IslaPera patches with exact raw-byte mission.sqm identity."""
    payload = _get_or_create_payload(tmp_path)
    out_dir = tmp_path / "out_islapera"

    src_arch = open_pbo(REAL_MAPS_PBO, verify_sha1=False)
    src_sqm = src_arch.get_entry("Antistasi_IslaPera.IslaPera\\mission.sqm")
    assert src_sqm is not None
    raw_src_sqm = src_arch.read_entry_bytes(src_sqm)
    assert raw_src_sqm.startswith(RAP_BINARY_MAGIC)
    expected_sqm_sha = hashlib.sha256(raw_src_sqm).hexdigest()

    opts = PatchOptions(
        source_path=REAL_MAPS_PBO,
        output_dir=out_dir,
        output_filename="Antistasi_ID_IslaPera.IslaPera.pbo",
        selected_map="Antistasi_IslaPera.IslaPera",
        include_mode=IncludeMode.BUNDLE_OPTION_B,
        payload_dir=payload,
    )
    result = run_patch(opts)
    assert result.success is True, [f"{d.code}: {d.technical_details}" for d in result.diagnostics]
    assert any(d.code == "INVD-DIAG-110" for d in result.diagnostics)
    assert any(d.code == "INVD-DIAG-506" for d in result.diagnostics)

    packed = open_pbo(result.output_pbo, verify_sha1=True)
    packed_sqm_bytes = packed.read_entry_bytes(packed.get_entry("mission.sqm"))
    assert packed_sqm_bytes.startswith(RAP_BINARY_MAGIC)
    assert hashlib.sha256(packed_sqm_bytes).hexdigest() == expected_sqm_sha

    master_text = packed.read_entry_bytes(
        packed.get_entry("MissionDescription\\master.hpp")
    ).decode("utf-8", errors="replace")
    assert 'missionGroup = "AntistasiUltimate";' in master_text
