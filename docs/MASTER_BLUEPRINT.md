# MASTER BLUEPRINT: Inventory Dumper: Logistics Edition

> **Status:** RELEASED / ACTIVE (`v2.1.0`, Build 1)  
> **Project Code:** INVD  
> **Authoritative Version:** `projects/InventoryDumper/docs/INVD-VERSION.json` (`v2.1.0`, Build 1)  
> **Lead Architect:** Commander April (WPS v12.0)  
> **Framework:** Decoupled Multi-PBO Modular Architecture  

---

## 1. Executive Summary
* **Project Name:** Inventory Dumper: Logistics Edition
* **Authors:** MichaelJMAD
* **Platform:** Arma 3 Addon (Multi-PBO / Workshop)
* **Core Objective:** Complete battlefield logistics suite featuring ground cargo dumping, area loot collection, point-to-point container transfer, and tactical magazine logistics. Integrates full ACE3 interaction menus, context-sensitive vanilla scroll menus, unassigned configurable CBA keybinds, dynamic content-scaled timers, universal container lock protection, 3D world markers, and zero-patch weapon mod compatibility.

---

## 2. Multi-PBO Technical Architecture & Component Tree

```
projects/InventoryDumper/addons/
├── main/                               # Component: main.pbo
│   ├── $PBOPREFIX$                     # prefix = "main"
│   ├── config.cpp                      # CfgPatches, CfgFunctions, XEH pre/postInit
│   ├── script_component.hpp            # Component & macro definitions (PREFIX ivn_dumper)
│   ├── stringtable.xml                 # Multi-language localization dictionary
│   ├── XEH_preInit.sqf                 # CBA Settings definition across all modules & Keybinds
│   ├── XEH_postInit.sqf                # ACE action binding, player event handlers & watchdog
│   └── functions/
│       ├── fn_isLocked.sqf             # Universal lock evaluator (Vanilla + ACE + Antistasi)
│       ├── fn_isScrollVisible.sqf      # Scroll menu visibility gate based on interaction mode
│       ├── fn_isAceVisible.sqf         # ACE interaction menu visibility gate
│       ├── fn_progressBar.sqf          # Universal progress bar dispatcher (ACE3 / CBA fallback)
│       ├── fn_calculateDuration.sqf    # Dynamic duration calculator for dump, collect, transfer
│       ├── fn_collectCargo.sqf         # Recursive container cargo extractor & attachment stripper
│       ├── fn_getFilterDefinitions.sqf # Decoupled cargo filter taxonomy registry
│       ├── fn_setupAceActions.sqf      # Dynamic ACE3 menu injector for units, vehicles, boxes
│       └── fn_setupPlayerActions.sqf   # Vanilla scroll action injector with aviation palette
├── dump/                               # Component: dump.pbo
│   ├── $PBOPREFIX$                     # prefix = "dump"
│   ├── config.cpp                      # CfgPatches (requires main), CfgFunctions
│   ├── script_component.hpp            # Component macros
│   └── functions/
│       ├── fn_canDump.sqf              # Pure validator for dump target validity & liveness
│       ├── fn_dump.sqf                 # High-level dump action orchestrator
│       ├── fn_processDump.sqf          # Ground holder creation & recursive unpacking
│       └── fn_spawnItems.sqf           # Consolidates & spawns arrays into GroundWeaponHolders
├── collect/                            # Component: collect.pbo
│   ├── $PBOPREFIX$                     # prefix = "collect"
│   ├── config.cpp                      # CfgPatches (requires main), CfgFunctions
│   ├── script_component.hpp            # Component macros
│   └── functions/
│       ├── fn_canCollect.sqf           # Pure validator for collection targets
│       ├── fn_collect.sqf              # High-level collection orchestrator
│       └── fn_processCollect.sqf       # Radius sweep enforcing capacity limits & garbage cleanup
├── transfer/                           # Component: transfer.pbo
│   ├── $PBOPREFIX$                     # prefix = "transfer"
│   ├── config.cpp                      # CfgPatches (requires main), CfgFunctions
│   ├── script_component.hpp            # Component macros
│   └── functions/
│       ├── fn_canTransfer.sqf          # Pure validator for transfer containers
│       ├── fn_transferWalk.sqf         # System A: Walk-to-Deposit with 3D marker & tether HUD
│       ├── fn_transferRadius.sqf       # System B: Proximity Radius direct container transfer
│       └── fn_processTransfer.sqf      # Atomic container-to-container cargo mover
└── ammo/                               # Component: ammo.pbo (Standalone Compatible)
    ├── $PBOPREFIX$                     # prefix = "ammo"
    ├── config.cpp                      # CfgPatches (requires main), CfgFunctions, RscDisplayAmmoRepack
    ├── script_component.hpp            # Component macros
    └── functions/
        ├── fn_areCalibersCompatible.sqf# Zero-patch caliber resolver (compatibleMagazines + CfgAmmo)
        ├── fn_getCarriedMagazines.sqf  # Carried weapon magazine query across CfgMagazineWells
        ├── fn_getSourceAmmo.sqf        # Scans inventory + proximity crate/vehicle within 2m
        ├── fn_checkBenchStance.sqf     # Stance evaluator: Bench (Crouch/Prone/Crate) vs Combat
        ├── fn_openAmmoRepackGUI.sqf    # Dialog controller with dynamic Bench Mode disclaimer
        ├── fn_repackMagazines.sqf      # Incremental round-by-round transaction engine
        └── fn_consolidateMagazines.sqf # One-click like-for-like combat magazine consolidation
```

---

## 3. High-Contrast Aviation Visual Palette
In `fn_setupPlayerActions.sqf`:
* **Dump Cargo:** `<t color='#FFBF00'>` (Tactical Amber)
* **Collect Nearby Cargo:** `<t color='#FF8C00'>` (Signal Orange)
* **Transfer Cargo:** `<t color='#FF6600'>` (Safety Tangerine)
* **Ammo Logistics:** `<t color='#3498DB'>` (Logistics Blue)
* **Cancel Tag:** `<t color='#A0A0A0'>` (Muted Slate)

---

## 4. Transfer Engine Telemetry & World Markers
* **System A (Walk-to-Deposit):**
  - Ephemeral 60s ticket with dynamic leash boundary (5m to 50m).
  - `Draw3D` renders a tactical box glyph and distance readout above the source container.
  - On-screen telemetry widget displays 3-stage color transition:
    - Safe Zone ($< 70\%$): `#2ECC71` Clean Green
    - Caution Zone ($70\% - 89\%$): `#F39C12` Warning Amber
    - Critical Zone ($\ge 90\%$): `#E74C3C` Pulsing Red
* **System B (Proximity Radius Transfer):**
  - Instant area transfer from source container to all valid, unlocked containers within radius.

---

## 5. Ammo & Magazine Logistics & Transaction Shield
* **Strict Round Conservation:** $\sum \text{Output} + \text{Remainder} = \text{Input}$. Zero free ammo.
* **Incremental Transaction Shield:** Mid-progress abort commits completed magazines and preserves exact remaining rounds in source belt (e.g. 49 rounds remaining in 100-round belt).
* **Tactical Stance Profiles:**
  - *Bench Mode:* Crouching, Prone, or within 2m of a crate/vehicle. 100% round retention guaranteed.
  - *Combat Mode:* Standing on foot. Runs 2x faster with a 3% fumble roll (drops 1 round on ground).
* **Universal Zero-Patch Resolution:** Dynamic ballistic matching across vanilla, RHS, CUP, NIArsenal, and 3CB.
