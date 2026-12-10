"""Unit tests for the zero-regex Arma 3 config lexer, splicer, and 7 refusal gates.

Covers Arma doubled-quote (`""`) string lexing, deep `#include` chains
(A3Wasteland / KP Liberation patterns), `CfgRemoteExec` mode 0 / 1 / 2 policies,
all 7 mandatory refusal gates (`INVD-DIAG-301`, `302`, `303`, `304`, `307`,
`308`, `309`), circular includes (`310`), IDD collisions (`314`), and clean
sentinel stripping.

Safety Guarantee:
    Tests execute strictly inside temporary pytest directories.

Author:
    MichaelJMAD
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core.ext_merger import (
    merge_mission_configs,
    strip_patcher_sentinels,
    tokenize_arma_config,
)
from core.pbo_codec import RAP_BINARY_MAGIC


def test_lexer_handles_arma_doubled_quotes_and_comments() -> None:
    """Lexer honors Arma `""` quote escaping (NOT `\\\"`) and ignores commented braces."""
    cfg = (
        '// Commented out unbalanced brace: { { {\n'
        '/* Block comment with } and class CfgFunctions { */\n'
        'author = "Name with ""{braces}"" inside";\n'
        'path = "trailing_backslash\\";\n'
        'class CfgFunctions {\n'
        '    class MyTag {};\n'
        '};\n'
    )
    tokens = tokenize_arma_config(cfg)
    strings = [t.value for t in tokens if t.kind == "STRING"]
    assert '"Name with ""{braces}"" inside"' in strings
    # Arma does NOT treat `\"` as an escape: string closes cleanly after backslash!
    assert '"trailing_backslash\\"' in strings


def test_deep_include_splice_and_remote_exec_mode_1(tmp_path: Path) -> None:
    """Splices into nested #include files with exact `..\\` prefixes and whitelists mode = 1."""
    (tmp_path / "functions").mkdir()
    (tmp_path / "ui" / "hud").mkdir(parents=True)
    (tmp_path / "cfg").mkdir()

    (tmp_path / "description.ext").write_text(
        'briefingName = "KP Liberation Altis";\n'
        '#include "functions\\cfgFunctions.hpp"\n'
        '#include "ui\\hud\\rscTitles.hpp"\n'
        '#include "cfg\\remoteExec.hpp"\n',
        encoding="utf-8",
    )
    (tmp_path / "functions" / "cfgFunctions.hpp").write_text(
        "class CfgFunctions {\n    class KPLIB { class init {}; };\n};\n",
        encoding="utf-8",
    )
    (tmp_path / "ui" / "hud" / "rscTitles.hpp").write_text(
        "class RscTitles {\n    class KPLIB_HUD { idd = -1; };\n};\n",
        encoding="utf-8",
    )
    (tmp_path / "cfg" / "remoteExec.hpp").write_text(
        "class CfgRemoteExec {\n"
        "    class Functions {\n"
        "        mode = 1;\n"
        "        jip = 1;\n"
        "        class KPLIB_fnc_someFunc { allowedTargets = 2; };\n"
        "    };\n"
        "};\n",
        encoding="utf-8",
    )

    res = merge_mission_configs(tmp_path, payload_version="2.2.0", append_briefing_tag=True)
    assert res.success is True
    assert res.remote_exec_mode == 1
    assert any(d.code == "INVD-DIAG-306" for d in res.diagnostics)

    # Check depth-relative include paths computed accurately
    fn_txt = (tmp_path / "functions" / "cfgFunctions.hpp").read_text(encoding="utf-8")
    assert '#include "..\\invd\\cfgFunctions.hpp"' in fn_txt
    assert "INVD_PATCHER_START: CfgFunctions" in fn_txt

    hud_txt = (tmp_path / "ui" / "hud" / "rscTitles.hpp").read_text(encoding="utf-8")
    assert '#include "..\\..\\invd\\ui\\hud.hpp"' in hud_txt

    re_txt = (tmp_path / "cfg" / "remoteExec.hpp").read_text(encoding="utf-8")
    assert "class ivn_mis_fnc_stripUnit { allowedTargets = 0; };" in re_txt

    desc_txt = (tmp_path / "description.ext").read_text(encoding="utf-8")
    assert '#include "invd\\ui\\dialogs.hpp"' in desc_txt
    assert 'briefingName = "KP Liberation Altis [InvD]";' in desc_txt
    # Zero CfgSounds injection!
    assert "CfgSounds" not in desc_txt


def test_remote_exec_mode_0_preserved_untouched_with_warning(tmp_path: Path) -> None:
    """Strict CfgRemoteExec mode = 0 is never weakened and emits WARNING INVD-DIAG-305."""
    orig_desc = (
        "class CfgRemoteExec {\n"
        "    class Functions {\n"
        "        mode = 0;\n"
        "        jip = 0;\n"
        "    };\n"
        "};\n"
    )
    (tmp_path / "description.ext").write_text(orig_desc, encoding="utf-8")

    res = merge_mission_configs(tmp_path, payload_version="2.2.0")
    assert res.success is True
    assert res.remote_exec_mode == 0
    assert any(d.code == "INVD-DIAG-305" for d in res.diagnostics)

    patched = (tmp_path / "description.ext").read_text(encoding="utf-8")
    assert "mode = 0;" in patched
    assert "ivn_mis_fnc_stripUnit" not in patched


