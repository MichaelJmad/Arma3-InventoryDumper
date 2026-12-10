# SPECIFICATION & CONCEPT: Ammo & Magazine Logistics Module

> **Document Code:** CONCEPT-003  
> **Working Title:** Ammo & Magazine Management (AMM / Magazine Logistics)  
> **Deployment Architecture:** Multi-PBO Decoupled Layout (`addons/ammo/` -> `ammo.pbo` / Standalone `@MagazineLogistics`)  
> **Lead Architect:** Commander April (WPS v12.0)  
> **Status:** APPROVED CONCEPT & ARCHITECTURAL BLUEPRINT  
> **Date:** 2026-11-29  

---

## 1. Executive Summary & Approved Scope

The **Ammo & Magazine Management Module** is a tactical ammunition repack, belt deconstruction, and caliber cross-loading suite designed to eliminate fragmented magazine clutter and enable dynamic field ammunition logistics.

### Core Approved Mission Pillars:
1. **Strict Ammo Conservation Invariant (Zero Free Ammo):**
   - The ammo ledger is strictly conserved:
     $$\sum \text{Rounds}_{\text{Output}} + \text{Rounds}_{\text{Remainder}} = \sum \text{Rounds}_{\text{Input}}$$
   - At no point are extra rounds generated or rounds deleted. If an action is cancelled, unprocessed rounds are refunded to the source container or player inventory.
2. **Multi-PBO Component Isolation:**
   - Lives in its own isolated PBO (`ammo.pbo`). Can be included in `@InventoryDumper` or packaged standalone as `@MagazineLogistics`.
3. **Cross-Platform Magazine Conversion:**
   - Allows pulling bullets out of magazines from different weapon families of the same caliber (e.g., 7.62x39 AKM / Type 56 mags -> AK-12 mags; 5.56 G36 mags -> STANAG mags; 9mm SMG mags -> handgun mags) and re-packing them into magazines for carried weapons.
4. **Belt-to-Mag Deconstruction & Proximity Sourcing:**
   - Unpack 100/150/200-round vehicle/LMG belts into rifle magazines.
   - Repack directly from crates or vehicles within a configurable radius (default: 2.0m) without carrying heavy ammunition cans in inventory.
5. **Lightweight Custom GUI (`ivn_ammo_gui`):**
   - Clean, glassmorphic repack dialog with Source Selector, Target Magazine Cards, Quantity Stepper, and Real-Time Ammo Budget readout.

---

## 2. Multi-PBO Architecture Blueprint

In accordance with our extreme modularity standards (parity with ACE3/CBA), the project will transition into a decoupled multi-PBO layout:

```
projects/InventoryDumper/addons/
├── main/                   # main.pbo: Core macros, CBA settings, XEH pre/postInit,
│                           # universal fn_progressBar dispatcher, fn_isLocked, stringtable.xml
├── dump/                   # dump.pbo: Ground item dumping engine (fn_dump, fn_processDump)
├── collect/                # collect.pbo: Rebranded collection engine (fn_collect, fn_processCollect)
├── transfer/               # transfer.pbo: Container-to-container transfer (Walk-to-Deposit & Proximity Radius)
└── ammo/                   # ammo.pbo: Magazine repacking, belt deconstruction, caliber conversion & GUI
```

### Strategic Benefits:
* **Standalone Release:** `ammo.pbo` can be compiled into a standalone `@MagazineLogistics` package alongside a lightweight `main.pbo` with zero refactoring.
* **Blast Radius Immunity:** Modifications to ammo repack or GUI cannot break dump or collection logic.
* **Build System Readiness:** `scripts/ArmaModBuilder.py` natively scans `addons/` subdirectories and compiles/signs each `.pbo` independently.
* **Admin Modularity:** Server hosts can disable specific features simply by omitting that PBO from `@InventoryDumper/addons/`.

---

## 3. Approved Feature Inventory & Technical Directives

### [APPROVED] Feature 1: Caliber Cross-Loading & Belt Deconstruction (Belt-to-Mag / Mag-to-Belt)
* **Status:** APPROVED
* **Mechanics:** 
  - Converts high-capacity belts or drum magazines into standard magazines compatible with carried weapons (and vice-versa).
  - Explicit UI disclaimer: *Empty magazine models are instantiated for conversion*.
  - Strict round accounting: 100-round belt $\rightarrow$ three 30-round STANAG mags + 10 rounds remaining in original belt.

### [APPROVED] Feature 1b: Cross-Platform Magazine Conversion (Different Guns, Same Caliber)
* **Status:** APPROVED
* **Mechanics:**
  - Solves the looted enemy ammo dilemma: If player carries an AK-12 (uses `30Rnd_762x39_AK12_Mag_F`), but loots an AKM (`30Rnd_762x39_Mag_F`), the player can strip the 7.62x39mm rounds from the AKM mag and repack them into an AK-12 mag.
  - Also works across 5.56mm (G36 vs STANAG vs AUG) and 9mm (Pistol vs SMG).

### [APPROVED] Feature 2: Container Proximity Sourcing ("Field Armory Tether")
* **Status:** APPROVED
* **Mechanics:**
  - When standing within configurable radius (default: 2.0m, slider: 1m–5m) of any friendly ammunition crate or vehicle cargo, the GUI seamlessly displays container ammo as available source material.
  - Deducts rounds directly from container cargo arrays (`magazinesAmmoCargo`) without moving heavy ammo boxes into player inventory.

