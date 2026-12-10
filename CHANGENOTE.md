# INVENTORY DUMPER: LOGISTICS EDITION — CHANGE NOTES: v2.1.0 (Build 9)

**Release Title:** Logistics Edition — Battlefield Logistics, Audio/HUD & MagRepack Polish  
**Release Date:** December 10, 2026  
**Target Platform:** Arma 3 (v2.12+, 64-bit, SP / MP / Dedicated Servers)  
**Core Dependencies:** CBA_A3 (v3.15+)  
**Optional Dependencies:** ACE3 (v3.21.3+)  
**Author / Maintainer:** MichaelJMAD  
**GitHub Repository:** https://github.com/MichaelJmad/Arma3-InventoryDumper  
**Steam Workshop:** https://steamcommunity.com/sharedfiles/filedetails/?id=3630690023

---

## 1. Executive Summary

**Inventory Dumper v2.1.0 (Build 9)** upgrades the mod into **Inventory Dumper: Logistics Edition** — a modular 5-PBO battlefield logistics suite combining smart ground dumping, accurate dead-body & area loot collection, dual-engine container transfers, tactical magazine repacking & belt deconstruction, a custom glassmorphic 6 FPS animated HUD, and royalty-free logistics audio with client-side mute controls.

---

## 2. Highlights & Cumulative Changes (Builds 1–9)

### Multi-PBO Modular Architecture
* Decomposed into 5 independently signed PBOs inside `@InventoryDumper/addons/`: `main.pbo`, `dump.pbo`, `collect.pbo`, `transfer.pbo`, and `ammo.pbo`.
* All 21 custom monochrome `.paa` icons (5 hero icons + 16 animation frames) and 3 `.ogg` audio files are isolated inside their owning feature PBOs with safe fallback resolution.

### Dead-Body Collection, Live Capacity Engine & Zero-Loss Corpse Handling (Build 9)
* **Reliable Casualty Sweeps:** Replaced `nearEntities` (which excludes dead units in Arma 3) with `allDeadMen` scanning so dead bodies are consistently collected across SP, MP, and Dedicated Servers.
* **MP-Safe Casualty Stripping (`fn_stripUnit`):** Properly routes corpse stripping to the owning machine (Dedicated Server / Headless Client) so AI bodies strip cleanly in multiplayer.
* **Zero-Loss Partial Corpse Refund:** If a destination container reaches capacity halfway through a corpse, uncollected gear is placed safely in a `GroundWeaponHolder` at the body's feet instead of being lost.
* **Live Capacity Sync & Best-Fit Packing:** Shared `fn_getContainerCapacity` and `fn_getItemMass` synchronize Arma's UI cargo bar (`setMaxLoad`) with `ivn_dumper_capacityMultiplier` and continue sweeping smaller items that still fit instead of aborting on the first oversized item.

### Ammo & Magazine Logistics Engine (`ammo.pbo`)
* **Belt-to-Mag Deconstruction & Cross-Platform Conversion:** Convert LMG belts or looted enemy magazines into carried rifle/sidearm magazines across vanilla and modded weapons (RHS, CUP, 3CB, NIArms) with zero compatibility patches.
* **Infantry Allowlist & Dynamic Target Filtering (Build 9):** Blocks `VehicleMagazine` minigun belts, AT rockets/missiles, and single-use grenades from repack lists; hides non-matching calibers dynamically on source selection; sorts carried-weapon targets to the top; and hides full-tracer targets when `ivn_dumper_strictTracerCheck` is enabled without a compatible tracer source.
* **Precision Tracer Detection:** Properly distinguishes dedicated full-tracer magazines (`tracersEvery == 1`) from standard mixed combat belts (`tracersEvery == 3` or `4`) and reload-warning ball mags.
* **Field Armory Sourcing (2m), Quick Consolidate, Search & Override:** Repack directly from nearby crates/vehicles, pool all compatible sources, search targets in real time, and consolidate partial magazines in one click.
* **Bench vs. Combat Stances & Round Conservation:** Bench Mode (crouched, prone, or near a container) guarantees 100% round retention; Combat Mode (standing on foot) runs 2x faster with a 3% fumble chance. Interruption always preserves exact remaining rounds.

### Dual-Engine Container Transfers (`transfer.pbo`)
* **Walk-to-Deposit:** Tag a source container -> walk to destination with a 3D world-space icon and 3-stage color-coded leash telemetry HUD (Safe Green / Caution Amber / Critical Red) -> deposit cargo atomically.
* **Proximity Radius Transfer:** Direct bulk transfer to all valid unlocked containers within radius.

### Tactical Glassmorphic HUD, 6 FPS Animated Icons & Audio
* **Custom Progress Bar HUD (`RscTitleIvnProgressBar`):** Glassmorphic non-modal progress bar with live percentage/remaining time, 6 FPS animated per-module icons, clean ESC cancel consumption, and client-side toggle (`ivn_dumper_useCustomProgressBar`) to fall back to ACE3's default bar.
* **Modular Audio Engine:** Plays magazine loading audio (`Bullet-MagReload.ogg`), Combat Mode fumble audio (`bullet-drop.ogg`), and cargo transfer walking audio (`Gravel-walking.ogg`) with immediate synchronous termination on completion or cancellation and independent client-side mute toggles.

---

## 3. Complete Settings Reference (27 CBA Settings + 5 Keybinds)

Full per-setting descriptions for all 27 settings (`24` Server/Mission Global + `3` Client Preferences) and 5 unassigned CBA keybindings are documented in [README.md](README.md) and the Steam Workshop description.

---

## 4. Credits & Acknowledgments

* **Author:** MichaelJMAD
* **Contributors:** Captain Mike (`CPTMike197`)
* **Community Credit:** Special thanks to **NutzMcKracken** for inspiring the zero-client-mod server workflow and optional server-key sideloading approach.
* **Audio Credits:** Magazine reload (`Bullet-MagReload.ogg`) and gravel walking (`Gravel-walking.ogg`) sound effects provided royalty-free via Freesound.com; bullet drop (`bullet-drop.ogg`) sound effect provided royalty-free via BigSoundBank.com.
