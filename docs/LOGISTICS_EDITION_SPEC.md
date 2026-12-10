# SPECIFICATION: Inventory Dumper (Logistics Edition) - v2.1.0 Architecture Overhaul

> **Document:** Architecture & Feature Specification  
> **Project Code:** INVD  
> **Target Version:** `v2.1.0` (Milestone: Logistics Edition)  
> **Lead Architect:** Commander April (WPS v12.0)  
> **Status:** ARCHITECTURE SETTLED & VERIFIED  
> **Date:** 2026-11-29  

---

## 1. Executive Summary & Brand Identity

Per operational directives, **Inventory Dumper** evolves into **Inventory Dumper: Logistics Edition** (short name: *Inventory Dumper - Logi Edition*).

### Core Invariants:
1. **Title Preservation:** Retain `"Inventory Dumper"` as the recognized root title; append `": Logistics Edition"` across docs, manifests, and headers.
2. **Global Terminology Migration:** Deprecate `"Vacuum"` entirely. Universally adopt **"Collect" / "Collection"**.
3. **Multi-PBO Modular Decomposition (Parity with ACE3 / CBA):**
   * The mod is partitioned into discrete, independent `.pbo` components inside `addons/`:
     - `main.pbo`: Common framework, CBA settings, universal progress bar dispatcher, lock evaluator, localization.
     - `dump.pbo`: Ground item dumping engine.
     - `collect.pbo`: Area loot collection engine.
     - `transfer.pbo`: Container-to-container transfer engine (Walk-to-Deposit & Proximity Radius).
     - `ammo.pbo`: Tactical magazine management, belt deconstruction, and caliber conversion GUI.
   * Enables seamless standalone compilation of any sub-module (such as `@MagazineLogistics`) via `scripts/ArmaModBuilder.py`.
4. **Five Independent Master Subsystems (CBA Settings):**
   * **Dump Engine** (`ivn_dumper_enableDump`)
   * **Collect Engine** (`ivn_dumper_enableCollect`)
   * **Transfer Engine:**
     - System A: Walk-to-Deposit (`ivn_dumper_enableTransferWalk`)
     - System B: Proximity Radius Transfer (`ivn_dumper_enableTransferRadius`)
   * **Capacity / Weight Engine** (`ivn_dumper_enableCapacityOverride`)
   * **Ammo / Magazine Management Engine** (`ivn_ammo_enableAmmoModule`)
5. **Conditional ACE3 Isolation:** ACE3 actions and menus are strictly guarded by:
   ```sqf
   if (isClass (configFile >> "CfgPatches" >> "ace_main") && {isClass (configFile >> "CfgPatches" >> "ace_interact_menu")}) then { ... };
   ```
   If ACE3 is not loaded, the mod operates autonomously via scroll menu and CBA fallbacks.

---

## 2. Point-to-Point Logistics Transfer Engine

The Transfer Engine provides two distinct, independently toggleable workflows:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        TRANSFER ENGINE MATRIX                          │
├───────────────────────────────────┬────────────────────────────────────┤
│   SYSTEM A: Walk-to-Deposit       │   SYSTEM B: Proximity Radius       │
│   (Point-to-Point Tagging)        │   (Area Broadcast Transfer)        │
├───────────────────────────────────┼────────────────────────────────────┤
│ • Walk to Container A -> Tag      │ • Walk to Container A              │
│ • 3D World Marker draws over A    │ • Select "Transfer to Nearby"      │
│ • Dynamic HUD warning tracks leash│ • Dispatches directly into valid   │
│ • Walk to Container B -> Deposit  │   containers within radius (5-50m) │
│ • 60s auto-expiry ticket          │ • Instant or batched UI transfer   │
│ • Master Toggle: enableTransferWalk│ • Master Toggle: enableTransferRadius│
└───────────────────────────────────┴────────────────────────────────────┘
```

### A. System A: Walk-to-Deposit Mechanics
1. **Source Tagging:**
   * Action: `"Tag as Transfer Source"` (`STR_ivn_dumper_Action_TagSource`).
   * Generates an ephemeral ticket stored on player:
     `player setVariable [QGVAR(transferTicket), [_source, diag_tickTime, _maxLeashDist]];`
   * Spawns an explicit player action: `"<t color='#A0A0A0'>Cancel Transfer Tag</t>"`.
2. **Auto-Expiration & Distance Leash:**
   * The tag automatically clears if:
     - Elapsed time exceeds 60 seconds.
     - Player or Source moves beyond `ivn_dumper_transferRadius` (default: 25m, slider: 5m–50m).
     - Either container becomes locked, destroyed, or null.
3. **Dynamic 3D World-Space Marker (`Draw3D`):**
   * While a source container is tagged, a lightweight mission event handler (`Draw3D`) draws a contextual indicator over `_source`:
     - 3D Icon: Tactical logistics cargo glyph (`\A3\ui_f\data\map\markers\military\box_CA.paa` or custom mod icon).
     - 3D Text: `format ["Source: %1 (%2m)", _sourceDisplayName, round (player distance _source)]`.
     - Visible through obstacles up to the leash distance limit, then fades out.
4. **Active Tether HUD Warning Display:**
   * Renders a real-time tether telemetry widget on screen showing distance and status:
     $$\text{Distance Ratio } r = \frac{\text{Current Distance}}{\text{Max Leash Radius}}$$
   * **3-Stage Color-Coded Warning Palette:**
     * **Stage 1: Safe Zone ($r < 0.70$):**
       Color: `#2ECC71` (Clean Green) or `#FFFFFF` (White)  
       Text: `"Transfer Source Active: [NATO Ammo Box] | Tether: 12m / 35m"`
     * **Stage 2: Caution Zone ($0.70 \le r < 0.90$):**
       Color: `#F39C12` (Warning Amber)  
       Text: `"WARNING: Approaching leash boundary! Tether: 27m / 35m"`
     * **Stage 3: Critical Boundary Zone ($r \ge 0.90$):**
       Color: `#E74C3C` (Critical Red - Pulsing)  
       Text: `"ALERT: Exiting leash range will cancel transfer! Tether: 33m / 35m"`
   * If leash distance is exceeded, the tag terminates with an audio cue (`"hintCAD_failed"`) and toast: `"Transfer tag cancelled: Leash range exceeded."`

