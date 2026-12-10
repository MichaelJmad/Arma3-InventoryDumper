"""End-to-end pipeline tests covering synthetic missions, safety gates, re-patch, unpatch, and updater.

Validates:
  - Arma 3 single-dot filename sanitization (`Antistasi.ID.Altis.Altis` -> `Antistasi_ID_Altis.Altis.pbo`).
  - LZSS-compressed standalone mission (A3Wasteland / Liberation style) with deep
    `#include`s, `CfgRemoteExec mode = 1`, malformed `stringtable.xml`, and custom
    settings bake-in without touching `cba_settings.sqf`.
  - Non-Antistasi generic `MULTI_MISSION_ADDON` pack emitting `INVD-DIAG-112` WARNING.
  - Forbidden output zone guards (`INVD-DIAG-003`: Steam Workshop, `!Workshop`,
    `@Mod\\addons`, and source overwrite).
  - Re-patch idempotency (`INVD-DIAG-109`, zero duplicate sentinels/packages) and
    clean `run_unpatch()` restoration.
  - `payload_updater.resolve_payload()` offline fallback (`INVD-DIAG-008`), verified
    SHA-256 download flow, and tampered-SHA-256 rejection.
  - `detector.scan_steam_and_local_sources()` crash-free behavior.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import hashlib
import io
import json
import urllib.error
import zipfile
from pathlib import Path

import pytest

from core import detector, payload_updater
from core.detector import build_output_filename, inspect_source, scan_steam_and_local_sources
from core.models import IncludeMode, PatchOptions, TargetKind
from core.patch_pipeline import run_patch, run_preflight, run_unpatch
from core.pbo_codec import open_pbo, pack_pbo_from_memory


def _make_payload_fixture(root: Path) -> Path:
    """Create a complete synthetic `invd/` payload directory for isolated tests."""
    invd = root / "payload" / "invd"
    (invd / "ui").mkdir(parents=True, exist_ok=True)
    (invd / "functions" / "main").mkdir(parents=True, exist_ok=True)
    (invd / "cfgFunctions.hpp").write_text(
        'class ivn_mis {\n    tag = "ivn_mis";\n    class main { file = "invd\\functions\\main"; class missionPreInit { preInit = 1; }; };\n};\n',
        encoding="utf-8",
    )
    (invd / "ui" / "hud.hpp").write_text(
        "class RscTitleIvnMisProgressBar { idd = 78600; };\n",
        encoding="utf-8",
    )
    (invd / "ui" / "dialogs.hpp").write_text(
        "class Invd_RscText {};\nclass RscDisplayIvnMisAmmoRepack { idd = 78500; };\n",
        encoding="utf-8",
    )
    (invd / "functions" / "main" / "fn_missionPreInit.sqf").write_text(
        "// preInit stub\n", encoding="utf-8"
    )
    (invd / "stringtable_package.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<Project name="InventoryDumper">\n'
        '    <Package name="InventoryDumper">\n'
        '        <Key ID="STR_ivn_dumper_Category">\n'
        '            <English>Inventory Dumper: Logistics Edition</English>\n'
        '        </Key>\n'
        '    </Package>\n'
        '</Project>\n',
        encoding="utf-8",
    )
    return invd


def test_single_dot_filename_sanitization_cases() -> None:
    """Enforces Arma 3 single-dot grammar across Antistasi, generic, and dotted stems."""
    name1, d1 = build_output_filename("Antistasi_Altis", "Altis", "_ID", is_antistasi=True)
    assert name1 == "Antistasi_ID_Altis.Altis.pbo"
    assert d1 == []

    name2, d2 = build_output_filename("KP_Liberation", "Altis", "_ID", is_antistasi=False)
    assert name2 == "KP_Liberation_ID.Altis.pbo"
    assert d2 == []

    # Dotted Antistasi input: Antistasi.ID.Altis.Altis -> Antistasi_ID_Altis.Altis.pbo + INVD-DIAG-006
    name3, d3 = build_output_filename("Antistasi.ID.Altis.Altis", "Altis", "_ID", is_antistasi=True)
    assert name3 == "Antistasi_ID_Altis.Altis.pbo"
    assert any(d.code == "INVD-DIAG-006" for d in d3)

    # Dotted generic version stem: A3Wasteland_v1.4 -> A3Wasteland_v1_4_ID.Stratis.pbo + INVD-DIAG-006
    name4, d4 = build_output_filename("A3Wasteland_v1.4", "Stratis", "_ID", is_antistasi=False)
    assert name4 == "A3Wasteland_v1_4_ID.Stratis.pbo"
    assert any(d.code == "INVD-DIAG-006" for d in d4)


def test_e2e_lzss_wasteland_custom_settings_repatch_and_unpatch(tmp_path: Path) -> None:
    """Full lifecycle: LZSS standalone PBO -> Patch -> Re-Patch (idempotent) -> Clean Unpatch."""
    payload = _make_payload_fixture(tmp_path)
    sqm_bytes = b"version=54;\nclass Mission { class Intel { briefingName=\"Wasteland\"; }; };\n"
    expected_sqm_sha = hashlib.sha256(sqm_bytes).hexdigest()
    orig_cba = b"// Server ACE/TFAR CBA settings\nforce ace_medical_level = 2;\n"

    src_pbo = pack_pbo_from_memory(
        [
            ("mission.sqm", sqm_bytes),
            ("cba_settings.sqf", orig_cba),
            (
                "description.ext",
                (
                    'briefingName = "A3Wasteland Stratis";\n'
                    '#include "cfg\\funcs.hpp"\n'
                    '#include "cfg\\remote.hpp"\n'
                ).encode("utf-8"),
            ),
            (
                "cfg\\funcs.hpp",
                b"class CfgFunctions {\n    class A3W { class init {}; };\n};\n",
            ),
            (
                "cfg\\remote.hpp",
                b"class CfgRemoteExec {\n    class Functions {\n        mode = 1;\n        class A3W_fnc_buy {};\n    };\n};\n",
            ),
            (
                "Stringtable.xml",
                (
                    '<?xml version="1.0" encoding="utf-8"?>\n'
                    '<Project name="Wasteland">\n'
                    '  <Package name="Wasteland">\n'
                    '    <!--> Malformed community comment </-->\n'
                    '    <Key ID="STR_W_TITLE"><Original>Wasteland</Original></Key>\n'
                    '  </Package>\n'
                    '</Project>\n'
                ).encode("utf-8"),
            ),
        ],
        tmp_path / "src" / "A3Wasteland_v1.4.Stratis.pbo",
        compress_names={"cfg\\funcs.hpp", "cfg\\remote.hpp"},
    )

    out_dir = tmp_path / "out"
    custom_cba_settings = (
        "force ivn_dumper_collectRadius = 40;\n"
        "force ivn_dumper_capacityMultiplier = 4.5;\n"
        "force ivn_dumper_enableAmmoSound = false;\n"
    )
    out_name, _ = build_output_filename("A3Wasteland_v1.4", "Stratis", "_ID")
    assert out_name == "A3Wasteland_v1_4_ID.Stratis.pbo"

    # --- Pass 1: Initial Patch ---
    res1 = run_patch(
        PatchOptions(
            source_path=src_pbo,
            output_dir=out_dir,
            output_filename=out_name,
            custom_settings_text=custom_cba_settings,
            payload_dir=payload,
            keep_unpacked_copy=True,
        )
    )
    assert res1.success is True, [f"{d.code}: {d.technical_details}" for d in res1.diagnostics]
    assert res1.output_pbo is not None
    assert res1.unpacked_dir is not None and res1.unpacked_dir.is_dir()
    assert any(d.code == "INVD-DIAG-202" for d in res1.diagnostics)  # LZSS decompressed
    assert any(d.code == "INVD-DIAG-321" for d in res1.diagnostics)  # Partial settings filled

    arch1 = open_pbo(res1.output_pbo, verify_sha1=True)
    assert hashlib.sha256(arch1.read_entry_bytes(arch1.get_entry("mission.sqm"))).hexdigest() == expected_sqm_sha
    assert arch1.read_entry_bytes(arch1.get_entry("cba_settings.sqf")) == orig_cba  # Untouched!

    baked_settings = arch1.read_entry_bytes(arch1.get_entry("invd\\invd_settings.sqf")).decode("utf-8")
    assert '["ivn_dumper_collectRadius", 40]' in baked_settings
    assert '["ivn_dumper_capacityMultiplier", 4.5]' in baked_settings
    assert '["ivn_dumper_enableAmmoSound", false]' in baked_settings

    remote_txt = arch1.read_entry_bytes(arch1.get_entry("cfg\\remote.hpp")).decode("utf-8")
    assert "class ivn_mis_fnc_stripUnit { allowedTargets = 0; };" in remote_txt

    # --- Pass 2: Re-Patch Idempotency on the already-patched PBO ---
    repatch_dir = tmp_path / "out_repatch"
    res2 = run_patch(
        PatchOptions(
            source_path=res1.output_pbo,
            output_dir=repatch_dir,
            output_filename=out_name,
            payload_dir=payload,
        )
    )
    assert res2.success is True, [f"{d.code}: {d.technical_details}" for d in res2.diagnostics]
    assert any(d.code == "INVD-DIAG-109" for d in res2.diagnostics)

    arch2 = open_pbo(res2.output_pbo, verify_sha1=True)
    funcs_txt = arch2.read_entry_bytes(arch2.get_entry("cfg\\funcs.hpp")).decode("utf-8")
    assert funcs_txt.count("INVD_PATCHER_START: CfgFunctions") == 1
    st_txt = arch2.read_entry_bytes(arch2.get_entry("Stringtable.xml")).decode("utf-8")
    assert st_txt.count('<Package name="InventoryDumper">') == 1

    # --- Pass 3: Clean Unpatch ---
    unpatch_dir = tmp_path / "out_unpatch"
    res_unpatch = run_unpatch(res2.output_pbo, unpatch_dir)
    assert res_unpatch.success is True, [f"{d.code}: {d.technical_details}" for d in res_unpatch.diagnostics]
    assert res_unpatch.output_pbo is not None
    assert res_unpatch.output_pbo.name == "A3Wasteland_v1_4.Stratis.pbo"

    arch_clean = open_pbo(res_unpatch.output_pbo, verify_sha1=True)
    assert hashlib.sha256(arch_clean.read_entry_bytes(arch_clean.get_entry("mission.sqm"))).hexdigest() == expected_sqm_sha
    assert arch_clean.get_entry("invd\\cfgFunctions.hpp") is None
    assert arch_clean.get_entry(".invd_patch_manifest.json") is None
    clean_funcs = arch_clean.read_entry_bytes(arch_clean.get_entry("cfg\\funcs.hpp")).decode("utf-8")
    assert "INVD_PATCHER_START" not in clean_funcs
    clean_st = arch_clean.read_entry_bytes(arch_clean.get_entry("Stringtable.xml")).decode("utf-8")
    assert '<Package name="InventoryDumper">' not in clean_st
    assert "STR_W_TITLE" in clean_st


def test_forbidden_workshop_and_mod_output_zones_blocked(tmp_path: Path) -> None:
    """Pre-flight hard-blocks writing into Workshop, !Workshop, @Mod\\addons, or source path."""
    payload = _make_payload_fixture(tmp_path)
    src_pbo = pack_pbo_from_memory(
        [("mission.sqm", b"class Mission {};\n")],
        tmp_path / "src" / "MyMission.Altis.pbo",
    )

    forbidden_dirs = [
        tmp_path / "steamapps" / "workshop" / "content" / "107410" / "3020755032",
        tmp_path / "Arma 3" / "!Workshop" / "@Antistasi",
        tmp_path / "Arma 3" / "@MyMod" / "addons",
    ]
    for fdir in forbidden_dirs:
        pf = run_preflight(
            PatchOptions(
                source_path=src_pbo,
                output_dir=fdir,
                output_filename="MyMission_ID.Altis.pbo",
                payload_dir=payload,
            )
        )
        assert pf.can_proceed is False
        assert any(d.code == "INVD-DIAG-003" for d in pf.checks)

    # Same file overwrite blocked too
    pf_same = run_preflight(
        PatchOptions(
            source_path=src_pbo,
            output_dir=src_pbo.parent,
            output_filename=src_pbo.name,
            payload_dir=payload,
            overwrite_existing=True,
        )
    )
    assert pf_same.can_proceed is False
    assert any(d.code == "INVD-DIAG-003" for d in pf_same.checks)


def test_multi_mission_non_antistasi_pack_emits_warning_112_and_patches(tmp_path: Path) -> None:
    """Generic multi-mission addon pack classifies as MULTI_MISSION_ADDON (112) and patches."""
    payload = _make_payload_fixture(tmp_path)
    pack_pbo_path = pack_pbo_from_memory(
        [
            ("CustomOp_Malden.Malden\\mission.sqm", b"version=54;\nclass Mission {};\n"),
            (
                "CustomOp_Malden.Malden\\description.ext",
                b'#include "..\\shared\\common.hpp"\n',
            ),
            ("shared\\common.hpp", b'author = "Community";\n'),
        ],
        tmp_path / "community_ops.pbo",
        properties={"prefix": "x\\comm\\addons\\ops"},
    )

    det = inspect_source(pack_pbo_path)
    assert det.kind == TargetKind.MULTI_MISSION_ADDON
    assert any(d.code == "INVD-DIAG-112" for d in det.diagnostics)

    res = run_patch(
        PatchOptions(
            source_path=pack_pbo_path,
            output_dir=tmp_path / "out_comm",
            output_filename="CustomOp_Malden_ID.Malden.pbo",
            selected_map="CustomOp_Malden.Malden",
            include_mode=IncludeMode.BUNDLE_OPTION_B,
            payload_dir=payload,
        )
    )
    assert res.success is True
    assert res.has_warnings is True
    assert any(d.code == "INVD-DIAG-112" for d in res.diagnostics)


def test_payload_updater_offline_fallback_and_sha256_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verifies Tier 1 SHA-256 download, tampered SHA-256 rejection, and Tier 3 offline fallback."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))
    bundled = _make_payload_fixture(tmp_path / "bundled_root").parent
    cfg = tmp_path / "config.json"
    cfg.write_text(
        json.dumps(
            {
                "payload_source": {
                    "releases_api_url": "https://example.invalid/releases/latest",
                    "manifest_asset_name": "payload_manifest.json",
                    "request_timeout_seconds": 1,
                    "verify_sha256": True,
                }
            }
        ),
        encoding="utf-8",
    )

    # 1. Offline / network error -> emits INVD-DIAG-008 and falls back cleanly to bundled snapshot
    def _raise_offline(url: str, timeout: float) -> bytes:
        raise urllib.error.URLError("offline simulated")

    monkeypatch.setattr(payload_updater, "_http_get_bytes", _raise_offline)
    st_offline = payload_updater.resolve_payload(cfg, bundled_root=bundled, allow_network=True)
    assert st_offline.ready is True
    assert st_offline.source == "bundled"
    assert any(d.code == "INVD-DIAG-008" for d in st_offline.diagnostics)

    # 2. Build a real in-memory ZIP payload for mocked GitHub Releases
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("invd/cfgFunctions.hpp", 'class ivn_mis { tag = "ivn_mis"; };\n')
        zf.writestr("invd/ui/hud.hpp", "class RscTitleIvnMisProgressBar { idd = 78600; };\n")
        zf.writestr("invd/ui/dialogs.hpp", "class RscDisplayIvnMisAmmoRepack { idd = 78500; };\n")
    zip_bytes = zip_buf.getvalue()
    good_sha = hashlib.sha256(zip_bytes).hexdigest()

    # 2a. Tampered SHA-256 -> rejected with INVD-DIAG-008 and falls back safely
    bad_manifest = json.dumps(
        {"version": "2.2.0", "build": 10, "archive_name": "MissionTemplate.zip", "sha256": "0" * 64}
    ).encode("utf-8")
    release_json = json.dumps(
        {
            "tag_name": "v2.2.0",
            "assets": [
                {"name": "payload_manifest.json", "browser_download_url": "https://mock/manifest"},
                {"name": "MissionTemplate.zip", "browser_download_url": "https://mock/zip"},
            ],
        }
    ).encode("utf-8")

    def _mock_tampered(url: str, timeout: float) -> bytes:
        if url.endswith("/latest"):
            return release_json
        if url.endswith("/manifest"):
            return bad_manifest
        return zip_bytes

    monkeypatch.setattr(payload_updater, "_http_get_bytes", _mock_tampered)
    st_tampered = payload_updater.resolve_payload(cfg, bundled_root=bundled, allow_network=True)
    assert st_tampered.ready is True
    assert st_tampered.source == "bundled"
    assert any(d.code == "INVD-DIAG-008" for d in st_tampered.diagnostics)

    # 2b. Valid SHA-256 -> downloads, caches, and returns github_latest
    good_manifest = json.dumps(
        {"version": "2.2.0", "build": 10, "archive_name": "MissionTemplate.zip", "sha256": good_sha}
    ).encode("utf-8")

    def _mock_valid(url: str, timeout: float) -> bytes:
        if url.endswith("/latest"):
            return release_json
        if url.endswith("/manifest"):
            return good_manifest
        return zip_bytes

    monkeypatch.setattr(payload_updater, "_http_get_bytes", _mock_valid)
    st_ok = payload_updater.resolve_payload(cfg, bundled_root=bundled, allow_network=True)
    assert st_ok.ready is True
    assert st_ok.source == "github_latest"
    assert st_ok.version == "2.2.0"
    assert st_ok.build == 10
    assert "2.2.0" in st_ok.available_cached_versions


def test_scan_steam_and_local_sources_resilient_without_steam(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Steam scanner never crashes even when Steam registry key is absent."""
    monkeypatch.setattr(detector, "_get_steam_root_from_registry", lambda: None)
    found = scan_steam_and_local_sources()
    assert isinstance(found, list)