@pytest.mark.parametrize(
    "gate_code,desc_content,extra_files,external_files",
    [
        # Gate 1: INVD-DIAG-301 Unbalanced braces
        (
            "INVD-DIAG-301",
            "class CfgFunctions {\n    class Broken {\n};\n",
            {},
            None,
        ),
        # Gate 2: INVD-DIAG-302 Target class inside #ifdef
        (
            "INVD-DIAG-302",
            "#ifdef USE_CUSTOM_FUNCS\nclass CfgFunctions {\n    class A {};\n};\n#endif\n",
            {},
            None,
        ),
        # Gate 3a: INVD-DIAG-303 Dynamic #include MACRO
        (
            "INVD-DIAG-303",
            "#define MY_HDR \"funcs.hpp\"\n#include MY_HDR\n",
            {},
            None,
        ),
        # Gate 3b: INVD-DIAG-303 Macro-synthesized target class
        (
            "INVD-DIAG-303",
            "#define BUILD_FUNCS class CfgFunctions { class X {}; };\nBUILD_FUNCS\n",
            {},
            None,
        ),
        # Gate 4: INVD-DIAG-304 External addon-owned target class
        (
            "INVD-DIAG-304",
            '#include "\\x\\extmod\\addons\\core\\funcs.hpp"\n',
            {},
            {"\\x\\extmod\\addons\\core\\funcs.hpp": "class CfgFunctions { class Ext {}; };\n"},
        ),
        # Gate 5: INVD-DIAG-307 Pre-existing duplicate root class
        (
            "INVD-DIAG-307",
            "class RscTitles { class A {}; };\nclass RscTitles { class B {}; };\n",
            {},
            None,
        ),
        # Gate 6: INVD-DIAG-308 Inherited empty class syntax
        (
            "INVD-DIAG-308",
            "class CfgFunctions : BaseFunctions {};\n",
            {},
            None,
        ),
    ],
)
def test_all_plaintext_refusal_gates_abort_and_generate_manual_guide(
    tmp_path: Path,
    gate_code: str,
    desc_content: str,
    extra_files: dict[str, str],
    external_files: dict[str, str] | None,
) -> None:
    """Each refusal gate halts cleanly, leaves description.ext untouched, and emits Manual Guide."""
    desc_path = tmp_path / "description.ext"
    desc_path.write_text(desc_content, encoding="utf-8")
    for rel, content in extra_files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    res = merge_mission_configs(tmp_path, external_files=external_files)
    assert res.success is False
    assert any(d.code == gate_code for d in res.diagnostics), [d.code for d in res.diagnostics]
    assert res.manual_guide_text is not None
    assert gate_code in res.manual_guide_text
    assert '#include "invd\\cfgFunctions.hpp"' in res.manual_guide_text
    # Ensure original description.ext was NOT mutated on refusal!
    assert desc_path.read_text(encoding="utf-8") == desc_content


def test_refusal_gate_309_binarized_description_ext(tmp_path: Path) -> None:
    """Gate 7 (INVD-DIAG-309): Binarized \\x00raP description.ext refuses cleanly with guide."""
    desc = tmp_path / "description.ext"
    raw_bin = RAP_BINARY_MAGIC + b"\x00\x00\x00\x00binary_payload"
    desc.write_bytes(raw_bin)

    res = merge_mission_configs(tmp_path)
    assert res.success is False
    assert any(d.code == "INVD-DIAG-309" for d in res.diagnostics)
    assert res.manual_guide_text is not None
    assert desc.read_bytes() == raw_bin


def test_circular_include_and_idd_collision_rejected(tmp_path: Path) -> None:
    """Detects circular #include cycles (INVD-DIAG-310) and reserved IDD 78500 collision (314)."""
    # Circular include
    cyc_dir = tmp_path / "cycle"
    cyc_dir.mkdir()
    (cyc_dir / "description.ext").write_text('#include "a.hpp"\n', encoding="utf-8")
    (cyc_dir / "a.hpp").write_text('#include "b.hpp"\n', encoding="utf-8")
    (cyc_dir / "b.hpp").write_text('#include "a.hpp"\n', encoding="utf-8")

    res_cyc = merge_mission_configs(cyc_dir)
    assert res_cyc.success is False
    assert any(d.code == "INVD-DIAG-310" for d in res_cyc.diagnostics)

    # IDD 78500 collision
    idd_dir = tmp_path / "idd"
    idd_dir.mkdir()
    (idd_dir / "description.ext").write_text(
        "class MyCustomDialog { idd = 78500; };\n", encoding="utf-8"
    )
    res_idd = merge_mission_configs(idd_dir)
    assert res_idd.success is False
    assert any(d.code == "INVD-DIAG-314" for d in res_idd.diagnostics)


def test_missing_description_ext_created_and_sentinel_strip_round_trip(tmp_path: Path) -> None:
    """Creates minimal description.ext (INVD-DIAG-311) and strips sentinels cleanly."""
    res = merge_mission_configs(tmp_path, payload_version="2.2.0")
    assert res.success is True
    assert any(d.code == "INVD-DIAG-311" for d in res.diagnostics)

    patched = (tmp_path / "description.ext").read_text(encoding="utf-8")
    cleaned, removed = strip_patcher_sentinels(patched)
    assert set(removed) == {"CfgFunctions", "RscTitles", "Dialogs"}
    assert "INVD_PATCHER_START" not in cleaned
    assert "invd\\cfgFunctions.hpp" not in cleaned