### B. System B: Proximity Radius Transfer
* Provides rapid bulk transfer from `_source` directly into other unlocked containers/vehicles in radius.
* Supports filtering (see Section 3) and capacity preservation.

---

## 3. Modular Filter Architecture (Selective Cargo Sweeps)

To ensure the filter taxonomy is completely decoupled and easily extensible without modifying core collection loops:

### Data Architecture:
* Filters are externalized into a dedicated registry array/config (`CfgCargoFilters` or a pure SQF definition dictionary `fn_getFilterDefinitions.sqf`).
* Each filter entry contains:
  ```sqf
  [
      "ammo",                                       // Unique Filter ID
      localize "STR_ivn_dumper_Filter_Ammo",        // UI Display Name
      "\A3\ui_f\data\gui\Rsc\RscDisplayArsenal\itemacc_ca.paa", // Icon
      {                                             // Evaluation Code (Pure Function)
          params ["_itemClass"];
          (_itemClass isKindOf ["CA_Magazine", configFile >> "CfgMagazines"]) ||
          {_itemClass isKindOf ["Default", configFile >> "CfgAmmo"]}
      }
  ]
  ```
* **Standard Built-in Filter Presets:**
  1. **All Cargo:** Full sweeps (default).
  2. **Ammunition & Magazines:** Primary/secondary mags, launcher rockets, grenades, explosive charges.
  3. **Medical Supplies:** FirstAidKits, Medikits, ACE medical consumables (bandages, morphine, tourniquets, blood bags).
  4. **Weapons & Attachments:** Primary weapons, handguns, launchers, optics, suppressors, bipods.
  5. **Equipment & Gear:** Vests, uniforms, backpacks, headgear, NVGs, binoculars.
* Adding community items (e.g. specialized medical mods, survival gear) is accomplished simply by appending a condition to the external filter definition.

---

## 4. Cargo Consolidation Engine (Magazine Repacking)

Arma 3 handles inventory sorting by internal engine types. However, loose, partial magazines severely fragment container storage.

### Mechanics:
* Context Action: `"Consolidate Container Magazines"` (`STR_ivn_dumper_Action_Consolidate`).
* Queries `magazinesAmmoCargo _container`.
* Identifies partial magazines of the same class (e.g., three 30-round STANAG magazines with 12, 18, and 10 rounds = 40 rounds total).
* Combines them into one full 30-round magazine and one 10-round magazine, freeing up container slots.
* **Timing & Scaling:**
  - Base time: `1.0s`.
  - Scaled time: `+0.2s` per consolidated magazine (configurable slider).
  - Max duration cap: Configurable slider (default: `15.0s`).

---

## 5. Container Weight & Capacity Limits: Comprehensive Engine Analysis

