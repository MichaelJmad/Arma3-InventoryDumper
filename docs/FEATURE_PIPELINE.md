# FEATURE PIPELINE: Inventory Dumper: Logistics Edition

> **Status:** ACTIVE  
> **Project Code:** INVD  
> **Tracker:** Vee (Archivist)  
> **Active Milestone:** v2.1.0 Build 9 (RELEASED & VERIFIED) -> v2.2.0 Planning  

---

## 0. Completed Hotfix Queue (Milestone: v2.1.0 Build 9 — 2026-12-03)
*Full forensic audit recorded in [AUDIT_REPORT_2026-12-03.md](file:///K:/Projects/Arma/projects/InventoryDumper/docs/AUDIT_REPORT_2026-12-03.md); shipped under `DEC-INVD-027`.*

* [x] **BUG-INVD-027 (Collect Capacity Accuracy, 80-Body Skip & Partial Corpse Data Loss):**
  - Fixed `nearEntities` excluding dead bodies (`allDeadMen` sweep), eliminated `_fnc_getItemMass` drift inflation & `maximumLoad` vs `maxLoad` priority inversion via shared `fn_getContainerCapacity` (with `setMaxLoad` UI bar sync) + `fn_getItemMass`, replaced `_destFull = true` first-miss abort with best-fit sweep across `collect` and `transfer`, fixed false `"Container capacity reached"` on 0 collected, passed `_sources` into `fn_calculateDuration`, added MP-safe `fn_stripUnit`, and fixed partial corpse refund (`GroundWeaponHolder` remainder drop).
* [x] **BUG-INVD-028 (MagRepack Target Pollution — AT Missiles, Vehicle Minigun Belts & Non-Override Flood):**
  - Added `fn_isRepackableMag` + cached infantry-firearm (`type in [1, 2]`) Override allowlist blocking `VehicleMagazine` minigun belts and AT rockets/missiles/grenades across `fn_getSourceAmmo`, `fn_getCarriedMagazines`, and Override mode; tightened `fn_areCalibersCompatible` `CfgAmmo` `isKindOf` base-class guard; restricted non-override mode to native weapon `magazines[]` + carried/loaded mags.
* [x] **UX-INVD-029 (MagRepack Target List Source-Driven Sorting & Filtering):**
  - Re-sorts and filters Target list dynamically on source selection / pool toggle: hides non-matching calibers and prioritizes carried-weapon targets at the top.
* [x] **BUG-INVD-030 (MagRepack Showing Tracer Targets Without Tracer Ammo):**
  - Hides full-tracer target magazines in `ListTargetMags` when `strictTracerCheck` is enabled and no compatible tracer source exists in the selected source / active source pool.

---

## 1. Completed Overhaul Tasks (Milestone: v2.1.0 Builds 1–8)

* [x] **FEAT-INVD-009 (Brand & Terminology Migration):**
  - Rebranded workshop presence to "Inventory Dumper: Logistics Edition".
  - Migrated all UI strings, CBA settings, hints, and docs from "Vacuum" to "Collect" / "Collection".
* [x] **FEAT-INVD-010 (Context-Sensitive Action Matrix):**
  - Dynamic tokenized action titles distinguishing seated cabin ("Dump/Collect Vehicle Cargo"), external vehicle ("Dump/Collect Nearby Cargo to Vehicle"), storage crate ("Dump/Collect Nearby Cargo to Container"), and casualty ("Strip Casualty Equipment").
* [x] **FEAT-INVD-011 (Scroll Menu Color Harmony):**
  - Eliminated illegible cyan (`#00CED1`).
  - Implemented tactical high-visibility palette: Amber (`#FFBF00`), Dark Orange (`#FF8C00`), Tangerine (`#FF6600`), and Logistics Blue (`#3498DB`).
* [x] **FEAT-INVD-012 (Independent Master Toggles):**
  - Discrete CBA settings: `ivn_dumper_enableDump`, `ivn_dumper_enableCollect`, `ivn_dumper_enableTransferWalk`, `ivn_dumper_enableTransferRadius`, `ivn_dumper_enableCapacityOverride`, and `ivn_ammo_enableAmmoModule`.
* [x] **FEAT-INVD-013 (Dual-Engine Container Transfer System):**
  - **System A (Walk-to-Deposit):** Walk-to-tag source -> walk-to-deposit destination with 60s auto-expiry ticket, `Draw3D` world marker, and 3-stage color-shifting HUD tether telemetry widget.
  - **System B (Proximity Radius Transfer):** Direct area transfer to nearby containers within radius (5m-50m).
  - Scaled cumulative transfer duration based on item count/mass.
* [x] **FEAT-INVD-014 (Modular Cargo Filter Engine):**
  - Decoupled filter definitions externalized into a dedicated registry dictionary (`fn_getFilterDefinitions.sqf`).
  - Built-in presets: All Cargo, Ammunition & Magazines, Medical Supplies, Weapons & Attachments, Equipment & Gear.
* [x] **FEAT-INVD-015 (Cargo Consolidation Engine):**
  - Magazine repacking utility merging partially depleted magazines of identical classes inside containers.
  - Configurable scaling time per magazine and max duration cap.
* [x] **FEAT-INVD-016 (Container Capacity / Weight Limit Engine):**
  - Universal script-level capacity multiplier (`ivn_dumper_capacityMultiplier`, 1.0x-10.0x) supporting vanilla and all modded vehicles (RHS, CUP, 3CB).
* [x] **FEAT-INVD-017 (Styled Progress Bar HUD & Custom Icons):**
  - Upgraded fallback progress bar with structured HUD telemetry (`PuristaMedium` header, smooth Unicode block fill, and real-time percentage text).
* [x] **FEAT-INVD-018 (Documentation & Workshop Overhaul):**
  - Updated `CHANGENOTE.md`, `STEAM_DESCRIPTION.txt`, and `MASTER_BLUEPRINT.md` with complete breakdown of modular toggles, ACE integration, and logistics mechanics.
* [x] **FEAT-INVD-019 (Multi-PBO Modular Decomposition):**
  - Restructured `addons/` into decoupled PBO modules: `main.pbo`, `dump.pbo`, `collect.pbo`, `transfer.pbo`, and `ammo.pbo`.
  - Enables clean blast radius, per-module server administration, and frictionless standalone compilation for `@MagazineLogistics`.
* [x] **FEAT-INVD-020 (Ammo & Magazine Logistics Engine - CONCEPT-003):**
  - Belt-to-mag deconstruction, cross-platform magazine caliber conversion (AK-12 vs AKM, STANAG vs G36), container proximity sourcing within 2m, one-click like-for-like combat consolidation, and tactical packing modes (Prone/Crouch bench mode vs standing combat mode).
  - Lightweight glassmorphic GUI with strict bullet mass conservation formula.

---

## 2. Concept Pipeline & Future Version Roadmap

* [ ] **CONCEPT-001 (Battlefield Trash Disposal / Incinerator):**
  - Server cleanup utility for ground debris and destroyed wrecks. Detailed in `docs/concepts/CONCEPT-001_BATTLEFIELD_TRASH_DISPOSAL.md`.
* [ ] **CONCEPT-002 (Vehicle Quick-Restock / Loadout Replenisher):**
  - Automated loadout replenishment from vehicle trunk. Detailed in `docs/concepts/CONCEPT-002_VEHICLE_QUICK_RESTOCK.md`.
* [ ] **CONCEPT-004 (Interactive Collection Filter GUI — Target: `v2.2.0`):**
  - Glassmorphic pre-collection dialog showing live detected item counts per category (Weapons, Backpacks, Uniforms, Vests, Headgear, Ammo, Attachments, Medical, Misc) in radius with capacity forecast and `profileNamespace` presets. Detailed in `docs/concepts/CONCEPT-004_COLLECTION_FILTER_GUI.md`.
* [ ] **CONCEPT-005 (Native Empty Magazine Retention & Optional Mod Compat Switches — Target: `v2.3.0`):**
  - Leverage Arma 3 native `CfgMagazines >> CA_Magazine { deleteIfEmpty = 0; }` with CBA runtime toggle (`ivn_dumper_enableEmptyMags`), ordnance exclusion guard, and optional auto-skipping `skipWhenMissingDependencies = 1` compat PBOs for RHS/CUP/NIArms. When enabled, Repack targets physical empty/partial magazines only (sorting equipped-weapon mags to top and graying out missing ones). Detailed in `docs/concepts/CONCEPT-005_DYNAMIC_EMPTY_MAGAZINES.md`.
* [ ] **CONCEPT-006 (Advanced Repack GUI — Custom Ball & Tracer Belting — Target: `v2.3.0+`):**
  - Collapsible Advanced mode in `RscDisplayAmmoRepack` allowing custom `tracersEvery` (every X rounds) and `lastRoundsTracer` (last Y rounds) patterns on magazines/belts via `magazinesDetail` unique ID tracking + `FiredMan` projectile swap (`setShotParents`) with strict dual-pool round deduction. Detailed in `docs/concepts/CONCEPT-006_ADVANCED_CUSTOM_TRACER_PACKING.md`.
* [x] **ARCH-RND-001 (Mission-Embedded Zero-Mod Template & Server-Side Feasibility — SHIPPED):**
  - Kept `mission_template\` separate from `@InventoryDumper\` (preserving lean Steam mod size), distributed via GitHub Releases (`InventoryDumper_MissionTemplate_vX.Y.Z.zip` + `payload_manifest.json` + `docs/MANUAL_MISSION_INSTALL.md`) via `Scripts/pack_invd.py --export-mission-template` / `--package-template-zip`, preserving 100% of icons, animations, sounds, and GUIs with zero client mod downloads + in-game `fn_exportSettings.sqf` (`IDD 78550`). Detailed in `docs/concepts/ARCH-RND-001_SERVER_SIDE_ONLY_FEASIBILITY.md`.
* [x] **ARCH-PLAN-002 (Inventory Dumper Mission Patcher GUI & CLI — SHIPPED v1.0.0):**
  - Non-destructive 4-Step Guided Wizard (`InventoryDumper_MissionPatcher.exe` + CLI) supporting Antistasi variants (*Antistasi Ultimate*, *Antistasi Community*, *Antistasi Plus* via Option B bundled `MissionDescription\` default + Option A VFS prefix experimental fallback), standard mission `.pbo`/folders (*A3Wasteland*, *KP Liberation*, *Invade & Annex*, custom Eden scenarios), and generic multi-mission packs (`INVD-DIAG-112` warning). Includes Bohemia LZSS PBO codec, brace-aware `description.ext` splicer with 7 refusal gates, 42-code `INVD-DIAG-*` diagnostic engine, 44 passing pytest tests, live GitHub Releases payload auto-fetcher (`payload_updater.py`), and zero-jargon "Little Timmy" `README_MISSION_PATCHER.md` (crediting NutzMcKracken). Detailed in `docs/concepts/ARCH-PLAN-002_MISSION_PATCHER_BLUEPRINT.md`.

---

## 3. Completed Historical Milestones

### Milestone v2.0.0 Architecture Overhaul (COMPLETED - 2026-11-28)
* [x] **BUG-INVD-001 (Live Unit Dumping Vulnerability):** Fixed via `fn_canDump.sqf` `!alive` gate.
* [x] **FEAT-INVD-002 (Locked Container / Antistasi Interop):** Universal lock evaluator `fn_isLocked.sqf`.
* [x] **FEAT-INVD-003 (Interaction Matrix & Parity with Topax):** Full `ivn_dumper_interactionType` engine.
* [x] **FEAT-INVD-004 (Inventory Vacuum Engine):** Ground collection with capacity limits and garbage cleanup.
* [x] **FEAT-INVD-005 (Dynamic Scaled Timing & Interruption):** Scaled durations and movement/damage interruption.
* [x] **FEAT-INVD-006 (ACE3 Interaction Integration):** ACE actions for units, vehicles, and crates.
* [x] **FEAT-INVD-007 (CBA Keybinds):** Unassigned configurable keybinds.
* [x] **FEAT-INVD-008 (Stringtable Localization):** Multi-language string dictionary.

### Milestone v1.0.0 Baseline (COMPLETED - 2025-12-29)
* [x] **Recursive Unpacking Engine:** Unpacks containers, vests, and backpacks cleanly to ground holders.
* [x] **Attachment Stripping:** Strips weapon attachments during dump routines.
* [x] **Workspace Reorganization:** Isolated under `projects/InventoryDumper/`.
