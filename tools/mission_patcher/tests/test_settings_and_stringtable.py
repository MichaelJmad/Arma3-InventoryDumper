"""Unit tests for settings validation, fault-tolerant stringtable merging, and diagnostics.

Validates:
  - Zero-trust 27-setting allowlist parser (`INVD_SETTINGS_EXPORT_V1` 2-tuple &
    3-tuple arrays + legacy CBA lines + partial export default filling `321` +
    SQF code injection rejection `320`).
  - Fault-tolerant `stringtable.xml` merger surviving malformed comments
    (`<!--> ... </-->`), preserving BOM & filename casing, auto-populating
    `<Original>` alongside `<English>`, idempotent replacement, and `315` fallback.
  - Full 51-code `INVD-DIAG-*` catalog integrity and privacy redaction.

Author:
    MichaelJMAD
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core.diagnostics import (
    DIAGNOSTIC_CATALOG,
    export_diagnostics_report,
    make_diag,
    redact_sensitive_text,
)
from core.settings_validator import SETTINGS_SPECS, validate_settings_text
from core.stringtable_merger import (
    merge_stringtable,
    remove_invd_stringtable_package,
)


def test_settings_validator_accepts_v1_array_and_legacy_cba() -> None:
    """Parses both INVD_SETTINGS_EXPORT_V1 arrays and legacy `force ivn_dumper_*` lines."""
    # Full 27-setting V1 2-tuple (matching mission_template\invd\invd_settings.sqf)
    global_pairs = ",\n".join(
        f'["{s.key}", {"true" if s.default is True else "false" if s.default is False else s.default}]'
        for s in SETTINGS_SPECS
        if s.scope == "global"
    )
    client_pairs = ",\n".join(
        f'["{s.key}", {"true" if s.default is True else "false" if s.default is False else s.default}]'
        for s in SETTINGS_SPECS
        if s.scope == "client"
    )
    v1_text = f"// INVD_SETTINGS_EXPORT_V1\n[[\n{global_pairs}\n],[\n{client_pairs}\n]]\n"
    ok, data, diags = validate_settings_text(v1_text)
    assert ok is True
    assert data is not None
    assert len(data["globals"]) == 24
    assert len(data["clients"]) == 3
    assert data["override_count"] == 0
    assert diags == []

    # Round-trip canonical SQF back through validator cleanly
    ok2, data2, diags2 = validate_settings_text(data["canonical_sqf"])
    assert ok2 is True
    assert data2 is not None
    assert diags2 == []

    # Legacy CBA partial paste -> succeeds with INVD-DIAG-321 warning & defaults filled
    cba_paste = (
        "// Copied from CBA Addon Options\n"
        "force ivn_dumper_collectRadius = 35;\n"
        "force force ivn_dumper_collectVehicles = true;\n"
        "ivn_dumper_enableAmmoSound = false;\n"
    )
    ok_cba, data_cba, diags_cba = validate_settings_text(cba_paste)
    assert ok_cba is True
    assert data_cba is not None
    assert data_cba["globals"]["ivn_dumper_collectRadius"] == 35
    assert data_cba["globals"]["ivn_dumper_collectVehicles"] is True
    assert data_cba["clients"]["ivn_dumper_enableAmmoSound"] is False
    assert data_cba["override_count"] == 3
    assert any(d.code == "INVD-DIAG-321" for d in diags_cba)


@pytest.mark.parametrize(
    "malicious_or_bad",
    [
        # Arbitrary SQF code execution attempts
        '[] call compile "player setDamage 1";',
        '[["ivn_dumper_enableDump", {player setDamage 1}], []]',
        'force ivn_dumper_enableDump = true; ["end1"] remoteExec ["BIS_fnc_endMission", 0];',
        # Unknown / non-allowlisted key
        "force ace_medical_level = 2;",
        '[["ivn_dumper_unknownSetting", true], []]',
        # Type mismatch (bool for int slider)
        "force ivn_dumper_collectRadius = true;",
        # Out-of-bounds value
        "force ivn_dumper_collectRadius = 999;",
        "force ivn_dumper_interactionType = 42;",
        # Empty / blank
        "   // just a comment\n",
    ],
)
def test_settings_validator_rejects_injection_and_invalid_values(
    malicious_or_bad: str,
) -> None:
    """Zero-trust allowlist rejects code injection, unknown keys, and range violations (320)."""
    ok, data, diags = validate_settings_text(malicious_or_bad)
    assert ok is False
    assert data is None
    assert any(d.code == "INVD-DIAG-320" for d in diags)


def test_stringtable_merger_survives_malformed_xml_and_normalizes_original(
    tmp_path: Path,
) -> None:
    """Merges cleanly before </Project> despite `<!--> ... </-->`, preserving BOM and casing."""
    malformed_existing = (
        '<?xml version="1.0" encoding="utf-8"?>\r\n'
        '<Project name="A3-Antistasi">\r\n'
        '    <Package name="Mission">\r\n'
        '        <!--> Real-world malformed comment like maps.pbo\r\n'
        '        </-->\r\n'
        '        <Key ID="STR_mission_title">\r\n'
        '            <Original>Existing Title</Original>\r\n'
        '        </Key>\r\n'
        '    </Package>\r\n'
        '</Project>\r\n'
    )
    # Preserve mixed-case filename `Stringtable.xml` + UTF-8 BOM
    st_file = tmp_path / "Stringtable.xml"
    st_file.write_bytes(b"\xef\xbb\xbf" + malformed_existing.encode("utf-8"))

    # Payload XML missing <Original> tag (like flagship addons/main/stringtable.xml)
    payload_xml = (
        '<Project name="InventoryDumper">\n'
        '    <Package name="InventoryDumper_Main">\n'
        '        <Key ID="STR_ivn_dumper_Category">\n'
        '            <English>Inventory Dumper: Logistics Edition</English>\n'
        '        </Key>\n'
        '    </Package>\n'
        '</Project>\n'
    )

    res = merge_stringtable(tmp_path, payload_stringtable_xml=payload_xml)
    assert res.merged is True
    assert res.created_new is False
    assert res.target_filename == "Stringtable.xml"
    assert res.diagnostics == []

    raw_after = st_file.read_bytes()
    assert raw_after.startswith(b"\xef\xbb\xbf")
    text_after = raw_after.decode("utf-8-sig")
    assert "<!--> Real-world malformed comment" in text_after
    assert "<Original>Inventory Dumper: Logistics Edition</Original>" in text_after
    assert "<English>Inventory Dumper: Logistics Edition</English>" in text_after
    assert text_after.count('<Package name="InventoryDumper">') == 1

    # Idempotent second merge produces zero duplicate packages
    res2 = merge_stringtable(tmp_path, payload_stringtable_xml=payload_xml)
    assert res2.merged is True
    assert st_file.read_text(encoding="utf-8-sig").count('<Package name="InventoryDumper">') == 1

    # Unpatch removes only InventoryDumper package and preserves original mission keys
    assert remove_invd_stringtable_package(tmp_path, created_by_patcher=False) is True
    after_unpatch = st_file.read_text(encoding="utf-8-sig")
    assert '<Package name="InventoryDumper">' not in after_unpatch
    assert "STR_mission_title" in after_unpatch


def test_stringtable_merger_missing_project_tag_emits_315_untouched(tmp_path: Path) -> None:
    """Truncated/broken stringtable.xml without </Project> is left untouched with INVD-DIAG-315."""
    broken = b"<Project name='Broken'><Key ID='X'><Original>Hi</Original>"
    st = tmp_path / "stringtable.xml"
    st.write_bytes(broken)

    res = merge_stringtable(
        tmp_path,
        payload_stringtable_xml='<Package name="InventoryDumper"><Key ID="STR_a"><English>A</English></Key></Package>',
    )
    assert res.merged is False
    assert any(d.code == "INVD-DIAG-315" for d in res.diagnostics)
    assert st.read_bytes() == broken


def test_diagnostics_catalog_and_privacy_redaction(tmp_path: Path) -> None:
    """All catalog codes instantiate cleanly and sensitive report data is scrubbed."""
    expected_codes = (
        [f"INVD-DIAG-{n:03d}" for n in range(1, 9)]
        + [f"INVD-DIAG-{n:03d}" for n in range(101, 113)]
        + [f"INVD-DIAG-{n:03d}" for n in range(201, 206)]
        + [f"INVD-DIAG-{n:03d}" for n in range(301, 316)]
        + ["INVD-DIAG-320", "INVD-DIAG-321"]
        + ["INVD-DIAG-401", "INVD-DIAG-402"]
        + [f"INVD-DIAG-{n:03d}" for n in range(501, 508)]
    )
    for code in expected_codes:
        assert code in DIAGNOSTIC_CATALOG
        item = make_diag(code, technical_details="ok")
        assert item.code == code
        assert item.title and item.what_happened and item.why_it_matters and item.how_to_fix

    sensitive = (
        r'Path: C:\Users\SecretAdmin\Desktop\mission.pbo '
        r'SteamID: 76561198012345678 '
        r'passwordAdmin = "SuperSecretPass!" '
        r'Token: ghp_1234567890abcdefghijklmnop'
    )
    scrubbed = redact_sensitive_text(sensitive)
    assert "SecretAdmin" not in scrubbed
    assert "%USERPROFILE%" in scrubbed
    assert "76561198012345678" not in scrubbed
    assert "[REDACTED_STEAMID64]" in scrubbed
    assert "SuperSecretPass" not in scrubbed
    assert "ghp_1234567890" not in scrubbed

    report_path = tmp_path / "debug_report.txt"
    report = export_diagnostics_report(
        [make_diag("INVD-DIAG-506", technical_details=sensitive)],
        {"source_path": r"C:\Users\SecretAdmin\maps.pbo"},
        output_path=report_path,
    )
    assert "SecretAdmin" not in report
    assert report_path.is_file()
    assert "SecretAdmin" not in report_path.read_text(encoding="utf-8")
