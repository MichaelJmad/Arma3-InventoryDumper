# ARCHITECTURAL FEASIBILITY STUDY: Server-Side Only (`-serverMod=`) Deployment

> **Document Code:** ARCH-RND-001  
> **Subject:** Feasibility of Converting `@InventoryDumper: Logistics Edition` to a Server-Side Only Mod  
> **Lead Analysts:** Brea (Security & Server Architecture), Mika (Runtime/Network), Faye (UI/UX), Commander April  
> **Status:** TECHNICAL ADVISORY REPORT (Documented from `INVD-DUMP.md`)  
> **Date:** 2026-12-03

---

## 1. User Question

From [INVD-DUMP.md](file:///K:/Projects/Arma/projects/InventoryDumper/docs/INVD-DUMP.md#L15):
> *"What is the feasibility of making this entire mod set server-side only, since it's scripts, I believe it should be possible. What limitations is that going to impose upon the clients connecting, and server management such as settings?"*

---

## 2. Executive Verdict

**VERDICT: NOT VIABLE FOR THE FULL FEATURE SET — PARTIALLY VIABLE ONLY AS A STRIPPED "LITE" EDITION OR MISSION-EMBEDDED SCRIPT PACK.**

While the core *business logic* of Inventory Dumper is SQF scripting, **over half of the user-facing experience in `v2.1.0` relies on client-side `configFile` definitions and packed binary assets** that Arma 3's `-serverMod=` mechanism **cannot stream to connecting clients**.

Because the entire 5-PBO client+server mod is currently only **~1.35 MB total** (sub-second Steam Workshop download), forcing it into `-serverMod=` trades massive functionality loss, network security fragility, and double maintenance cost for negligible bandwidth savings — **unless** your specific goal is hosting public vanilla servers where random players cannot be asked to subscribe to *any* Workshop mod.

---

## 3. Subsystem-by-Subsystem Impact Matrix

| Subsystem | Standard `-mod=` (Current) | Server-Side Only (`-serverMod=`) | Exact Technical Limitation |
| :--- | :--- | :--- | :--- |
| **Core Logic (Dump / Collect / Transfer / Consolidate)** | Pre-compiled locally via `CfgFunctions` | **Works (with JIP code push)** | Server compiles `.sqf` strings on startup, broadcasts functions via `publicVariable` + `remoteExecCall` to JIP clients (`target = -2, jip = true`). **Major Caveat:** Blocked or kicked on any mission with restrictive `CfgRemoteExec` (`mode = 1`) or strict BattlEye `remoteexec.txt` / `publicvariable.txt` filters. |
| **Custom `.paa` Icons & 6 FPS Animations** | 21 crisp monochrome `_ca.paa` textures across 5 PBOs | **IMPOSSIBLE** | Arma 3 **cannot stream `.paa` textures** from `-serverMod=`. Attempting to display `\main\ui\...paa` triggers missing-texture popups on every client. Must drop all custom icons or fall back strictly to vanilla `\A3\ui_f\...` textures. |
| **Custom `.ogg` Audio (Mag Reload, Walking, Bullet Drop)** | `CfgSounds` + `playSoundUI` with instant `stopSound` | **IMPOSSIBLE** | Clients lack both the `.ogg` binary files and `CfgSounds` config entries. Custom audio will be completely silent or throw missing-sound errors. Must drop custom sounds or reuse generic vanilla Arma 3 sounds. |
| **Custom Progress Bar HUD (`RscTitleIvnProgressBar`)** | Smooth 60 FPS glassmorphic `RscTitles` HUD | **DEGRADED (Full Rewrite)** | `cutRsc ["RscTitleIvnProgressBar"]` fails because the class does not exist in client `configFile`. Must rewrite using procedural `ctrlCreate` directly onto `findDisplay 46` (no custom icons, fragile across display transitions/map/escape menu). |
| **MagRepack GUI (`RscDisplayAmmoRepack`) & Future Collection GUI (`CONCEPT-004`)** | Declarative `config.cpp` dialog via `createDialog` | **DEGRADED (Full Rewrite)** | `createDialog "RscDisplayAmmoRepack"` fails on clients! Must rebuild every control procedurally via `(findDisplay 46) createDisplay "RscDisplayEmpty"` + `ctrlCreate` for all ~20 controls, manually coding coordinates, fonts, colors, and colorsets in SQF. |
| **Localization (`stringtable.xml`)** | Native `localize "STR_ivn_..."` | **BROKEN** | Clients do not load the server's `stringtable.xml`; `localize` returns `""` (empty strings across all menus and chat). Must hardcode English strings in SQF or push a localization HashMap via `publicVariable`. |
| **CBA Settings Menu (`Addon Options`)** | Full Server / Mission / Client settings UI | **BROKEN FOR CLIENTS & LIVE UI** | **CRITICAL:** CBA settings register during `PreInit` (`XEH_preInit`) *before* mission start. A `-serverMod=` cannot run client `PreInit`. Result: **(1)** Players see **nothing** in `ESC -> Addon Options` (no client sound mutes, no HUD toggle); **(2)** Admins lose the CBA in-game GUI for toggling modules live! |
| **Server Settings Management** | CBA Server Settings (`cba_settings.sqf` + Live GUI) | **CONFIG FILE / CHAT ONLY** | Server admins must configure variables externally via a server-side file (e.g., `userconfig\InventoryDumper\settings.sqf` or `serverProfileNamespace`), mission `initServer.sqf` overrides, or custom admin chat/Zeus commands (`#ivn_config`), then broadcast updated globals via `publicVariable`. |
| **CBA Keybinds (`Configure Addons`)** | Native `CBA_fnc_addKeybind` | **CONDITIONAL / DEGRADED** | Only works if clients ALREADY load `@CBA_A3` (and even then, post-init registration has quirks). Without client CBA, hotkeys require raw `displayAddEventHandler ["KeyDown"]` + hardcoded or custom-UI key codes. |
| **ACE3 Interaction Menus** | Automatic ACE context menus | **CONDITIONAL** | Only works if clients load `@ace` AND server remotely executes `ace_interact_menu_fnc_createAction` + `addActionToClass` on every JIP client. Vanilla scroll menu (`addAction`) works cleanly via JIP push without ACE/CBA. |
| **Future Empty Magazines (`CONCEPT-005`)** | Physical weighted items (`CfgWeapons`) | **NO PHYSICAL ITEMS** | Physical `ivn_ammo_empty_*` items require `config.cpp` on clients. Server-side only mode would be restricted strictly to virtual ledger tracking (Approach A only). |
| **Singleplayer / Eden / Listen Server** | Plug-and-play | **BROKEN / CONFUSING** | Casual Steam Workshop subscribers loading `-serverMod=` or expecting SP/coop support won't get normal client mod behavior unless maintained as a separate Workshop item. |

---

## 4. Security & Anti-Cheat Considerations (Brea)

Pushing executable client code from a `-serverMod=` requires using the **"Server-to-Client Code Injection" pattern** (compiling functions into strings/code, broadcasting via `publicVariable`, and invoking `remoteExec` on `-2` with JIP):
1. **`CfgRemoteExec` Collisions:** Many popular community missions (Antistasi, Liberation, Invade & Annex, Wasteland, Epoch/Exile, KOTH) set `CfgRemoteExec >> Functions >> mode = 1` (strict whitelist). Unless the mission maker manually whitelists our bootstrap function in `description.ext`, the server-side mod will **silently fail to initialize on all clients**.
2. **BattlEye Filter Kicks:** Servers running default or hardened BattlEye `publicvariable.txt` / `remoteexec.txt` scripts will auto-kick players for `"Script Restriction"` or `"RemoteExec Restriction"` when the server broadcasts SQF functions to clients.
3. **Network JIP Overhead:** Every joining player receives the full SQF source payload over the network during JIP initialization (typically 30–60 KB — small, but adds to JIP queue contention on high-population servers).

---

## 5. Recommended Deployment Architecture (No Yes-Man Options)

Instead of crippling the flagship mod to squeeze into `-serverMod=`, three clean strategic options exist:

### Option 1: Keep Flagship `@InventoryDumper` as Standard Client+Server `-mod=` (RECOMMENDED PRIMARY)
* **Total Footprint:** Only **~1.35 MB** (all 5 signed PBOs + icons + animations + sounds).
* **Full Feature Parity:** Custom HUDs, 6 FPS icons, custom audio, ACE3, CBA Settings (Server/Mission/Client), Keybinds, Localization, `CONCEPT-004` Collection GUI, `CONCEPT-005` Physical Empty Shells.
* **Best For:** Unit/clan modpacks, Antistasi/Liberation/Zeus servers, Steam Workshop users, SP & Hosted Coop.

### Option 2: Separate Mission-Embedded Template & Patcher (GitHub Releases) — APPROVED "ZERO CLIENT MODS" SOLUTION!
* **Key Arma 3 Engine Advantage:** Unlike `-serverMod=`, **everything packed inside a Mission `.pbo` IS automatically downloaded by every connecting client!**
* **Packaging Plan (`v2.2.0` — Separate from `@InventoryDumper` to Keep Steam Mod Lean):**
  - Keep `mission_template\` **separate** from `@InventoryDumper\` (do NOT bloat the Steam Workshop mod!). Distribute `InventoryDumper_MissionTemplate_vX.Y.Z.zip` + `payload_manifest.json` + `README_MANUAL_INSTALL.md` via GitHub Releases (`MichaelJmad/Arma3-InventoryDumper`), generated automatically via `Scripts/pack_invd.py --export-mission-template`, alongside the standalone `InventoryDumper_MissionPatcher` GUI/CLI (`tools/mission_patcher/`). Link to GitHub from Steam Workshop for both automated patching and manual drop-in setup.
* **What You Keep (100% Parity with Client Mod):**
  - All 5 core subsystems (`Dump`, `Collect`, `Transfer`, `Ammo Repack`, `Consolidate`).
  - All **21 custom `.paa` icons** and **6 FPS progress bar animations** (referenced via mission-relative paths `invd\ui\...`).
  - All **3 custom `.ogg` sounds** (`Bullet-MagReload.ogg`, `Gravel-walking.ogg`, `bullet-drop.ogg`) defined in `description.ext >> CfgSounds`.
  - Full **`RscDisplayAmmoRepack`** dialog and **`RscTitleIvnProgressBar`** HUD (`description.ext >> #include "invd\ui\dialogs.hpp"`).
  - Full **`stringtable.xml`** localization (Arma 3 natively reads mission-root `stringtable.xml`).
  - Zero `CfgRemoteExec` collisions and zero BattlEye script-push kicks!
* **Minor Differences vs Client Mod (`-mod=`):**
  1. **Settings Management Without Client CBA:** If clients do NOT load `@CBA_A3`, `ESC -> Addon Options` is unavailable; instead, server admins configure all settings via **`invd\config_settings.sqf`** and optional **Mission Lobby `Params`** in `description.ext`. (If clients DO run `@CBA_A3`, CBA mission settings work automatically too!)
  2. **Mission Download Footprint:** Adds ~1.35 MB to the mission `.pbo` (one-time ~1–2s download per mission update).
  3. **Config-Level Patches (`CONCEPT-005` `deleteIfEmpty = 0`):** Mission `description.ext` cannot modify `CfgMagazines`; therefore, native `deleteIfEmpty = 0` empty-magazine retention remains exclusive to the `-mod=` client+server package (mission template runs standard repack mode).
* **Installation Workflow for Server Admins:**
  1. Copy the `invd\` folder into the mission directory (next to `mission.sqm`).
  2. Add 3 `#include` lines to `description.ext` (`CfgFunctions`, `CfgSounds`, `RscTitles`/Dialogs) and 1 `execVM` line in `init.sqf`.
  3. Adjust toggles/multipliers in `invd\config_settings.sqf`, pack mission `.pbo`, and host on any vanilla server — clients connect with **zero mods required**.

### Option 3: Dedicated `@InventoryDumper_ServerLite` (`-serverMod=`) — For Pure Vanilla Public Servers Only
* **Only pursue if specifically targeting public vanilla servers where neither mods nor mission edits are allowed.**
* **Scope:** Stripped core logistics ONLY (`Dump`, `Collect`, `Transfer`, `Quick Consolidate`).
* **UI/Audio:** Vanilla scroll menu (`addAction`), procedural `ctrlCreate` text progress bar, vanilla Arma 3 icons & sounds, inline English strings.
* **Settings:** Managed via `userconfig\InventoryDumper\server_settings.sqf` + server-admin chat commands, broadcast to JIP clients via `publicVariable`.
* **Requirement:** Server admin must ensure mission `CfgRemoteExec` allows `BIS_fnc_call` (or `mode = 2`) and BattlEye exceptions are configured.
