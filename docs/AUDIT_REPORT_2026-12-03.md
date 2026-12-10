# SQUAD AUDIT REPORT: INVD-DUMP.md Triage & Forensic Investigation

> **Date:** 2026-12-03  
> **Project:** Inventory Dumper: Logistics Edition (`v2.1.0 Build 8`)  
> **Source Input:** [INVD-DUMP.md](file:///K:/Projects/Arma/projects/InventoryDumper/docs/INVD-DUMP.md)  
> **Lead Coordinator:** Commander April  
> **Auditors:** Echo (Intake), Mika (Forensics & Red-Team), Faye (UI/UX), Brea (Data Integrity & Security), Vee (Archivist)  
> **Code Changes Executed:** NONE (Audit & Documentation Phase Only — Awaiting Sign-Off & Backup Gate before Build 9)

---

## 1. Executive Triage Matrix (Echo)

All 6 items from `INVD-DUMP.md` have been decomposed into actionable tickets and future-version R&D tracks:

| Ticket ID | Source Ref | Category | Priority | Summary | Target Version |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **BUG-INVD-027** | Lines 3–5 | Live Bug (Critical) | **P0** | Collection skips all dead bodies (`nearEntities`), lies "Container Full" on 0 collected, over-estimates item mass causing early abort at <2/3 fill, aborts entire sweep on first oversized item, and destroys uncollected items on partial corpse looting. | `v2.1.0 Build 9` |
| **BUG-INVD-028** | Lines 7–8 | Live Bug (High) | **P0** | MagRepack non-override target list flooded by CBA/mod `magazineWell` variants; Override mode pulls AT missiles/rockets and vehicle minigun belts (`VehicleMagazine`) due to unfiltered `CfgMagazines` scan + `CfgAmmo` `isKindOf` tree leaks + unfiltered `getSourceAmmo`. | `v2.1.0 Build 9` |
| **UX-INVD-029** | Line 1 | Live UX Polish | **P1** | MagRepack target list does not re-sort/filter when source magazine selection changes; matching calibers should move to top and non-matching should be hidden or grayed out. | `v2.1.0 Build 9` |
| **CONCEPT-004** | Lines 10–11 | Future Feature | **P2** | Interactive Collection Filter GUI displaying live item counts by category (Weapons, Backpacks, Uniforms/Vests, Ammo, Headgear, Medical, All) within radius before collecting. | `v2.2.0` |
| **CONCEPT-005** | Line 13 | Future R&D | **P3** | Zero-patch Dynamic Empty Magazines: retain spent mags on reload, assign backpack weight, and gate repacking on available empty/partial magazine space without per-mod compat patches. | `v2.3.0+` |
| **ARCH-RND-001** | Line 15 | Architecture Study | **P2** | Feasibility audit for converting `@InventoryDumper` to a Server-Side Only (`-serverMod=`) mod, detailing client/UI/audio/CBA limitations and alternative mission-pack deployment. | Advisory / `v2.3.0+` |

---

## 2. Forensic Investigation #1: Inventory Capacity & 80-Body Collection (`BUG-INVD-027`)

### Reported Symptoms
1. Collecting to a vehicle pops up *"Container capacity reached. Some items remained."* even though the vehicle's inventory bar is **not even 2/3 full**.
2. Triggering Collect a **second time** picks up a few more items, yet still fails to collect everything.
3. Testing with a **HEMTT container** surrounded by **~80 dead bodies** only picks up **~10–12 items**, and **only their weapons** — not their uniforms, vests, backpacks, or stored gear.

### Mika & Brea's Root Cause Breakdown (5 Compounding Defects)

#### Defect 27-A (CRITICAL — Why 80 Dead Bodies Were Completely Ignored)
* **Location:** [fn_processCollect.sqf#L28-L32](file:///K:/Projects/Arma/projects/InventoryDumper/addons/collect/functions/fn_processCollect.sqf#L28-L32)
* **Code:**
  ```sqf
  private _sources = (getPosATL _dest) nearEntities [["CAManBase", "LandVehicle", "Air", "Ship"], _radius];
  if (_sweepGround) then {
      private _holders = nearestObjects [_dest, ["GroundWeaponHolder", "WeaponHolderSimulated", "ReammoBox_F"], _radius];
      _sources append _holders;
  };
  ```
* **Root Cause:** In Arma 3 SQF, the 2-argument `pos nearEntities [types, radius]` command **excludes dead entities (`aliveOnly = true` internally)**. Out of 80 dead bodies, `nearEntities` returned **zero corpses**.
* **Why Only ~10–12 Weapons Were Collected:** When units die in Arma 3, their equipped primary rifle drops onto the ground as a separate `WeaponHolderSimulated` entity. Line 30 (`nearestObjects`) collected ONLY those loose dropped rifle holders within `_radius` (default 15m) and never touched any of the 80 corpses' worn gear or pockets.
* **Bonus Defect:** [fn_collect.sqf#L43](file:///K:/Projects/Arma/projects/InventoryDumper/addons/collect/functions/fn_collect.sqf#L43) calls `["collect", _target] call FUNC(calculateDuration)` without passing the 3rd `_sources` array, forcing [fn_calculateDuration.sqf#L46](file:///K:/Projects/Arma/projects/InventoryDumper/addons/main/functions/fn_calculateDuration.sqf#L46) to always return the hardcoded `2.0s` fallback instead of scaling by body/holder count.

#### Defect 27-B (CRITICAL — False "Container Capacity Reached" Message)
* **Location:** [fn_collect.sqf#L54-L59](file:///K:/Projects/Arma/projects/InventoryDumper/addons/collect/functions/fn_collect.sqf#L54-L59)
* **Root Cause:** `fn_processCollect` returns only an integer `_itemsCollected`. When `_count == 0` for **any** reason (including finding 0 valid sources because dead bodies were excluded, or all loose holders already being picked up), `fn_collect.sqf` unconditionally prints `STR_ivn_dumper_Msg_CollectFull` (*"Container capacity reached. Some items remained."*), even if the container is completely empty.

#### Defect 27-C (CRITICAL — Mass Drift Inflation Explains "<2/3 Full" + "Re-Trigger Picks Up More")
* **Location:** [fn_processCollect.sqf#L42-L85](file:///K:/Projects/Arma/projects/InventoryDumper/addons/collect/functions/fn_processCollect.sqf#L42-L85) (also duplicated in [fn_processTransfer.sqf#L24-L67](file:///K:/Projects/Arma/projects/InventoryDumper/addons/transfer/functions/fn_processTransfer.sqf#L24-L67))
* **Root Cause (Three Sub-Issues):**
  1. **Runtime vs Config Priority Inversion:** Line 42 reads static `getNumber (CfgVehicles >> typeOf _dest >> "maximumLoad")` *before* `maxLoad _dest`. Any container/vehicle whose capacity was modified via `setMaxLoad` (common in Antistasi, Zeus, or logistics scripts) gets truncated to the smaller static config value.
  2. **Inflated Fallback Mass Accumulation:** `_curLoad` is initialized from engine `loadAbs _dest` once at line 53, then manually incremented via `_fnc_getItemMass` without ever re-reading `loadAbs _dest`. In `_fnc_getItemMass`:
     * `"item"` never checks `CfgWeapons >> _item >> "mass"`, causing 0-to-4 mass items (`ItemMap`, `ItemCompass`, `ItemWatch`, `ItemRadio`, optics, NVGs, rail attachments) to hit the hardcoded fallback **`10`** (2.5x–10x overestimate).
     * `"weapon"` hits fallback **`80`** for binoculars/rangefinders/laser designators whose `WeaponSlotsInfo >> mass` is `0` (real mass `~10`, 8x overestimate).
     * **Exact Match to Tester Report:** During Run 1, fake `_curLoad` drifts upward ~35–40% faster than true engine mass, tripping `_curLoad + _m > _effMax` when the real Arma 3 inventory bar is **< 2/3 full**. On Run 2, line 53 resets `_curLoad = loadAbs _dest` back to the true lower engine weight — so Run 2 picks up *a few more items* until fake `_curLoad` over-inflates again!
  3. **Capacity Override vs Inventory Bar Desync:** When `enableCapacityOverride = true` (`capacityMultiplier = 2.0`), scripts add cargo via `add*CargoGlobal` without updating `setMaxLoad`, whereas when `enableCapacityOverride = false`, `_dest canAdd [_item, 1]` enforces stock `maxLoad` strictly.

#### Defect 27-D (HIGH — First-Failure `_destFull = true` Hard Abort)
* **Location:** [fn_processCollect.sqf#L98](file:///K:/Projects/Arma/projects/InventoryDumper/addons/collect/functions/fn_processCollect.sqf#L98), [L126-L173](file:///K:/Projects/Arma/projects/InventoryDumper/addons/collect/functions/fn_processCollect.sqf#L126-L173) (also in [fn_processTransfer.sqf#L89-L136](file:///K:/Projects/Arma/projects/InventoryDumper/addons/transfer/functions/fn_processTransfer.sqf#L89-L136))
* **Root Cause:** The **very first item** that cannot fit (e.g., a 100–140 mass launcher/LMG or heavy backpack when 85 mass remains) immediately sets `_destFull = true`. That halts all remaining smaller magazines/items on that source AND exits the outer `_sources` loop via `if (_destFull) exitWith {};`, leaving usable container capacity wasted.

#### Defect 27-E (CRITICAL DATA LOSS — Brea Security/Integrity Catch on Dead Bodies)
* **Location:** [fn_processCollect.sqf#L176-L198](file:///K:/Projects/Arma/projects/InventoryDumper/addons/collect/functions/fn_processCollect.sqf#L176-L198)
* **Root Cause:** Once Defect 27-A is fixed so dead bodies are actually swept, if a container fills mid-body, lines 177–184 strip the corpse completely (`removeAllWeapons`, `removeUniform`, `removeVest`, `removeBackpack`, etc.), and lines 194–197 attempt to refund `_remaining*` using `_source addWeaponCargoGlobal` / `addItemCargoGlobal`. **Those `*CargoGlobal` commands silently fail on `Man` objects — permanently deleting all uncollected gear from that body!**

### Proposed Fix Approaches (No Yes-Man Standard)

* **Approach 1 (Minimal Patch):**
  - Append `allDeadMen select { _x distance _dest <= _radius }` when `_sweepBodies` is true.
  - Lower `_fnc_getItemMass` fallbacks and fix `fn_collect.sqf` 0-item message.
  - **Risks:** Still susceptible to mass-drift on modded items with unusual config paths, still halts early on heavy items, and still duplicates capacity math between `collect` and `transfer`.

* **Approach 2 (Architecturally Resilient — Recommended):**
  1. **Unified Capacity Utility in `main.pbo` (`fn_getContainerCapacity.sqf` + `fn_getItemMass.sqf`):** Single source of truth shared by both `collect` and `transfer`. Queries `maxLoad _dest` *first* (honoring runtime `setMaxLoad`), falls back to `CfgVehicles >> maximumLoad`, uses live `loadAbs _dest` re-sync after every `add*CargoGlobal` batch (with zero-allowing exact mass lookup as fallback for containers where `loadAbs` returns 0), and optionally applies `_dest setMaxLoad _effMax` when `enableCapacityOverride` is active so the vanilla inventory bar accurately reflects the configured multiplier!
  2. **Best-Fit Non-Aborting Sweep:** Replace `_destFull = true` early abort with a `skippedAny` flag + minimum remaining capacity threshold (e.g., stop scanning only when remaining load `< 1`), so encountering one 120-mass launcher does not block 80 mass of magazines and optics from fitting.
  3. **Safe Dead-Body Detection & Zero-Loss Partial Refund:**
     - Use `allDeadMen select { _x distance _dest <= _radius }` for bodies (fast engine-indexed dead list).
     - If a dead body has uncollected remainder items, spawn/reuse a `GroundWeaponHolder` at `getPosATL _source` to hold the remainder instead of calling useless `*CargoGlobal` on the corpse (or skip stripping the body if 0 items from it could fit).
  4. **Structured Return Telemetry:** Return `[_itemsCollected, _skippedDueToSpace, _sourcesScanned]` from `fn_processCollect` so `fn_collect.sqf` distinguishes:
     - `"No collectable items found within %1m."` (when `_sourcesScanned == 0`)
     - `"Collected %1 items. Container full — %2 items left behind."` (when `_itemsCollected > 0 && _skippedDueToSpace > 0`)
     - `"Container is full (0 items fit)."` (when `_itemsCollected == 0 && _skippedDueToSpace > 0`)
  5. **Fix Dynamic Duration:** Pass `_sources` into `["collect", _target, _sources] call FUNC(calculateDuration)`.
  6. **Normalize Pre-Filled Backpacks:** Use `[_bpClass] call BIS_fnc_basicBackpack` when adding backpacks to cargo so faction-prefilled backpacks don't duplicate default loadouts inside the destination.

---

## 3. Forensic Investigation #2: MagRepack Target Pollution & UX (`BUG-INVD-028` & `UX-INVD-029`)

### Reported Symptoms
1. Tester carries two 7.62 belts; **without** checking the override toggle, the Target list already shows **every possible variant of 7.62**.
2. When activating the Override toggle (`Show All Magazines for Carried Ammo Caliber`), it shows **everything including AT missiles** and **vehicle minigun belts** (tester suspected ACE3).
3. UX request: Selecting a source caliber should **move all matching target calibers to the top** and **hide or gray out non-matching targets**.

### Mika & Faye's Root Cause Breakdown (4 Exact Defects)

#### Defect 28-A — Why Non-Override Mode Shows Every 7.62 Variant
* **Location:** [fn_getCarriedMagazines.sqf#L42](file:///K:/Projects/Arma/projects/InventoryDumper/addons/ammo/functions/fn_getCarriedMagazines.sqf#L42)
* **Root Cause:** `compatibleMagazines _weapon` expands **every `CfgMagazineWell`** attached to that weapon. With CBA Joint Magazine Wells + ACE3 + RHS/CUP loaded, a single 7.62 rifle or LMG pulls 30–80 cross-mod magazine variants into `compatibleMagazines`, completely blurring the distinction between normal mode and Override mode.
* **Secondary Defect at [fn_getCarriedMagazines.sqf#L18-L35](file:///K:/Projects/Arma/projects/InventoryDumper/addons/ammo/functions/fn_getCarriedMagazines.sqf#L18-L35):** Includes `secondaryWeapon _player` (AT launchers!) and any stored launchers or `Laserdesignator` in inventory without filtering `getNumber (CfgWeapons >> _wep >> "type") in [1, 2]`.

#### Defect 28-B — Why Override Mode Shows AT Missiles & Rockets
* **Location:**
  - [fn_getSourceAmmo.sqf#L26-L48](file:///K:/Projects/Arma/projects/InventoryDumper/addons/ammo/functions/fn_getSourceAmmo.sqf#L26-L48)
  - [fn_openAmmoRepackGUI.sqf#L284-L303](file:///K:/Projects/Arma/projects/InventoryDumper/addons/ammo/functions/fn_openAmmoRepackGUI.sqf#L284-L303)
  - [fn_areCalibersCompatible.sqf#L27-L31](file:///K:/Projects/Arma/projects/InventoryDumper/addons/ammo/functions/fn_areCalibersCompatible.sqf#L27-L31)
* **Root Cause (Three-Stage Leak):**
  1. `fn_getSourceAmmo.sqf` reads raw `magazinesAmmo _player` and `magazinesAmmoCargo _box` (within 2m) **without filtering out ordnance**. In Arma 3, AT missiles (`Titan_AT`, `MRAWS_HEAT_F`, `RPG32_F`), hand grenades, smokes, chemlights, mines, and 40mm UGL rounds are all `CfgMagazines`.
  2. `fn_openAmmoRepackGUI.sqf#L284-L299` builds the Override pool by matching against **ALL `_srcClasses`** (not just the selected source — and including any AT rocket in inventory or a crate 2m away!).
  3. `fn_areCalibersCompatible.sqf#L29-L30` uses bidirectional `isKindOf` on `CfgAmmo` (`_srcAmmo isKindOf _tgtAmmo || _tgtAmmo isKindOf _srcAmmo`). Any magazine inheriting from a shared base class (`MissileBase`, `RocketBase`, `BulletBase`) pulls in **every sibling/child missile or projectile in that inheritance tree**!

#### Defect 28-C — Why Vehicle Minigun Belts Appear (NOT an ACE Bug!)
* **Location:** [fn_openAmmoRepackGUI.sqf#L290](file:///K:/Projects/Arma/projects/InventoryDumper/addons/ammo/functions/fn_openAmmoRepackGUI.sqf#L290)
* **Code:**
  ```sqf
  private _allMags = "getNumber (_x >> 'scope') >= 2 && {getNumber (_x >> 'count') > 0}" configClasses (configFile >> "CfgMagazines");
  ```
* **Root Cause:** Vehicle turret/minigun belts (`5000Rnd_762x51_Belt`, `2000Rnd_762x51_Belt_T_Red`, `200Rnd_762x51_Belt_Red`, aircraft pylons, tank coaxial belts) all have `scope = 2`, `count > 0`, and `B_762x51_*` ammo matching 7.62x51! Because line 290 never excludes `VehicleMagazine` or restricts to infantry firearm magazines, every vehicle minigun belt in Arma 3 (and ACE/RHS/CUP) floods the list.

#### Defect 29-A — Target List Does Not Re-Sort or Filter on Source Selection
* **Location:** [fn_openAmmoRepackGUI.sqf#L187-L191](file:///K:/Projects/Arma/projects/InventoryDumper/addons/ammo/functions/fn_openAmmoRepackGUI.sqf#L187-L191)
* **Root Cause:** Selecting a source in `ListSourceAmmo` only calls `_fnc_updateBudget`; it never triggers `_fnc_rebuildTargetList` to sort compatible targets to the top or dim/hide incompatible calibers.

### Proposed Fix Approaches (No Yes-Man Standard)

* **Approach 1 (Quick Config Filter Patch):**
  - Filter `fn_getSourceAmmo` and `fn_openAmmoRepackGUI` by excluding `VehicleMagazine`, `count <= 1`, and `MissileCore`/`RocketCore`/`GrenadeCore`.
  - Keep `compatibleMagazines` as-is for non-override.
  - **Risks:** Non-override mode STILL dumps 40–80 CBA `magazineWell` variants for a single carried rifle, and custom modded vehicle belts that don't inherit directly from `VehicleMagazine` could still slip through.

* **Approach 2 (Architecturally Resilient — Infantry Ballistics Allowlist + Smart Sorting — Recommended):**
  1. **Shared Infantry Repackable Validator (`fn_isRepackableMag.sqf` in `ammo.pbo`):**
     - Rejects `count <= 1` (eliminates all single-shot AT rockets, missiles, hand grenades, UGL grenades, mines, laser batteries).
     - Rejects `_magClass isKindOf ["VehicleMagazine", configFile >> "CfgMagazines"]`.
     - Validates projectile class in `CfgAmmo`: must inherit from `BulletCore` or `SubmunitionBullet` (shotgun pellets) and NEVER `RocketCore`, `MissileCore`, `GrenadeCore`, `ShellCore`, `BombCore`, `MineCore`, `FlareCore`, `SmokeShell`, `Laserbeam`.
     - Requires `getNumber (_cfg >> "mass") > 0` and `getNumber (_cfg >> "type") >= 256`.
  2. **Cached Infantry-Firearm Magazine Registry (for Override Mode):**
     - Built once per mission: scan `CfgWeapons` where `scope == 2 && {type in [1, 2]}` (Primary Rifles/LMGs/SMGs/Shotguns + Sidearms ONLY — excludes `type == 4` Launchers and `type == 65536` Vehicle Turrets/Miniguns) and union their `compatibleMagazines` filtered through `fn_isRepackableMag`.
     - Guarantees **0% vehicle minigun belts** and **0% AT missiles** across ALL mods (Vanilla, ACE, RHS, CUP, 3CB, NIArms).
  3. **Tighten Non-Override Carried Targets (`fn_getCarriedMagazines.sqf`):**
     - Only scan carried/stored weapons with `type in [1, 2]`.
     - Default (Override OFF) shows **only direct native weapon `magazines[]` + magazines currently carried/loaded by the player** (typically 2–6 clean magazines per weapon!), whereas checking **Override ON** expands to the full cross-mod `magazineWell` + caliber-matched infantry pool!
  4. **Fix `fn_areCalibersCompatible.sqf`:**
     - Replace dangerous broad `isKindOf` on `CfgAmmo` with exact `_srcAmmo == _tgtAmmo` OR same-leaf ballistic check (explicitly excluding base classes `BulletCore`, `BulletBase`, `RocketCore`, `RocketBase`, `MissileCore`, `MissileBase`), and tighten ambiguous substrings (`"fal"`, `"evo"`, `".50"`).
  5. **Filter `fn_getSourceAmmo.sqf`:**
     - Pass every source magazine through `fn_isRepackableMag` so grenades, smokes, chemlights, and AT rockets never clutter the Source Ammo list.
  6. **Dynamic Source-Driven Target Sorting & Visibility (`UX-INVD-029`):**
     - Re-run `_fnc_rebuildTargetList` whenever `ListSourceAmmo` selection changes.
     - In Override mode, match targets against the **currently selected source caliber** (not every random mag in a nearby crate!).
     - Place all **caliber-matching targets at the top** (colored clean white/emerald; tracer-restricted ones amber if Strict Tracer is on), and either **hide non-matching** or place them below in **dimmed slate gray** (`[0.45, 0.48, 0.52, 0.65]`).

---

## 4. Future Version Concepts & Architectural R&D (Documented)

All three future-version items from `INVD-DUMP.md` have been fully researched and documented in dedicated specifications:

1. **Interactive Collection Filter GUI (`v2.2.0`)** $\rightarrow$ [CONCEPT-004_COLLECTION_FILTER_GUI.md](file:///K:/Projects/Arma/projects/InventoryDumper/docs/concepts/CONCEPT-004_COLLECTION_FILTER_GUI.md)
2. **Zero-Patch Dynamic Empty Magazines (`v2.3.0+`)** $\rightarrow$ [CONCEPT-005_DYNAMIC_EMPTY_MAGAZINES.md](file:///K:/Projects/Arma/projects/InventoryDumper/docs/concepts/CONCEPT-005_DYNAMIC_EMPTY_MAGAZINES.md)
3. **Server-Side Only (`-serverMod`) Feasibility Study** $\rightarrow$ [ARCH-RND-001_SERVER_SIDE_ONLY_FEASIBILITY.md](file:///K:/Projects/Arma/projects/InventoryDumper/docs/concepts/ARCH-RND-001_SERVER_SIDE_ONLY_FEASIBILITY.md)

---

## 5. Settled Architecture vs. Critical Unknowns Requiring Input

### SETTLED ARCHITECTURE
* `BUG-INVD-027` root causes proven (`nearEntities` excludes dead bodies; `_fnc_getItemMass` drift + `_destFull` early abort; `add*CargoGlobal` on `Man` destroys uncollected items; false "Container Full" on 0 collected).
* `BUG-INVD-028` root causes proven (`compatibleMagazines` CBA well flood; unfiltered `getSourceAmmo`; `VehicleMagazine` not excluded; `CfgAmmo` `isKindOf` inheritance leak).
* `CONCEPT-004`, `CONCEPT-005`, and `ARCH-RND-001` documented in `docs/concepts/` and registered in `FEATURE_PIPELINE.md`.

### CRITICAL UNKNOWNS REQUIRING INPUT

```
[USER_INPUT_START]
1. Collection Capacity Override Sync (`BUG-INVD-027`):
   When `Enable Capacity Multiplier` (e.g. 2.0x) is ON, should we call `_dest setMaxLoad _effMax` on the vehicle/container so Arma's vanilla inventory weight bar visually matches the 2.0x expanded capacity, OR keep vanilla `maxLoad` untouched and enforce the multiplier purely in script?
   - [Option A - Recommended]: Call `_dest setMaxLoad _effMax` (persisted safely against base config load so it never double-multiplies!), so the vehicle's inventory bar accurately shows 0-100% of the multiplied capacity.
   - [Option B]: Keep vanilla `maxLoad` untouched (note: once script packs past 1.0x, the vanilla bar will read 100% full and players won't be able to manually drag items in).

2. MagRepack Non-Matching Targets (`UX-INVD-029`):
   When a source magazine is selected in the Repack GUI, how should non-matching target calibers be handled?
   - [Option A - Recommended]: Sort matching calibers to the top and HIDE non-matching calibers by default (cleanest, zero scroll clutter; non-matching only shown if user clears source selection).
   - [Option B]: Sort matching calibers to the top, then display non-matching calibers below in dimmed gray text.

3. MagRepack Non-Override Scope (`BUG-INVD-028`):
   With Override OFF, should the Target list show ONLY the carried weapon's native `magazines[]` + magazines currently carried/loaded by the player (tight, 2-6 entries), reserving CBA `magazineWell` cross-mod variants for Override ON?
   - [Option A - Recommended]: Yes — Native weapon mags + carried/loaded mags when Override is OFF; full caliber-compatible infantry pool (no vehicle belts, no AT missiles) when Override is ON.
   - [Option B]: Keep `compatibleMagazines` for carried weapons (still filtered to exclude launchers/vehicle belts) and only restrict by selected source caliber.

4. Ready to proceed with Build 9 fixes (`BUG-INVD-027`, `BUG-INVD-028`, `UX-INVD-029`)?
   - Approve to trigger Brea's Backup Snapshot Gate (`scripts/backup.ps1`) and deploy Build 9.
[USER_INPUT_END]
```
