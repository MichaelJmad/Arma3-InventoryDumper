# ARCHIVED CONCEPT: Battlefield Trash Disposal / Incinerator

> **Document Code:** CONCEPT-001  
> **Origin:** v2.1.0 Logistics Edition Brainstorming  
> **Status:** ARCHIVED FOR FUTURE EVALUATION / STANDALONE UTILITY  
> **Custodian:** Vee (Archivist) & Commander April  
> **Date:** 2026-11-29  

---

## 1. Executive Concept

A battlefield cleanup and server optimization utility designed to scan a localized radius (default: 15m) around destroyed vehicle wrecks, trash receptacles, or player positions to permanently dispose of debris and discarded clutter.

### Primary Purpose:
* **Server Performance & Frame Rate Preservation:** Ground items (`GroundWeaponHolder`), empty magazines, discarded smoke canisters, and broken equipment accumulate over sustained engagements, placing strain on client rendering and multiplayer object sync.
* **Controlled Cleanup:** Provide players and mission makers an in-universe method (e.g. "Incinerate Nearby Clutter" or "Scrap Wreckage") to purge empty or specified items without wiping mission-critical loot.

---

## 2. Technical Profile & Mechanics

* **Target Anchors:** Destroyed vehicles (`!alive _target`), designated trash bin objects (`Land_GarbageContainer_closed_F`, etc.), or portable field incinerators.
* **Target Filter Scope:**
  - Empty magazines (`ammoCount == 0`).
  - Spent disposable launchers (`launchers with empty ammo`).
  - Emptied `GroundWeaponHolder` proxies.
  - Damaged / destroyed equipment items (configurable whitelist/blacklist).
* **Execution Safety Gates:**
  - Strict confirmation prompt or channel timer.
  - Immunity for player backpacks, alive bodies, and mission-essential objects (`_x getVariable ["isMissionObject", false]`).
  - Distance check with progress bar (`fn_progressBar`).

---

## 3. Scope Assessment

* **Current Mod Alignment:** Classified as outside the core scope of *Inventory Dumper: Logistics Edition*, which focuses on cargo movement, collection, and container logistics.
* **Future Disposition:** Candidate for a dedicated standalone utility mod (e.g., *Arma Battlefield Cleaner*) or a modular server-side admin / logistics expansion package.