### [APPROVED] Feature 3: Like-for-Like One-Click Combat Consolidation (No GUI)
* **Status:** APPROVED
* **Mechanics:**
  - Fast context action (Scroll Menu, CBA Keybind, or ACE self-interaction) that merges fragmented magazines of identical classes across Uniform, Vest, and Backpack into the minimum number of full magazines.
  - No GUI required; executes via scaled progress bar.

### [APPROVED] Feature 4: Custom Belting & Tracer Ratio Proportioning
* **Status:** APPROVED (Class-Variant Synthesis)
* **Mechanics:**
  - **Deconstructing Tracer Belts:** If the source belt or box is already a tracer variant (e.g., `200Rnd_556x45_Box_Tracer_Red_F`), deconstructed rifle magazines automatically inherit the matching tracer class (`30Rnd_556x45_Stanag_Tracer_Red`).
  - **Mixed Pool Synthesis:** If player has both ball ammo and tracer ammo of the same caliber in inventory or proximity container, the GUI allows synthesizing standard 1:4 combat tracer or full tracer magazine variants, deducting the exact required round counts from both source pools.

### [APPROVED] Feature 5: Speed vs. Tactical Packing Modes (Combat vs Bench Repack)
* **Status:** APPROVED WITH USER REVISIONS
* **Mechanics:**
  - Governed by independent CBA toggle: `ivn_ammo_enableTacticalModes`.
  - **Bench Repack Mode:**
    - Activated when player is **Crouching or Prone** (`stance player in ["CROUCH", "PRONE"]`) or within 2m of a vehicle/crate.
    - Slower, methodical execution (100% round retention, audible metallic re-linking audio cues).
  - **Combat Repack Mode:**
    - Activated when Standing on foot.
    - 2x faster execution speed.
    - Slight configurable chance (default: 3%) to drop 1 loose round on the ground or abort on fast sprint.

---

## 4. The Incremental Round-by-Round Transaction Engine (Interruption Resilience)

A critical vulnerability in standard repack mods is whole-batch state loss: if a 100-round belt is being packed into three 30-round magazines over 15 seconds, an interruption at second 12 often deletes the remaining 10 or 40 rounds, or erroneously refunds the entire original belt.

### Brea & Mika's Incremental Transaction Shield:
1. **Dynamic Round Ledger:**
   The transaction tracks real-time progress via a granular state machine:
   $$\text{CurrentBeltAmmo} = \text{InitialBeltAmmo} - (\text{FullMagsPacked} \times \text{Capacity}) - \text{RoundsInCurrentMag}$$
2. **Discrete Commit Milestones:**
   - Every completed magazine is committed immediately to player inventory as an atomic event.
   - The source belt's metadata (`magazinesAmmoCargo` or `player addMagazineAmmoCargo`) is updated continuously or stored in a persistent rollback buffer.
3. **Mid-Sequence Interruption Behavior:**
   - *Example Scenario:* Player begins repacking a 100-round belt into 30-round mags. 
   - 1 full 30-round magazine is completed and committed.
   - 19 rounds are packed into the 2nd magazine when enemy fire interrupts the player (elapsed: 51 rounds processed).
   - **The Engine Response:**
     - The 1st completed 30-round magazine remains safely in player inventory.
     - The 19 loaded rounds are committed as a partial 19-round magazine (or returned directly back to the source belt).
     - The source belt retains its exact **49 rounds** (`100 - 30 - 21 = 49` or `100 - 51 = 49`).
     - **Result:** Not a single round is lost, forgotten, or duplicated on interruption.
4. **Combat Mode Drop Exception:**
   - Only in *Combat Repack Mode* (standing on foot) if a fumble roll succeeds (default: 3%) is a single round physically dropped. The engine explicitly spawns that 1 round in a local ground holder with an audible drop sound and warning: `"Fumbled! 1 round dropped on the ground."`

---

## 5. Universal Zero-Patch Mod Support Architecture

To guarantee third-party weapon mods (RHS, CUP, NIArsenal, 3CB) work without manual patches:
1. **Target Magazine Query:** `compatibleMagazines (currentWeapon player)` dynamically queries the weapon and all `CfgMagazineWells` registered by the mod.
2. **Caliber Cross-Matching:** `_srcAmmo` and `_tgtAmmo` are inspected in `CfgAmmo`.
3. **Semantic Fallback:** Standard caliber tokens parsed from `descriptionShort` (`5.56x45`, `7.62x39`, `7.62x51`, `9x19`, `.300`, `.338`, etc.).

---

## 6. Architectural Invariants: Settled Architecture

```
================================================================================
SETTLED ARCHITECTURE (100% Approved & Locked)
================================================================================
[x] 1. Multi-PBO layout (main, dump, collect, transfer, ammo).
[x] 2. Strict bullet mass conservation formula (zero free ammo).
[x] 3. Incremental round-by-round transaction engine (interruption preserves exact remaining count, e.g. 49 rounds).
[x] 4. Feature 1 & 1b: Belt-to-mag deconstruction & Cross-platform magazine conversion.
[x] 5. Feature 2: Container proximity sourcing within 2.0m radius.
[x] 6. Feature 3: One-click like-for-like combat consolidation.
[x] 7. Feature 4: Tracer class-variant conversion from existing tracer belts or mixed pools.
[x] 8. Feature 5: Tactical packing modes supporting Prone and Crouching (Bench) vs Standing (Combat) with CBA toggle.
```
