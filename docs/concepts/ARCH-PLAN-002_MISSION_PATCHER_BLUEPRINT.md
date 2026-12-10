# ARCHITECTURAL PLANNING BLUEPRINT: Inventory Dumper Mission Patcher

> **Document Code:** ARCH-PLAN-002  
> **Companion Documents:** [ARCH-RND-001_SERVER_SIDE_ONLY_FEASIBILITY.md](file:///K:/Projects/Arma/projects/InventoryDumper/docs/concepts/ARCH-RND-001_SERVER_SIDE_ONLY_FEASIBILITY.md) • [RELEASE_PACKAGING_GUIDE.md](file:///K:/Projects/Arma/projects/InventoryDumper/docs/RELEASE_PACKAGING_GUIDE.md)  
> **Target Repositories:** `MichaelJmad/Arma3-InventoryDumper` (`projects/InventoryDumper/`) & `MichaelJmad/Arma3-InventoryDumper-MissionPatcher` (`projects/InventoryDumper-MissionPatcher/`)  
> **Target Milestone:** `v2.2.0`  
> **Squad Contributors:** Commander April (Lead Architecture), Mika (Red-Team & Edge-Case Audit), Brea (PBO Binary, Config Parser & Integrity), Faye (UI/UX Wizard Architecture), Echo ("Little Timmy" Plain-English Translation & Docs), Vee (Archivist)  
> **Empirical Verification Baselines:** All 5 INVD addons (`v2.1.0` Build 9) + real Antistasi Ultimate [maps.pbo](file:///K:/Projects/Arma/projects/InventoryDumper/docs/maps/maps.pbo) (147.9 MB, 809 entries, 71 maps, prefix `x\A3A\addons\maps`) + [core.pbo](file:///K:/Projects/Arma/projects/InventoryDumper/docs/maps/core.pbo) (1,580 entries, prefix `x\A3A\addons\core`, `VERSION 12.4.2`)  
> **Status:** REV 3 — ALL ARCHITECTURE DECISIONS SIGNED OFF (READY FOR PHASE 1 IMPLEMENTATION)  
> **Date:** 2026-12-10

---

## 1. Executive Vision & Problem Statement

Many Arma 3 server hosts want to run **Inventory Dumper: Logistics Edition** without forcing every connecting player to subscribe to an extra Steam Workshop mod—whether they are running:
1. **Mod-packaged Antistasi variants** (*Antistasi Ultimate*, *Antistasi - The Mod / Community*, *Antistasi Plus*, and derivative `A3A` map packs), where clients already load Antistasi and admins want **zero extra mods** on top; OR
2. **Standard standalone `.pbo` / unpacked missions** (*A3Wasteland*, *KP Liberation / Liberation RX*, *Invade & Annex*, *Hearts & Minds*, *Direct Action*, *Legacy Antistasi 2.x*, and custom Eden scenarios) on pure-vanilla or lightweight servers.

The **Inventory Dumper Mission Patcher** is a standalone, double-click desktop utility (Python + CustomTkinter, packaged via PyInstaller as a zero-Python Windows `.exe`, plus scriptable CLI) designed for **"Little Timmy"** — a server admin with **zero coding background**. It safely extracts or copies a target mission, embeds the full Inventory Dumper mission payload (all 5 subsystems, 21 custom `.paa` icons/animations, 3 custom `.ogg` audio clips, glassmorphic HUD & MagRepack dialog, and optional admin-exported settings), validates every Arma 3 config/binary invariant, seals a **brand-new non-destructive `.pbo`**, and hands the admin the exact `server.cfg` `template` line to paste.

> **Community Inspiration (from `INVD-DUMP.md`):** Inspired by Steam Workshop user **NutzMcKracken** (Nov 30), who asked whether Inventory Dumper could run without requiring client downloads and highlighted optional client sideloading via server `.bikey` whitelisting. Both workflows are documented cleanly for server administrators.

> **Strict Version Isolation Invariant:** All end-user artifacts generated from this plan (`.py`/`.exe` source code, inline comments, GUI labels, `.invd_patch_manifest.json`, and `README_MISSION_PATCHER.md`) MUST contain **zero** internal framework tags or squad names. Application version is driven exclusively by [INVD-VERSION.json](file:///K:/Projects/Arma/projects/InventoryDumper/docs/INVD-VERSION.json).

---

## 2. "No Yes-Man" Architectural Trade-Offs (Option B vs. Option A & Strategy)

Before inspecting real Antistasi Ultimate binaries, extracting maps from signed mod PBOs carried major `#include` and compression unknowns. Direct inspection of [maps.pbo](file:///K:/Projects/Arma/projects/InventoryDumper/docs/maps/maps.pbo) resolved those empirically:
* `maps.pbo` is **100% uncompressed (`0x0`)**, uniform across all **71 maps**, defines **zero** `CfgFunctions` / `CfgSounds` / `RscTitles` / custom dialogs, has **zero** `init.sqf` or per-map `stringtable.xml`, and sets `CfgRemoteExec >> mode = 2` (Allow All).
* **Confirmed Trap:** Every single map's `description.ext` uses parent-escaping relative includes (`#include "..\missionDescription\master.hpp"`, `..\missionDescription\CfgNotificationsContents.hpp`, `..\missionDescription\CfgDebriefingContents.hpp`), AND `MissionDescription\master.hpp` itself traverses up (`#include "..\script_component.hpp"` -> `#include "\x\A3A\addons\core\Includes\script_mod.hpp"`), WITH a real casing mismatch (`missionDescription` vs `MissionDescription` on disk — a Linux server killer).

### Approved Include-Resolution Strategy for Antistasi Map Packs

| Dimension | **Option B: Self-Contained Mission Bundling (APPROVED PRIMARY / DEFAULT)** | **Option A: Addon VFS Prefix Rewrite (DOCUMENTED FALLBACK / EXPERIMENTAL)** |
| :--- | :--- | :--- |
| **Mechanism** | Copies the 8 files in `MissionDescription\` + `script_component.hpp` (~9 KB total) from `maps.pbo` directly into the patched mission root. Rewrites `..\missionDescription\` -> exact-case `MissionDescription\` in `description.ext`. | Does NOT bundle `MissionDescription\`. Reads `Vers` `prefix` (`x\A3A\addons\maps`) and rewrites `..\missionDescription\...` -> `\x\A3A\addons\maps\MissionDescription\...`. |
| **Cross-PBO `..\` Risk** | **ZERO.** `MissionDescription\master.hpp`'s nested `#include "..\script_component.hpp"` resolves strictly *inside* the mission PBO. Even `master.hpp` itself carries the dev comment: `// In map template description.ext use: #include "MissionDescription\master.hpp"`. | **UNVERIFIED CROSS-PLATFORM.** Depends on Arma 3's preprocessor resolving a nested `..\` inside an addon PBO included from `mpmissions\` identically on Windows and Linux dedicated servers. |
| **`CfgRemoteExec` Patchability** | **FULL.** If a future Antistasi fork switches `CfgRemoteExec` to `mode = 1`, `MissionDescription\CfgRemoteExec.hpp` is local and patchable. | **BLOCKED.** Cannot edit external read-only addon `.hpp` and cannot declare a duplicate `class CfgRemoteExec`. |
| **Upstream Update Sync** | Snapshots the ~9 KB header files until admin re-runs the 5-second patcher (already required whenever Antistasi updates `mission.sqm`). | Auto-inherits header updates from `maps.pbo` — *unless* Antistasi renames/moves `MissionDescription\`, in which case existing missions break immediately. |
| **Release Posture** | **Default ON** in GUI & CLI. | **Gated behind Advanced / `--antistasi-include-mode=vfs_prefix`** experimental flag until passing 4-gate live validation (Win Dedicated + `verifySignatures=2`, Linux Dedicated, JIP reconnect, Ultimate + Community). |

---

## 3. Prerequisite Audit: Converting `InventoryDumper` Addon Payload to Mission-Embedded Payload

Mika and Brea's full line-by-line audit across all 5 addons (`addons/{main,dump,collect,transfer,ammo}`) uncovered **7 mandatory runtime adaptations** required when exporting `@InventoryDumper` into the bundled `mission_template\invd\` payload (automated by `Scripts/pack_invd.py --export-mission-template` so the mission payload **never** drifts out of sync with the flagship mod!).

### 3.1 Complete Mission-Conversion Blocker Matrix

| # | Blocker Found in Flagship Addon (`v2.1.0` Build 9) | Exact Codebase Locations | Mission-Template Architectural Fix |
| :--- | :--- | :--- | :--- |
| **1** | **12 Broken Self-Module `CfgPatches` Checks** (`description.ext` cannot register `CfgPatches`; all 4 animated HUD icon arrays & menu icons degrade to broken fallback). | `addons/main/XEH_preInit.sqf:354,365,376,387`; `fn_setupAceActions.sqf:21-24`; `fn_setupPlayerActions.sqf:49-52` *(Keep 3 valid ACE checks: `fn_isScrollVisible:18`, `fn_progressBar:177`, `fn_setupAceActions:16`)* | Replace self-module `CfgPatches` checks with mission-mode flags (`ivn_mis_hasDump = true;`, etc.) and strip all 5 addon-only `class CfgPatches` blocks. |
| **2** | **2 Critical Audio Killers + `CfgSounds` Merge Surface** (`isClass (configFile >> "CfgSounds" >> ...)` always returns `false` for mission sounds, muting reload/walk/bullet-drop audio). | `addons/main/functions/fn_progressBar.sqf:101`; `addons/ammo/functions/fn_repackMagazines.sqf:155`; `addons/ammo/config.cpp:15-26`; `addons/transfer/config.cpp:15-21`; unused `hintCAD_*` in `addons/main/config.cpp:15-26` | **Zero-`CfgSounds` Architecture:** Play all 3 custom `.ogg` clips directly via Arma 3 `playSoundUI [getMissionPath "invd\sounds\...", ...]` (v2.10+). Eliminates `class CfgSounds` injection in `description.ext` completely and avoids every `CfgSounds` collision across Liberation/Wasteland! |
| **3** | **48 Hard `CBA_fnc_*` Calls + CBA-Only XEH** (Vanilla no-CBA servers like Wasteland / I&A get zero actions and a permanently frozen 0% progress bar). | `XEH_preInit.sqf` (27x `addSetting`, 5x `addKeybind`); `XEH_postInit.sqf` (`addPlayerEventHandler`, `addPerFrameHandler`); `fn_progressBar.sqf` (8x PFH); `fn_transferWalk.sqf` (6x PFH); `main/config.cpp:48-58` (`Extended_*`) | Drop `Extended_*` completely. Use native Arma 3 `CfgFunctions` **`preInit = 1`** and **`postInit = 1`** (zero edits to `init.sqf`/`initServer.sqf`/`initPlayerLocal.sqf`!). Ship a tiny ~25-line vanilla `EachFrame` PFH + `Respawn`/`TeamSwitch` shim (`invd_m_fnc_addPFH`) activated automatically when `isNil "CBA_fnc_addPerFrameHandler"`, while still registering full CBA Addon Options & Keybinds whenever `@CBA_A3` *is* loaded. |
| **4** | **67 Leading-Backslash Addon Paths** (`\main\`, `\dump\`, `\collect\`, `\transfer\`, `\ammo\` force VFS addon lookup -> missing-texture popups on zero-mod clients). | 33 lines in `main`, 5 in `dump`, 5 in `collect`, 12 in `transfer`, 12 in `ammo` | Rewrite `description.ext`/UI static paths to mission-relative without leading `\` (`"invd\ui\..."`), and wrap runtime `drawIcon3D` (`fn_transferWalk.sqf:92`), ACE3 icon params, and direct `playSoundUI` calls in **`getMissionPath "invd\..."`** (required for packed MP mission PBOs!). |
| **5** | **`RscText` Base-Class Double-Trap** (`class RscText;` crashes clean missions with `Undefined base class`; `import RscText;` crashes Liberation/Wasteland with `Member already defined`). | `addons/ammo/config.cpp:48-53` + 21 inherited controls (`L61-310`) | Define 6 completely self-contained, uniquely prefixed UI base classes (`Invd_RscText`, `Invd_RscStructuredText`, `Invd_RscListBox`, `Invd_RscButton`, `Invd_RscCheckBox`, `Invd_RscEdit`) inside `invd\ui\dialogs.hpp`. Zero external inheritance, zero collisions! |
| **6** | **Double-Load Conflict (Client Mod + Patched Mission)** (`compileFinal` throws 28 RPT errors, UI shadowing breaks older client mods, hardcoded `'ivn_dumper_fnc_*'` strings bypass `QFUNC`/`QGVAR`). | `fn_setupPlayerActions.sqf:65-226`; `fn_setupAceActions.sqf:35-281`; `fn_progressBar.sqf:58-498`; `main/config.cpp:71-72`; `fn_transferWalk.sqf:68-222` | Namespace mission payload to isolated tag **`ivn_mis`** (`ivn_mis_fnc_*`, `RscTitleIvnMisProgressBar`, `RscDisplayIvnMisAmmoRepack`), rewrite all hardcoded string literals to use macros/tag, and add runtime yield guard in `preInit`/`postInit`: `if (isClass (configFile >> "CfgPatches" >> "ivn_dumper_main")) exitWith {};`. |
| **7** | **Localization Gaps (`<Original>` Missing + Broken Target XML)** (184 `localize` calls over 116 keys; `addons/main/stringtable.xml` has 0 `<Original>` tags -> blank strings on non-English clients; real missions like `maps.pbo` contain malformed XML comments `<!--> ... </-->`). | `addons/main/stringtable.xml` (116 keys); 12 `.sqf` files; `docs/maps/maps.pbo` -> `Stringtable.xml:5` | Auto-populate both `<Original>` and `<English>` in exported `<Package name="InventoryDumper">`. Use fault-tolerant `</Project>` insertion when merging into existing mission `stringtable.xml`, PLUS ship a compact SQF HashMap fallback (`fn_loc.sqf`) so malformed mission XML never yields blank menus. |

---

## 4. Unified Multi-Target Patching Engine Architecture (Brea)

### 4.1 Input Classification Waterfall (Strictly Read-Only)

| Target Class | Detection Criteria | Examples | Action |
| :--- | :--- | :--- | :--- |
| **`ANTISTASI_MAPPACK_PBO`** | `.pbo` with zero root `mission.sqm`, `>= 1` `<Folder>.<World>\mission.sqm` entries, AND PBO `prefix` matches Antistasi patterns (`x\A3A\addons\maps`, `x\A3AP\addons\maps`, `x\A3AE\addons\maps`, `a3a_maps`) OR root contains `MissionDescription\` + `config.cpp`/`config.bin`. *(Map discovery is driven by PBO entry table — works identically on plaintext `config.cpp` [Ultimate] and binarized `config.bin` [Community/HEMTT]!)* | Antistasi Ultimate (`maps.pbo`), Antistasi - The Mod (`a3a_maps.pbo`), Antistasi Plus, `A3AExtender` map packs | Display searchable map picker -> extract selected map -> apply **Option B** (or Option A if enabled) -> patch -> output standalone `mpmissions\` `.pbo`. |
| **`MULTI_MISSION_ADDON_PBO`** | `.pbo` with zero root `mission.sqm`, `>= 1` `<Folder>.<World>\mission.sqm`, non-Antistasi prefix. | Third-party scenario/campaign addon packs | **Supported in v1.0** with prominent Amber `DiagnosticCard` (`INVD-DIAG-112`): *"Untested Multi-Mission Pack — This mod pack has not been tested with the patcher and may cause unexpected issues. Generalized bundling will be attempted; please test locally before deploying to a live server."* |
| **`STANDALONE_MISSION_PBO`** | `.pbo` with `mission.sqm` at root (case-insensitive). | A3Wasteland, KP Liberation, Liberation RX, Invade & Annex, Hearts & Minds, Direct Action, Legacy Antistasi 2.x, custom MP `.pbo`s | Unpack to isolated temp stage -> patch -> output new `<Stem>_ID.<World>.pbo`. |
| **`UNPACKED_MISSION_DIR`** | Directory containing `mission.sqm` at root. | Eden Editor exports, `mpmissions\MyMission.Altis\`, Git mission repos | Copy to temp stage -> patch -> output `.pbo` (and optionally sibling unpacked folder if requested). |
| **`REJECTED_TARGET`** | Encrypted `.ebo`/`Encr` (`0x456e6372`), obfuscated duplicate headers, non-mission addon (e.g., `core.pbo`), or missing `mission.sqm`. | `core.pbo`, DLC `.ebo`, weapon mods | Halt cleanly at Stage 1 with exact `INVD-DIAG-1xx` code and plain-English guidance. |

### 4.2 Pure-Python Bidirectional PBO Engine (`core/pbo_codec.py`)
Upgrades our existing write-only `Scripts/pack_invd.py` into a hardened, streaming binary codec:
* **Uncompressed (`0x0`) & Bohemia LZSS (`0x43707273` / `Cprs`) Support:** Full Bohemia Arma LZSS decompressor (12-bit relative backward pointer, 3–18 byte match length, space-filled `0x20` pre-window semantics, trailing 4-byte unsigned additive checksum) with **dual integrity assertion** (`len == original_size` AND `sum(bytes) & 0xFFFFFFFF == expected_csum` -> `INVD-DIAG-203` on any mismatch). Essential for A3Wasteland / Liberation PBOs packed with Mikero `MakePbo` or Addon Builder.
* **Streaming SHA-1 Footer Verification:** Chunked 1 MB SHA-1 validation over `file[0:data_end]` against the 21-byte `\x00 + SHA1` footer (handles 150 MB+ `maps.pbo` at constant memory).
* **Security & Obfuscation Rejection:** Rejects `Encr` (`0x456e6372`), unknown fourcc packing methods, duplicate case-insensitive entry names (obfuscation signature), out-of-bounds sizes, and **PBO-Slip** path traversal (`..\`, leading `/`, drive letters).
* **Binary `mission.sqm` Byte-Identity Lock:** Detects `\x00raP` binarized `mission.sqm` (3 of 71 maps inside `maps.pbo` are already binarized: `egl_laghisola`, `IslaPera`, `Stratis`!), passes `mission.sqm` through untouched as raw bytes, and asserts `source_sqm_sha256 == output_sqm_sha256` at Post-Flight!
* **Clean Mission PBO Packing:** Always writes uncompressed (`0x0`), Windows backslash latin-1 paths, deterministic sort, empty `Vers` header (**explicitly stripping any addon `prefix` property** and `$PBOPREFIX$`), plus valid 21-byte SHA-1 footer.

### 4.3 Lexer-Driven, Brace-Aware `description.ext` Config Merger (`core/ext_merger.py`)
Naive regex patching corrupts complex real-world missions. The merger uses a stateful Arma 3 config tokenizer + recursive local `#include` graph walker:
* **Exact Arma 3 Lexical Fidelity:** Properly handles `//` & `/* */` comments, **Arma doubled-quote string escaping (`""`, NOT C-style `\"`)**, backslash line continuations, `#include "..."` / `<...>`, `#define`, and conditional nesting (`#ifdef`/`#ifndef`/`#if`/`#elif`/`#else`/`#endif`).
* **Surgical Byte-Span Splicing with Idempotent Sentinels:** Never rewrites user formatting. Splices strictly at verified byte offsets before a target class's closing `}` (computing exact `..\` prefix if the target class lives inside a subfolder include like `ui\dialogs.hpp`), wrapped in idempotent markers:
  ```cpp
  // >>> INVD_PATCHER_START: CfgFunctions v2.2.0 >>>
  #include "invd\cfgFunctions.hpp"
  // <<< INVD_PATCHER_END: CfgFunctions <<<
  ```
* **Minimal Injection Surface (Only 2–3 Config Touchpoints!):**
  1. `CfgFunctions` (registers `invd\cfgFunctions.hpp` with `preInit = 1` & `postInit = 1` — **zero edits to `init.sqf`, `initServer.sqf`, or `initPlayerLocal.sqf`!**).
  2. `RscTitles` (injects `RscTitleIvnMisProgressBar`) + root-level `#include "invd\ui\dialogs.hpp"` (`RscDisplayIvnMisAmmoRepack` with self-contained `Invd_Rsc*` base classes). *(Zero `CfgSounds` touchpoint thanks to `getMissionPath` direct `playSoundUI`!)*
  3. `CfgRemoteExec` (Mode-Aware Policy):
     * `mode = 2` (Allow All, e.g., Antistasi) or absent -> **No edit needed.**
     * `mode = 1` (Strict Whitelist, e.g., Liberation / Wasteland / I&A) -> Splice `class ivn_mis_fnc_stripUnit { allowedTargets = 0; };` inside `CfgRemoteExec >> Functions`.
     * `mode = 0` (All RemoteExec Blocked) -> **Never weaken mission security** by changing `mode = 0`! Leave `CfgRemoteExec` untouched, emit `WARNING` `INVD-DIAG-305`, and activate `fn_stripUnit.sqf`'s `publicVariableServer` + server `addPublicVariableEventHandler` fallback so server-owned AI corpses still strip cleanly without infinite loot duplication!
* **7 Mandatory Refusal Gates (Never Corrupt Ambiguous Missions):**
  Refuses auto-patching cleanly and exports a tailored **`MANUAL_INTEGRATION_GUIDE.txt`** (with exact file, line number, and copy-paste snippets) if any of these occur: unbalanced braces (`INVD-DIAG-301`), target class inside `#ifdef`/`#if`/`#else` (`302`), macro-generated class or dynamic `#include MACRO` (`303`), target class owned by an external addon VFS include (`304`), pre-existing duplicate root classes (`307`), inherited empty class syntax `class CfgFunctions : Base {};` (`308`), or binarized `description.ext` (`309`).

### 4.4 Non-Destructive Safety, Atomic Commits & Arma 3 Dot-Naming Rules
* **Read-Only Input & Forbidden Output Zones (`INVD-DIAG-003`):** Hard-refuses writing over the input path, inside Steam Workshop (`steamapps\workshop\content\107410\`, `!Workshop\`), or inside any `@Mod\addons\` folder.
* **Atomic Commit Protocol:** Stages inside isolated temp dir -> packs to hidden sibling `<dest_dir>\.<name>.invd_tmp_<pid>` -> runs full Stage 5 Post-Flight Verification on `.invd_tmp` -> commits via atomic `os.replace()` ONLY if `fatal_count == 0`. Zero half-written `.pbo` files ever land in `mpmissions\`.
* **Arma 3 Single-Dot Filename Rule (`INVD-DIAG-005` / `006`):**
  * **Critical Gotcha:** Extra dots in the template stem (e.g., `Antistasi.ID.Altis.Altis.pbo` or `A3Wasteland_v1.4.Stratis.pbo`) break Arma 3's `<templateName>.<worldName>.pbo` parser, `server.cfg`, and hosting panels!
  * Enforces strict canonical grammar **`^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.pbo$`** with exact `<worldName>` casing preserved:
    * Antistasi `Antistasi_Altis.Altis` + `_ID` -> **`Antistasi_ID_Altis.Altis.pbo`** -> `template = "Antistasi_ID_Altis.Altis";`
    * Generic `KP_Liberation_Altis.Altis.pbo` + `_ID` -> **`KP_Liberation_Altis_ID.Altis.pbo`**
    * Dotted `A3Wasteland_v1.4.Stratis.pbo` + `_ID` -> auto-sanitized **`A3Wasteland_v1_4_ID.Stratis.pbo`** (logs `WARNING` `INVD-DIAG-006`).
* **Idempotency & Upgrade Tracking (`.invd_patch_manifest.json`):** Embedded at patched mission root (ignored by Arma 3). Stores schema version, INVD version/build, source PBO SHA-256, `mission.sqm` SHA-256, Antistasi `VERSION_AR` & map folder, settings SHA-256, and exact sentinel injection map—enabling clean 1-click **Re-Patch / Upgrade** or **Unpatch / Clean Restore** without double-injection!

---

## 5. Exhaustive Debugging & Diagnostic Engine (`INVD-DIAG-*`)

Every patching run executes a 6-stage deterministic diagnostic pipeline (`0: Pre-Flight` -> `1: Inspect` -> `2: Extract` -> `3: Config & Settings` -> `4: Pack` -> `5: Post-Flight Verify`). Every finding emits a typed `DiagnosticItem(code, stage, severity, title, what_happened, why_it_matters, how_to_fix, technical_details, recovery_action)`.

### 5.1 Master Diagnostic & Error-Code Taxonomy (Summary Table)

| Range | Stage | Key Codes & Automated Catch Conditions |
| :--- | :--- | :--- |
| **`001–008`** | **0: Pre-Flight** | `001` File missing/locked by Arma 3 (`WinError 32`); `002` Insufficient disk space (`< 3x mission + 50 MB`); `003` Forbidden output zone (Workshop/`@Mod`/input overwrite); `004` Existing output overwrite gate; `005` Illegal dots/spaces in filename; `006` Source stem dots auto-sanitized (`WARN`); `007` Bundled `invd` payload SHA-256 self-check failed; `008` GitHub Releases payload download/SHA-256 verification failed (auto-falls back to local cache / bundled snapshot with `WARN`). |
| **`101–112`** | **1: Inspect** | `101` Encrypted `.ebo`/`Encr` PBO; `102` Unknown PBO packing fourcc; `103` Obfuscated PBO (duplicate entry table); `104` Source SHA-1 footer corruption; `105` Legacy missing SHA-1 footer (`WARN`); `106` Malformed trailer bytes; `107` No `mission.sqm` (wrong PBO selected, e.g., `core.pbo`); `108` Option A requested without `Vers` `prefix`; `109` Already-patched `.invd_patch_manifest.json` detected (triggers clean upgrade path); `110` Binary `\x00raP` `mission.sqm` locked for passthrough (`INFO`); `111` Target classification summary (`INFO`); `112` Non-Antistasi multi-mission addon pack detected (`WARN` — untested pack advisory banner). |
| **`201–205`** | **2: Extract** | `201` PBO-Slip path traversal blocked; `202` LZSS (`0x43707273`) entries decompressed cleanly (`INFO`); `203` LZSS size or 32-bit checksum mismatch; `204` Selected Antistasi map folder missing; `205` Missing parent include file (e.g. `MissionDescription\master.hpp` or `script_component.hpp`) inside map pack. |
| **`301–321`** | **3: Config & Settings** | `301` Unbalanced `{`/`}` braces (refusal + Manual Guide); `302` Target class inside `#ifdef`/`#if` (refusal + Manual Guide); `303` Macro-synthesized class / dynamic `#include` (refusal + Manual Guide); `304` External addon-owned target class (refusal + Manual Guide); `305` `CfgRemoteExec mode = 0` preserved + `publicVariableServer` fallback active (`WARN`); `306` `CfgRemoteExec` audit pass (`INFO`); `307` Pre-existing duplicate root class (refusal); `308` Inherited empty class syntax (refusal); `309` Binarized `description.ext` (refusal); `310` Circular `#include` cycle; `311` Fresh `description.ext` created (`WARN`); `312` Non-entrypoint `mapInfo.hpp` `..\BuildObjectsList.hpp` safely ignored (`INFO`); `313` Linux case-mismatch auto-normalized (`WARN`); `314` Unmanaged legacy `invd\` or IDD collision (`78500`/`78600`); `315` Malformed existing `stringtable.xml` left untouched + SQF fallback active (`WARN`); `320` Invalid/unsafe custom `invd_settings.sqf` rejected; `321` Settings version skew filled with defaults (`WARN`). |
| **`401–402`** | **4: Pack** | `401` Temp PBO write / atomic `os.replace` I/O failure; `402` Non-Latin1 internal asset filename unsupported by BI PBO spec. |
| **`501–507`** | **5: Post-Flight Verify** | `501` Re-read output PBO SHA-1 mismatch; `502` Output `mission.sqm` SHA-256 differs from source (abort!); `503` Post-patch config syntax/brace/include verification failed; `504` Unresolved active `..\` parent escape detected in packed mission; `505` Missing/zero-byte required `invd\` payload asset; `506` All verification gates passed + atomic commit receipt (`INFO`); `507` Antistasi `missionGroup` missing/altered (aborts commit to protect persistent `missionProfileNamespace` saves). |

### 5.2 Support-Ready `patch_diagnostics_report.txt` (Amnesia-Safe)
One-click **"Save Debug Report"** writes a clean text report safe for Discord or Steam Workshop troubleshooting:
* **Automatic Redaction:** Scrubs `C:\Users\<Username>\` -> `%USERPROFILE%\` and strips any SteamID64s or credentials.
* **6 Structured Blocks:** Environment -> Target Summary -> Settings Override Summary -> Config Merge Plan -> Ordered Diagnostic Log (`[STAGE][SEVERITY][CODE]`) -> Post-Flight Cryptographic Receipt (`mission.sqm` SHA-256 + PBO SHA-1).

---

## 6. Admin Custom Settings Exporter & Dual-Runtime Execution (Brea + Echo)

Addresses the exact workflow requested in [INVD-DUMP.md](file:///K:/Projects/Arma/projects/InventoryDumper/docs/INVD-DUMP.md#L2) across all **27 settings** (`24` global server rules + `3` client HUD/audio preferences audited in `XEH_preInit.sqf`):

1. **In-Game 1-Click Export (`ivn_dumper_fnc_exportSettings`):**
   * Shipped in both `@InventoryDumper` and the mission bundle (`[] call ivn_dumper_fnc_exportSettings;` or via Admin Export button).
   * **Arma 3 MP Clipboard Trap Solved:** Because `copyToClipboard` silently no-ops in Multiplayer, the exporter always opens a clean **`RscDisplayInvdSettingsExport`** modal with a pre-selected multi-line `RscEdit` box (`Ctrl+A`, `Ctrl+C` works in SP, 3DEN, AND MP!), auto-copies in SP/3DEN, and logs a delimited backup copy to `.rpt`.
   * Emits a pure declarative data array (`INVD_SETTINGS_EXPORT_V1`, 2-tuple `[globalsPairs, clientDefaultPairs]`) — valid SQF **and** safely parseable in Python without executing SQF.
2. **Zero-Trust Patcher Ingestion (`core/settings_validator.py`):**
   * Accepts `Browse invd_settings.sqf`, 1-click **"Paste from Clipboard"**, or legacy CBA `force ivn_dumper_* = ...;` paste snippets.
   * **NEVER executes SQF.** Strictly validates every key/type/range against the 27-entry allowlist schema (rejects arbitrary code like `compile`/`call`/`remoteExec` -> `INVD-DIAG-320`) and bakes a canonical `invd\invd_settings.sqf` into the mission.
3. **Dual-Runtime Execution Matrix (With OR Without `@CBA_A3`):**

| Server / Client Mix | Server Logistics Rules (24 Globals) | Client Preferences (3 Locals) | Runtime Scheduler |
| :--- | :--- | :--- | :--- |
| **Pure Vanilla Server + Vanilla Clients** *(Wasteland, I&A)* | Both load baked `invd\invd_settings.sqf` at `preInit` identically. | Applies 3 baked client defaults. | Native `EachFrame` PFH + `Respawn` EH shim activates automatically. |
| **CBA Server + CBA Clients** *(Antistasi Ultimate, no `@InventoryDumper`)* | Passes baked values as defaults to `CBA_fnc_addSetting` — admins keep live `ESC -> Addon Options -> Server` overrides! | Players can tune HUD/sound mute + CBA keybinds locally. | Native CBA PFH & player events. |
| **Vanilla Server + Sideloaded `@CBA_A3` Client** | **Tamper Guard:** Server broadcasts `ivn_mis_serverHasCBA = false`; mission enforces baked globals so a client's local CBA profile **cannot** alter server capacity/radius rules! | Client retains local CBA menu only for the 3 client preferences + hotkeys. | Client CBA PFH. |
| **CBA Server + Sideloaded `@InventoryDumper` Client (via `.bikey`)** | **Zero `cba_settings.sqf` Edits Required!** Both files stay 100% separate. Because the server's `fn_missionPreInit` registers the exact same 24 `ivn_dumper_*` global CBA setting names (`isGlobal = true`) using `invd\invd_settings.sqf` as defaults, CBA natively syncs the server's values to sideloading `@InventoryDumper` clients without touching Antistasi's `cba_settings.sqf`! | Mission payload detects `CfgPatches >> ivn_dumper_main` and stands down cleanly. | Client `@InventoryDumper` addon owns lifecycle. |

---

## 6.5 Decoupled GitHub Distribution & Live Payload Auto-Fetcher (Brea + April)

Per architectural sign-off, the **Mission Patcher** is a **separate GitHub-hosted sub-project** decoupled from `@InventoryDumper` on Steam Workshop. Both `@InventoryDumper` (publishing its versioned `mission_template_vX.Y.Z.zip` + `payload_manifest.json` on GitHub Releases) and `InventoryDumper-MissionPatcher` live on GitHub so admins never have to re-download the patcher `.exe` when Inventory Dumper updates:

1. **Startup Auto-Fetch Pipeline (`core/payload_updater.py`):**
   * Queries the Inventory Dumper GitHub Releases API (`releases/latest`) asynchronously on launch (5-second timeout, zero UI freeze).
   * Compares remote release tag against cached payload in `%LOCALAPPDATA%\InventoryDumper_MissionPatcher\cache\`.
   * Downloads `mission_template_vX.Y.Z.zip` + `payload_manifest.json` into a `.tmp` file, verifies its **SHA-256 cryptographic digest** before extracting (Brea Zero-Trust Gate — rejects tampered/partial downloads with `INVD-DIAG-008`), and atomically promotes it into the local cache.
2. **Triple-Layer Offline & Rate-Limit Resilience:**
   * **Tier 1 (Online Latest):** Fresh SHA-256-verified payload from GitHub Releases (`Payload: v2.2.0 — Up to date ✓`).
   * **Tier 2 (Local Cache):** Last verified downloaded payload in `%LOCALAPPDATA%` if offline or GitHub API rate-limited (`60 req/hr` unauthenticated).
   * **Tier 3 (Bundled Baseline Fallback):** Compact (~1.35 MB) baseline `mission_template/` snapshot bundled inside the `.exe` so first-run offline usage still works out of the box.
3. **Version Pinning & Re-Patch UX:** Advanced drawer allows picking a specific cached version (or loading a local `mission_template.zip`) for rollback safety. When Inventory Dumper ships a new release, Little Timmy simply re-opens the existing `.exe` and clicks Patch — the new payload pulls automatically.

---

## 6.6 Empirical `core.pbo` Verification Findings (Antistasi Ultimate `v12.4.2`)

Direct forensic inspection of [core.pbo](file:///K:/Projects/Arma/projects/InventoryDumper/docs/maps/core.pbo) (1,580 entries, uncompressed `0x0`, prefix `x\A3A\addons\core`) settled four critical unknowns with 100% certainty:

1. **Persistent Campaign Save-Slots — 100% COMPATIBLE ON RENAME:**
   * `core.pbo` contains **0 references** to `missionName`.
   * `functions\Save\fn_collectSaveData.sqf` and `fn_saveLoop.sqf` store modern saves in `missionProfileNamespace` keyed by `[_campaignID, _worldName]`.
   * Because `MissionDescription\master.hpp` declares **`missionGroup = "AntistasiUltimate";`**, Arma 3 shares ONE `missionProfileNamespace` profile file across every mission sharing that `missionGroup`! Preserving `missionGroup` intact means `Antistasi_ID_Altis.Altis.pbo` loads existing mid-campaign Altis saves seamlessly with **zero save loss**.
   * **Added Post-Flight Gate (`INVD-DIAG-507`):** Post-flight verifier asserts `missionGroup` is preserved intact on Antistasi outputs so campaign saves can never be orphaned.
2. **Dynamic `VERSION_AR` Auto-Sync (Even Under Option B!):**
   * `functions\init\fn_initPreJIP.sqf:47-52` checks `missionConfigFile >> "A3A" >> "version"` against `MINIMUM_MISSION_VERSION_AR` (`10,0,0`).
   * Under Option B, `MissionDescription\master.hpp` -> `script_component.hpp` -> `#include "\x\A3A\addons\core\Includes\script_mod.hpp"` resolves `VERSION_AR` **live from the loaded `core.pbo`** at mission load time! Thus Option B never causes stale `A3A >> version` mismatch warnings when `@Antistasi Ultimate` updates.
3. **`Pictures\Mission\*` Must Be Preserved:**
   * `functions\init\fn_initServer.sqf:30-31` (`Pictures\Mission\whiteboard.jpg` / `whiteboard.paa`) and `fn_credits.sqf:8` (`Pictures\Mission\logo.paa`) load these assets relative to mission root. The extractor MUST copy the entire `<MapDir>\*` tree intact (never strip `Pictures\Mission\`).
4. **Zero Blacklist or Namespace Collisions:**
   * `fn_modBlacklist.sqf` only blocks `MCC_isMode`, `ALiVE_require`, and `asr_ai3_main`.
   * `fn_initPreJIP.sqf:36` only rejects `missionConfigFile >> "CfgFunctions" >> "A3A"` (pre-mod legacy Antistasi) — our isolated `ivn_mis` tag is 100% clear. Antistasi Ultimate's bundled legacy `MR_Dialog` (`Scripts\MagRepack\`) has zero classname/IDD overlap with `RscDisplayIvnMisAmmoRepack` (`IDD 78500`).

---

## 7. Mika's Adversarial Red-Team Audit: 12 Mission-Patching Edge Cases

| ID | Edge Case Scenario | Real-World Failure Symptom | Root Cause | Automated Patcher Detection | Mitigation / Plain-English Fix |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **EDGE-01** | **Double-Load Collision** (Player joins patched mission WITH `@InventoryDumper` enabled) | 28 `Attempt to override final function` RPT errors, doubled scroll/ACE menus, single hotkey triggers 2 overlapping bars, UI mismatch. | `compileFinal` tag clash (`ivn_dumper`), `missionConfigFile` UI shadowing, hardcoded `'ivn_dumper_fnc_*'` literals. | Static verification ensuring zero un-namespaced `ivn_dumper_fnc_` literals in emitted `invd\` payload. | Isolated `ivn_mis` tag + `Rsc*IvnMis*` UI classes + runtime `CfgPatches >> ivn_dumper_main` yield guard so mission copy steps aside cleanly. |
| **EDGE-02** | **Strict `CfgRemoteExec` (`mode = 0` or `1`)** *(Wasteland, KP Liberation, I&A)* | Players dump/collect dead AI bodies -> loot spawns, **corpse stays fully geared** -> **infinite loot duplication exploit!** | `fn_stripUnit.sqf:21` `remoteExecCall` is silently dropped under `mode = 0/1` for server/HC-owned AI bodies. | Recursive `#include` AST scan of `CfgRemoteExec >> Functions >> mode`. | Auto-whitelist `ivn_mis_fnc_stripUnit` when `mode = 1`; ship `publicVariableServer` + server PVH fallback when `mode = 0` (never weakening `mode = 0`). |
| **EDGE-03** | **Existing `stringtable.xml` Overwrite, Malformed XML & Missing `<Original>`** | Overwriting erases mission briefings/shops; strict XML parsers crash on real comments like `maps.pbo`'s `<!--> ... </-->`; non-English players see blank menus. | Single mission-root stringtable; community XML quirks; `addons/main/stringtable.xml` has 0 `<Original>` tags. | Case-insensitive root scan + BOM/encoding check + fault-tolerant `</Project>` scan. | Emit `<Original>` + `<English>` on all 116 keys; fault-tolerant merge before `</Project>` (preserving original casing/BOM); ship SQF `fn_loc.sqf` HashMap fallback. |
| **EDGE-04** | **Duplicate `description.ext` Classes Hidden in Deep `#include` Chains** | Hard mission-load CTD: `Member already defined: CfgFunctions / RscTitles / CfgSounds`. | Arma forbids duplicate root blocks anywhere in the flattened `#include` stream (2–3 levels deep in Liberation/Wasteland). | Stateful comment-aware recursive `#include` lexer tracking exact file + brace offsets. | Eliminate `CfgSounds` via `getMissionPath` `playSoundUI`; splice `CfgFunctions`/`RscTitles` inside existing blocks before `}` (or refuse cleanly with Manual Guide). |
| **EDGE-05** | **Undefined `RscText` Base Classes vs. `import` Redefinition Crash** | Blank Eden/Antistasi crashes on `class RscText;` (`Undefined base class`); Liberation/Wasteland crashes on `import RscText;` (`Member already defined`). | `missionConfigFile` doesn't inherit `configFile` UI bases; big missions already define `class RscText`. | Static verifier confirming zero bare `class Rsc*;` and zero `import Rsc*;` in `invd\ui\dialogs.hpp`. | Ship 6 self-contained, uniquely prefixed `Invd_Rsc*` base classes inside `invd\ui\dialogs.hpp`. |
| **EDGE-06** | **Pure-Vanilla / No-CBA Dedicated Servers** *(A3Wasteland, I&A, KOTH)* | Zero scroll actions appear; manually triggered progress bar locks at 0% permanently, trapping ESC/mouse clicks and looping audio forever. | 48 hard `CBA_fnc_*` calls across 4 files + CBA-only `Extended_PreInit`/`PostInit`. | Static audit verifying every `CBA_fnc_*` call is guarded or routed through vanilla shim. | Native `CfgFunctions` `preInit`/`postInit` + ~25-line vanilla `EachFrame` PFH & `Respawn` shim + baked `invd_settings.sqf`. |
| **EDGE-07** | **Antistasi `..\missionDescription\` Parent Escape & Linux Case-Sensitivity** | Instant crash: `Include file ..\missionDescription\master.hpp not found`; Linux servers fail on `missionDescription` vs `MissionDescription` casing. | Verified in `maps.pbo`: all 71 maps traverse `..` above mission root and mismatch `MissionDescription` casing; `master.hpp` also traverses `..\script_component.hpp`. | Multi-mission PBO detector + recursive `..` crawler + exact-case PBO index lookup (`INVD-DIAG-313`). | **Option B (default):** Bundle `MissionDescription\` + `script_component.hpp` (~9 KB) locally with exact normalized casing; verify zero active `..` escapes at Post-Flight. |
| **EDGE-08** | **LZSS-Compressed, Obfuscated, Binarized (`mission.sqm`), or Signed Addon PBOs** | Naive unpacker corrupts compressed files; editing `maps.pbo` in place breaks `.bisign` (`verifySignatures = 2` kicks all players); text regex destroys `\x00raP` `mission.sqm`. | `0x43707273` (`Cprs`) LZSS packing; `.bisign` signatures; 3/71 Antistasi maps already use binarized `mission.sqm`. | Header fourcc audit, duplicate-entry obfuscation detector, `.bisign`/addon zone blocker, `\x00raP` detector. | Full Bohemia LZSS decompressor w/ dual checksum check; read-only source + standalone output PBO; raw-byte `mission.sqm` passthrough w/ SHA-256 verification. |
| **EDGE-09** | **Arma 3 Filename Dot-Split Trap, Spaces & Locked Steam Workshop Paths** | `Antistasi.ID.Altis.Altis.pbo` or spaces break `server.cfg` & hosting panels; patching inside `steamapps\workshop\` hits `WinError 32` lock or gets wiped by Steam updates. | Arma splits `<stem>.<world>.pbo` on `.`; Steam owns `workshop\content\107410\`. | Regex `^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.pbo$` + forbidden Workshop path guard + exclusive-write check. | Lock `.<world>.pbo` badge in GUI, auto-replace stem dots/spaces with `_` (`Antistasi_ID_Altis.Altis.pbo`), default output outside Workshop, print verbatim `server.cfg` snippet. |
| **EDGE-10** | **Persistent Save-Slot Mismatch & Identical Lobby `briefingName`** | Admin accidentally boots unpatched mission (two identical lobby titles) OR `missionProfileNamespace`-keyed mission starts a blank campaign after rename. | Identical `briefingName` when Antistasi mod is loaded; `missionProfileNamespace` keys off `missionName` (whereas Antistasi/Liberation key off `worldName` + campaign ID). | Mission fingerprinting (`A3A_fnc_initServer`, `GRLIB_`, `A3W_`, `missionProfileNamespace` grep) + `briefingName` check. | Preserve exact `.<worldName>` casing; optional `[InvD]` tag in `briefingName`; warn on `missionProfileNamespace` with "keep filename + `.bak` backup" option. |
| **EDGE-11** | **Re-Patching / Idempotency Corruption** (Upgrading an already-patched `.pbo`) | Duplicate `#include` lines cause `Member already defined` CTD; stale old SQF files linger inside `invd\`. | Append-only patching without clean teardown or manifest tracking. | Detect `.invd_patch_manifest.json` + sentinel tags (`INVD_PATCHER_START/END`) at Stage 1 (`INVD-DIAG-109`). | Strip prior sentinel blocks + wipe old `invd\` cleanly before re-injecting new version; also provide 1-click **"Unpatch / Clean Restore"** button. |
| **EDGE-12** | **Mid-Campaign Antistasi `maps.pbo` Upstream Update Drift** | Month 2 Workshop update bumps `A3A` `VERSION_AR` / `mission.sqm` markers while `mpmissions/` still runs Month 1's snapshot -> version warnings or broken spawns. | `master.hpp:13-16` stamps `class A3A { version[] = {VERSION_AR}; };` coupled to the `@Antistasi Ultimate` release. | Store source `maps.pbo` SHA-256 & `VERSION_AR` in `.invd_patch_manifest.json`; compare on re-scan. | Clear UI notice (*"When Antistasi updates on Steam, re-run the patcher — your save stays safe!"*) + saved preset JSON for 1-click re-patching. |

---

## 8. "Little Timmy" GUI/UX Architecture (Faye)

* **Visual Identity:** Inherits `Scripts/ArmaModBuilder.py`'s CustomTkinter Dark + Emerald palette (`gray17` cards, `#2AA876` / `#2CC985` Emerald, `#3B8ED0` Blue, `Consolas` monospace), upgraded with traffic-light surface tints (`#182921` Green, `#2B2416` Amber, `#2C1919` Red).
* **Calm Window Geometry:** `920x700` (`minsize 820x620`) **4-Step Guided Wizard** — replacing developer panels with one clean swappable stage at a time.
* **Strict Layout & Threading Invariants:**
  * **ZERO native synchronous popups** (`messagebox`, `simpledialog`, `window.alert`). All confirmations, warnings, errors, and `"Copied! ✓"` toasts render inline.
  * Strict background-worker `queue.Queue` + `self.after(50, _drain_ui_queue)` UI marshaling (never mutating widgets from worker threads).
  * Packaged as standalone Windows `.exe` via **PyInstaller** (`--onefile --windowed --collect-all customtkinter --add-data "mission_template;mission_template"`) using a `sys._MEIPASS` resource helper so non-technical admins never install Python.
  * Smart Steam auto-discovery parsing Windows Registry (`HKCU\Software\Valve\Steam\SteamPath`) + `libraryfolders.vdf` to auto-detect Antistasi Ultimate (`3020755032`), Antistasi Community (`2867537125`), Antistasi Plus (`2912941775`), `!Workshop`, and local `mpmissions\`.

### 8.1 4-Step Guided Wizard Flow

```text
┌─────────────────────────────────────────────────────────────────────────┐
│ HEADER (64px)   Inventory Dumper — Mission Patcher    [v2.2.0]  [? Help]│
├─────────────────────────────────────────────────────────────────────────┤
│ STEPPER (52px)  (1) Pick Mission ── (2) Options ── (3) Patch ── (4) Done│
├─────────────────────────────────────────────────────────────────────────┤
│                     SWAPPABLE STEP CONTENT STAGE                        │
├─────────────────────────────────────────────────────────────────────────┤
│ FOOTER (62px)   [← Back]     (inline status pill)     [Continue →]      │
└─────────────────────────────────────────────────────────────────────────┘
```

1. **Step 1 — Pick Your Mission or Antistasi Mod:**
   * Auto-detected clickable cards (`Antistasi Ultimate — 71 maps ready inside maps.pbo`, local `mpmissions\*.pbo`) + `Browse Mission .pbo` / `Browse Mission Folder`.
   * Inline searchable map picker automatically reveals when an Antistasi map-pack `.pbo` is selected, formatting friendly names (`Altis — Antistasi Ultimate`) and pinning popular maps (`Altis`, `Malden`, `Tanoa`, `Livonia`) at the top.
   * Bottom emerald badge: `"Safe Mode: Your original file is NEVER modified. This tool always creates a brand-new patched copy."`
2. **Step 2 — Customize Options *(Safe Defaults Pre-Filled)*:**
   * Editable `Template Name` / `Output Suffix` (`_ID` default) paired with a locked `.<WorldName>.pbo` badge and live filename preview (`Antistasi_ID_Altis.Altis.pbo`). Defaults save location to `Desktop\Patched_Missions\` for Workshop sources (never writing into Steam Workshop!).
   * Optional **Custom Server Settings** drop-in (`Browse invd_settings.sqf` or `Paste from Clipboard`) with instant schema badge (`"Valid settings file (24 server + 3 client settings)"`) + expandable 3-step in-game export hint.
   * **Collapsed `Advanced Options ▸` Drawer:** Option B (*Standalone Mission PBO — Recommended Default*) vs. Option A (*Addon VFS Prefix — Experimental*), verbose debug logging toggle, optional unpacked folder export (for Eden Editor), and optional `cba_settings.sqf` sync checkbox.
3. **Step 3 — Pre-Flight Check & Patch:**
   * Async **Traffic-Light Checklist** (🟢 Green / 🟡 Amber / 🔴 Red) covering Mission Integrity, PBO Compression, Antistasi Include Resolution, Config/RemoteExec/Stringtable Merge, and Destination Safety.
   * Any Red failure disables **`Patch Mission Now`** and renders an inline **`DiagnosticCard`** with 4 plain-English sections (`What Happened` / `Why It Matters` / `How To Fix It` / collapsed `▸ Technical Details` + `Copy Details`) plus an inline recovery button (`Pick Different Folder`, `Retry Check`, `Save Manual Guide`).
   * Smooth 6-phase `CTkProgressBar` (`Step 1 of 6` ... `Step 6 of 6`) with auto-expanding diagnostic feed on warnings/errors; locks navigation during active I/O.
4. **Step 4 — Done! Put It On Your Server:**
   * Hero success card + file size + `"Original file was not modified"` pill.
   * **`Open Folder`** button (`explorer /select,<output_pbo>` highlights the exact `.pbo` in Windows Explorer).
   * Ready-to-paste **`server.cfg` Snippet Card** with 1-click **`Copy server.cfg Snippet`** (omitting `.pbo` automatically!):
     ```sqf
     class Missions {
         class Mission1 {
             template = "Antistasi_ID_Altis.Altis";
             difficulty = "Regular";
         };
     };
     ```
   * Numbered 3-step upload checklist (`1. Upload .pbo to mpmissions` -> `2. Paste server.cfg snippet` -> `3. Restart & play — zero extra mods needed!`), plus **`Save Debug Report`** and **`Patch Another Mission`**.

---

## 9. "Little Timmy" Plain-English README & Script Documentation Standards (Echo)

### 9.1 End-User README Blueprint (`README_MISSION_PATCHER.md`)
Written strictly for a non-coder (**zero** unexplained jargon, short active sentences <= 20 words, immediate reassurance that no Python/coding is needed and originals are never touched, zero internal framework/squad tags):
1. **Hero Pitch:** 3-bullet summary (no coding, 100% non-destructive, full icon/audio/GUI parity with zero extra client Workshop downloads).
2. **"What Does This Tool Actually Do?" (Sealed Shipping Box Analogy):** Explains `.pbo` files as sealed shipping boxes that Arma 3 mails to every joining player—the patcher makes a *brand-new copy* of the box, tucks Inventory Dumper neatly inside, seals it under a new name, and leaves the original completely untouched. Includes a clear 2-bullet "Same vs. One Small Difference (no client CBA menu)" note.
3. **Side-by-Side 5-Step Quick-Start Guides:**
   * **Path 1:** *"I'm Running Antistasi or Antistasi Ultimate"* (pick auto-detected Antistasi -> search map -> leave `_ID` -> patch -> upload to `mpmissions` + paste `server.cfg`, keeping Antistasi loaded on server).
   * **Path 2:** *"I'm Running Wasteland, Liberation, Invade & Annex, or My Own Mission `.pbo`"* (browse `.pbo` or Eden folder -> patch -> upload + paste `server.cfg`).
4. **"How to Use Your Own Custom Settings":** 4-step visual guide (tune in-game CBA sliders -> run export command -> paste/save `invd_settings.sqf` with Notepad "All Files" warning -> drop into Step 2), PLUS a bonus callout explaining optional client sideloading via `InventoryDumper.bikey` in the server's `keys\` folder.
5. **"What If Something Goes Wrong?" Plain-English Lookup Table:** Translates 7 intimidating Arma terms (`CfgRemoteExec`, `#include` not found, `LZSS compression`, `stringtable.xml`, `server.cfg template`, `WinError 32` file lock, duplicate scroll actions) into 1-sentence plain-English meanings and 1-sentence fixes.
6. **Community Credits:** Dedicated acknowledgment thanking **NutzMcKracken** (Steam Workshop, Nov 30) plus existing Freesound.com & BigSoundBank.com royalty-free audio credits.

### 9.2 Self-Documenting Python Code & Commenting Standards
Every module inside the future patcher codebase (`Scripts/mission_patcher/` or `projects/InventoryDumper/tools/mission_patcher/`) MUST enforce:
1. **Clean Module Header (Zero Meta-Tags):** Plain-English summary of what the file does + explicit non-destructive safety guarantee.
2. **"Explain WHY, Not WHAT" Commentary:** Narrative comments before every binary `struct` unpack, LZSS pointer shift, XML insertion, or config brace scan explaining the Arma format contract.
3. **Standardized `# [ARMA GOTCHA]` Tag:** Explicitly annotates every Arma-specific safeguard (Windows backslash latin-1 PBO paths, single-dot `.<World>.pbo` rule, `server.cfg` omitting `.pbo`, Antistasi `..\missionDescription\` escape, Arma `""` string quote escaping, `WinError 32` atomic temp-file swap) so future contributors never "simplify" them away.
4. **Typed Dataclasses + Google-Style Docstrings:** Strong type hints (`pathlib.Path`, `DiagnosticItem`, `PreFlightReport`) and 4-part docstrings (`Summary`, `Args`, `Returns`, `Raises`) on all public functions.
5. **`re.VERBOSE` Annotated Patterns:** Every non-trivial regex uses `re.VERBOSE` with per-line plain-English explanations.
6. **Strict Layer Decoupling:** Pure headless engine (`core/pbo_codec.py`, `core/antistasi.py`, `core/ext_merger.py`, `core/settings_validator.py`, `core/preflight.py`, `core/diagnostics.py`) strictly isolated from GUI presentation (`ui/app.py`, `ui/steps/`, `ui/widgets/diagnostic_card.py`), enabling automated pytest unit/integration testing against real `maps.pbo` and synthetic Wasteland/Liberation fixtures!

---

## 10. Modular Codebase Topology & Implementation Roadmap

```text
projects/
├── InventoryDumper/                         # Git Repo 1: MichaelJmad/Arma3-InventoryDumper
│   ├── addons/{main,dump,collect,transfer,ammo}/
│   ├── keys/InventoryDumper.bikey           # Public key ONLY (private key stays in shared/keys/)
│   ├── docs/RELEASE_PACKAGING_GUIDE.md      # 3-ZIP Release SOP + Release Notes template
│   ├── mission_template/                    # Auto-generated by `Scripts/pack_invd.py --export-mission-template`
│   │   └── invd/                            # Self-contained payload (ivn_mis tag, Invd_Rsc*, vanilla PFH shim)
│   └── release/vX.Y.Z/                      # Git-ignored 3-ZIP release staging folder
│
└── InventoryDumper-MissionPatcher/          # Git Repo 2: MichaelJmad/Arma3-InventoryDumper-MissionPatcher
    ├── main.py                              # Entry point (GUI default, --cli headless mode)
    ├── config.json                          # GitHub Releases payload endpoint (MichaelJmad/Arma3-InventoryDumper)
    ├── version.json                         # Patcher semantic version
    ├── README.md                            # "Little Timmy" plain-English end-user guide
    ├── LICENSE                              # MIT License
    ├── build_exe.py                         # PyInstaller standalone .exe packager
    ├── core/
    │   ├── models.py                        # Typed dataclasses (MissionSource, PatchOptions, DiagnosticItem)
    │   ├── payload_updater.py               # GitHub Releases auto-fetcher + SHA-256 verifier + offline cache
    │   ├── diagnostics.py                   # 42-code INVD-DIAG-* catalog + redacted report exporter
    │   ├── pbo_codec.py                     # Streaming PBO reader/writer + Bohemia LZSS + SHA-1 verifier
    │   ├── detector.py                      # 4-target auto-classifier + Steam VDF Antistasi scanner
    │   ├── antistasi.py                     # Option B bundler (default) + Option A VFS prefix fallback
    │   ├── ext_merger.py                    # Arma lexer, include graph, surgical splicer & 7 refusal gates
    │   ├── stringtable_merger.py            # Fault-tolerant XML merger + <Original> normalizer
    │   ├── settings_validator.py            # Zero-trust 27-setting allowlist parser & invd_settings emitter
    │   └── patch_pipeline.py                # 6-stage orchestrator (Pre-Flight -> Atomic Commit -> Verify)
    ├── ui/
    │   ├── app.py                           # 920x700 4-Step CustomTkinter Wizard + queue.Queue marshaler
    │   ├── theme.py                         # Dark/Emerald + Traffic-Light design tokens
    │   ├── steps/                           # step1_source.py, step2_options.py, step3_patch.py, step4_done.py
    │   └── widgets/                         # diagnostic_card.py, map_picker.py, stepper_bar.py
    └── tests/                               # Automated pytest suite (real maps.pbo + synthetic fixtures)
```

### Phased Execution Plan (Post Sign-Off & Brea Backup Gate)
* **Phase 1 — Mission Payload Converter (`pack_invd.py --export-mission-template`):** Implement the 7 mission-conversion adaptations (Section 3.1) + `fn_exportSettings.sqf` (`RscDisplayInvdSettingsExport`), generating a verified, zero-drift `mission_template/invd/` bundle directly from `addons/`.
* **Phase 2 — Core Headless Patcher Engine & Test Harness (`core/` + `tests/`):** Build `pbo_codec.py` (with Bohemia LZSS), `detector.py`, `antistasi.py` (Option B + Option A flag), `ext_merger.py`, `stringtable_merger.py`, `settings_validator.py`, `diagnostics.py`, and `patch_pipeline.py`. Validate against real [maps.pbo](file:///K:/Projects/Arma/projects/InventoryDumper/docs/maps/maps.pbo) (`Antistasi_Altis.Altis` + binarized `Antistasi_IslaPera.IslaPera`) and synthetic Wasteland / Liberation / malformed-XML / strict-`CfgRemoteExec` test suites.
* **Phase 3 — "Little Timmy" CustomTkinter GUI & `.exe` Packaging (`ui/` + `build_exe.py`):** Implement the 4-Step Guided Wizard, `DiagnosticCard`, Steam library auto-scanner, and PyInstaller `.exe` build.
* **Phase 4 — Live Arma 3 Multiplayer Verification & Plain-English Docs (`README_MISSION_PATCHER.md`):** Live-test patched `Antistasi_ID_Altis.Altis.pbo` + a vanilla no-CBA mission on dedicated server (checking Option B, Option A live gate, corpse stripping, audio, MagRepack GUI, double-load yield, and custom settings bake-in). Finalize `README_MISSION_PATCHER.md` and release alongside `v2.2.0`.

---

## 11. Status Summary & Sign-Off Decisions

### SETTLED ARCHITECTURE (100% SIGNED OFF)
* **Decoupled Sibling Sub-Project & 3-ZIP Release Pipeline:** `MichaelJmad/Arma3-InventoryDumper` (`projects/InventoryDumper/`) and `MichaelJmad/Arma3-InventoryDumper-MissionPatcher` (`projects/InventoryDumper-MissionPatcher/`) are independent GitHub repositories following [RELEASE_PACKAGING_GUIDE.md](file:///K:/Projects/Arma/projects/InventoryDumper/docs/RELEASE_PACKAGING_GUIDE.md) (3 separate ZIPs + `payload_manifest.json` + `SHA256SUMS.txt` + `RELEASE_NOTES_vX.Y.Z.md`). On launch, `core/payload_updater.py` pulls the latest SHA-256-verified `InventoryDumper_MissionTemplate_vX.Y.Z.zip` from GitHub Releases (with `%LOCALAPPDATA%` cache + bundled offline fallback inside the `.exe`).
* **Full Multi-Mission Support:** Supports Antistasi variants (*Antistasi Ultimate*, *Antistasi Community*, *Antistasi Plus*), standard single-mission `.pbo`/folders (*A3Wasteland*, *KP Liberation*, *Invade & Annex*, custom Eden), **AND** generic multi-mission mod packs (`MULTI_MISSION_ADDON_PBO`) in v1.0 with an explicit Amber untested-pack advisory warning (`INVD-DIAG-112`).
* **Primary Antistasi Mode & Verified Save Compatibility:** **Option B** (bundle `MissionDescription\` + `script_component.hpp` + full `<MapDir>\*` including `Pictures\Mission\*` with exact-case Linux normalization) as default; **Option A** (`\<PboPrefix>\` rewrite) documented and gated behind Experimental flag. Verified against [core.pbo](file:///K:/Projects/Arma/projects/InventoryDumper/docs/maps/core.pbo): preserving `missionGroup = "AntistasiUltimate";` guarantees 100% persistent save compatibility across `Antistasi_ID_Altis.Altis.pbo`, and `VERSION_AR` stays dynamically synced with `core.pbo` at load time.
* **Separate Settings Files (`invd\invd_settings.sqf` + untouched `cba_settings.sqf`):** Keep `invd\invd_settings.sqf` completely separate from mission-root `cba_settings.sqf` (never mutating Antistasi's TFAR/ACE `cba_settings.sqf`). Sharing the 24 `ivn_dumper_*` global CBA setting names lets CBA's native server-to-client sync cover both mission-only AND `.bikey`-sideloading mod clients automatically.
* **Zero-`CfgSounds` & Zero-`init.sqf` Footprint:** Use `playSoundUI [getMissionPath ...]` + `CfgFunctions` `preInit`/`postInit` + self-contained `Invd_Rsc*` UI base classes + isolated `ivn_mis` tag + dual-layer `CfgRemoteExec` / `publicVariableServer` corpse stripper.
* **Pure-Vanilla Compatibility:** Built-in ~25-line vanilla `EachFrame` PFH & `Respawn` shim ensures zero-CBA servers (A3Wasteland, Invade & Annex) work at 100% parity while still unlocking CBA Addon Options & Keybinds whenever `@CBA_A3` is loaded.
* **Non-Destructive & Single-Dot Safety:** Never mutates source files or Steam Workshop folders; enforces `<Stem>_ID.<World>.pbo` single-dot naming (`Antistasi_ID_Altis.Altis.pbo`), atomic temp-file swaps, `.invd_patch_manifest.json` idempotency, 42 structured `INVD-DIAG-*` diagnostics, and zero-jargon "Little Timmy" `README.md`.

### READY FOR EXECUTION
All architectural unknowns are resolved. Next action upon authorization: **Phase 1** (`pack_invd.py --export-mission-template` + `fn_exportSettings.sqf`).