### The Technical Reality:
Arma 3's cargo capacity is governed by the `maximumLoad` property compiled into `CfgVehicles`. There is **no runtime SQF command** (`setContainerMaxLoad`) to modify an existing object's capacity.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                 WEIGHT OVERRIDE METHODOLOGY TRADE-OFF MATRIX                │
├───────────────────────────────┬─────────────────────────────────────────────┤
│ METHOD 1: Config Patch        │ METHOD 2: Script Multiplier                 │
│ (CfgVehicles maximumLoad)     │ (Custom Engine canAdd Bypass)               │
├───────────────────────────────┼─────────────────────────────────────────────┤
│ • Modifies compiled C++ class │ • Keeps vanilla configs untouched           │
│ • Native inventory UI displays│ • Script calculates:                        │
│   correct expanded load bar   │   EffectiveMax = maxLoad * Multiplier       │
│ • Players can drag-and-drop   │ • Works dynamically on ANY vehicle or mod   │
│   items manually without error│   (vanilla, RHS, CUP, 3CB) without patches  │
│ • Cannot be changed on the fly│ • Configurable via live CBA slider (1x-10x) │
│   during mission via slider   │ • Trade-off: Vanilla GUI shows red overflow │
│ • Inherits ONLY to children   │   and blocks manual drag-and-drop once stock│
│   that DO NOT define own load │   limits are exceeded                       │
└───────────────────────────────┴─────────────────────────────────────────────┘
```

### How Config Inheritance Treats Modded Vehicles (RHS, CUP, 3CB):
1. **Inheritance Rule:** If an addon truck inherits from vanilla `Truck_F` and *does not define* `maximumLoad`, patching `Truck_F` increases the mod truck.
2. **The Hard Reality:** Major mod suites (RHS USAF/AFRF, CUP Vehicles, 3CB BAF) **explicitly define `maximumLoad` inside their own child classes** (e.g. `class rhsusf_M977A4_usarmy_wd : Truck_F { maximumLoad = 4000; };`).
3. **Consequence:** Modifying vanilla `Truck_F` in `config.cpp` will **NOT** affect RHS or CUP trucks unless our mod explicitly declares `requiredAddons[] = {"rhsusf_c_vehicles", ...}` and overrides their classes individually.
4. **Mission Load vs Runtime:** Config patches can only load when the game starts up; they cannot be changed dynamically mid-mission.

### The Recommended Resilient Architecture:
* **Primary System:** Deploy the **Script-Level Capacity Multiplier** (`ivn_dumper_capacityMultiplier`, default `2.0x`, slider `1.0x`–`10.0x`).
  - Allows *Inventory Dumper: Logistics Edition* actions (Collect, Dump, Transfer) to pack vehicles and containers up to the enhanced capacity limit regardless of whether the vehicle is vanilla, RHS, CUP, or custom.
* **Secondary System (Optional Static Config Enhancer):** Include an optional baseline config patch boosting vanilla trucks (HEMTTs, Tempests, Zamaks) and cargo nets to realistic military freight values (12,000–20,000) for players running pure vanilla missions who want the visual inventory bar to match.

---

## 6. UI Systems: High-Visibility Scroll Palette & RscTitles HUD

### A. Scroll Menu Color Scheme:
Replaces `#00CED1` (cyan) with high-contrast tactical amber/orange:
* **Dump Actions:** `<t color='#FFBF00'>` (Tactical Amber / Gold)
* **Collect Actions:** `<t color='#FF8C00'>` (Signal Orange)
* **Transfer Actions:** `<t color='#FF6600'>` (Safety Tangerine)
* **Consolidate Actions:** `<t color='#3498DB'>` (Logistics Blue)
* **Cancel / Status:** `<t color='#A0A0A0'>` (Muted Slate)

### B. Bespoke RscTitles Progress Bar HUD:
Replaces raw ASCII text `titleText` with `ivn_dumper_progressBarHUD`:
* Semi-transparent glassmorphic container: `rgba(15, 20, 25, 0.85)`.
* Smooth animated progress fill matching the active action's accent color.
* Centered localized title with real-time percentage text (`XX%`).
* 32x32 `.paa` category icons (Cargo Box, Vehicle, Ammo Crate).

---

## 7. Archived Concept Ledger

The following proposals have been archived into `docs/concepts/` for future evaluation:
* [CONCEPT-001: Battlefield Trash Disposal / Incinerator](file:///K:/Projects/Arma/projects/InventoryDumper/docs/concepts/CONCEPT-001_BATTLEFIELD_TRASH_DISPOSAL.md)
* [CONCEPT-002: Vehicle Quick-Restock / Loadout Replenisher](file:///K:/Projects/Arma/projects/InventoryDumper/docs/concepts/CONCEPT-002_VEHICLE_QUICK_RESTOCK.md)
