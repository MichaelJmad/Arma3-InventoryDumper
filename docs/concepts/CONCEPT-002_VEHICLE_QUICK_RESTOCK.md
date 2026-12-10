# ARCHIVED CONCEPT: Vehicle Quick-Restock / Loadout Replenisher

> **Document Code:** CONCEPT-002  
> **Origin:** v2.1.0 Logistics Edition Brainstorming  
> **Status:** ARCHIVED FOR FUTURE EVALUATION / STANDALONE UTILITY  
> **Custodian:** Vee (Archivist) & Commander April  
> **Date:** 2026-11-29  

---

## 1. Executive Concept

An intelligent loadout top-off utility allowing players to interact with a logistics vehicle, supply cache, or cargo container to automatically scan their personal inventory deficit and draw matching ammunition, medical supplies, and throwables directly from vehicle cargo.

### Primary Purpose:
* **Frictionless Logistics Turnaround:** Eliminates the need to open vehicle cargo, manually count missing STANAG magazines or morphines, and drag them into uniforms/vests.
* **Loadout Baseline Synchronization:** Reads player loadout baseline (saved via ACE Arsenal, vanilla virtual arsenal, or initial spawn state) and pulls only what is depleted, leaving unrelated cargo intact.

---

## 2. Technical Profile & Mechanics

* **Target Anchors:** Friendly vehicles (`LandVehicle`, `Air`), supply crates (`ReammoBox_F`), or armory lockers.
* **Scan Pipeline:**
  1. Capture player current magazines, items, and medical gear.
  2. Compare against player's baseline template:
     $$\Delta\text{Deficit} = \text{BaselineCount} - \text{CurrentCount}$$
  3. Query target container cargo arrays (`magazinesAmmoCargo`, `itemCargo`).
  4. For each deficit item available in container:
     - Verify player inventory has space (`player canAdd [_item, 1]`).
     - Transfer item from container to player.
* **Execution Safety Gates:**
  - Container lock verification (`fn_isLocked`).
  - Container cargo non-depletion floor (optional: retain reserve for vehicle crew).
  - Scaled progress bar timing.

---

## 3. Scope Assessment

* **Current Mod Alignment:** Classified as an expansive squad loadout management system rather than core ground dumping/collecting. Archived to preserve strict focus for *Inventory Dumper: Logistics Edition*.
* **Future Disposition:** Ideal candidate for integration into a dedicated Squad Logistics & Armory mod, or an advanced optional submodule.
