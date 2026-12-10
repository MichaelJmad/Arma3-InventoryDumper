# Architecture Overview — Inventory Dumper Mission Patcher

This sub-project (`tools/mission_patcher/`) lives inside [MichaelJmad/Arma3-InventoryDumper](https://github.com/MichaelJmad/Arma3-InventoryDumper) and ships as its own standalone release ZIP (`InventoryDumper_MissionPatcher_vX.Y.Z_win64.zip`) alongside the Flagship Mod ZIP and Mission Template Payload ZIP.

## Core Design Principles

1. **Decoupled Live Payload Updates (`core/payload_updater.py`):**
   - Queries `https://api.github.com/repos/MichaelJmad/Arma3-InventoryDumper/releases/latest` on startup for `payload_manifest.json` and `InventoryDumper_MissionTemplate_vX.Y.Z.zip`.
   - Verifies SHA-256 checksums before accepting any payload into `%LOCALAPPDATA%\InventoryDumper_MissionPatcher\cache\`, with automatic offline fallback to the latest cached or bundled baseline snapshot.
2. **Multi-Target Non-Destructive Patching:**
   - **Antistasi Variants (`ANTISTASI_MAPPACK_PBO`):** Extracts selected map from `maps.pbo` / `a3a_maps.pbo`, bundles `MissionDescription\` + `script_component.hpp` locally with Linux-safe exact casing (**Option B**, default; **Option A** VFS prefix rewrite available as an experimental flag), preserves `Pictures\Mission\*` and `missionGroup` (guaranteeing persistent campaign save compatibility).
   - **Standard Missions (`STANDALONE_MISSION_PBO` / `UNPACKED_MISSION_DIR`):** Full support for *A3Wasteland*, *KP Liberation*, *Invade & Annex*, and custom Eden missions including Bohemia LZSS (`0x43707273`) PBO decompression and brace-aware `description.ext` splicing with 7 refusal gates.
   - **Generic Multi-Mission Packs (`MULTI_MISSION_ADDON_PBO`):** Supported with an explicit Amber untested-pack advisory banner (`INVD-DIAG-112`).
3. **Zero-Jargon UX & Exhaustive Diagnostics:**
   - 4-Step CustomTkinter Guided Wizard packaged via PyInstaller (`--onefile --windowed`) with zero native blocking popups, 42 structured `INVD-DIAG-*` diagnostic codes, inline recovery buttons, redacted `patch_diagnostics_report.txt` exports, and 1-click `server.cfg` snippet copy.
   - Strict Arma 3 single-dot output naming enforcement (`<Stem>_ID.<World>.pbo`, e.g., `Antistasi_ID_Altis.Altis.pbo`) and separate `invd\invd_settings.sqf` custom settings injection (leaving mission-root `cba_settings.sqf` untouched).

Full specification: [../../docs/concepts/ARCH-PLAN-002_MISSION_PATCHER_BLUEPRINT.md](../../docs/concepts/ARCH-PLAN-002_MISSION_PATCHER_BLUEPRINT.md).
