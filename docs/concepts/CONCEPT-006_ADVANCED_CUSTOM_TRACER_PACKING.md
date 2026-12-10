# R&D SPECIFICATION: Advanced Repack GUI — Custom Ball & Tracer Belting

> **Document Code:** CONCEPT-006  
> **Working Title:** Advanced Custom Magazine & Belt Tracer Composer  
> **Target Module:** `ammo.pbo` (`addons/ammo/`)  
> **Target Milestone:** `v2.3.0+` (Optional "Advanced Mode" Panel in `RscDisplayAmmoRepack`)  
> **Lead Researchers:** Mika (Ballistics & FiredMan Engine), Faye (Advanced UI), Brea (Round Conservation), Commander April  
> **Status:** R&D FEASIBILITY & TECHNICAL BLUEPRINT  
> **Date:** 2026-12-03

---

## 1. User Feature Request

> *"Investigate adding an Advanced mode to the Repack GUI that allows the user to pack custom magazines setting the ball type, the tracer every X rounds, and the tracer last count — e.g., pack an AK mag with ball and tracers every 5th round and the last 10 rounds, or belts, etc."*

---

## 2. Hard Arma 3 Engine Reality (No Yes-Man Audit)

* **Can SQF modify `tracersEvery` or `lastRoundsTracer` on a magazine at runtime?**
  **NO.** Those properties live statically in `configFile >> CfgMagazines`. Arma 3's engine only stores `[classname, ammoCount, uniqueMagID, creatorID]` per magazine instance — it does not natively support per-round mixed bullet arrays in inventory.
* **Can we STILL deliver authentic custom tracer patterns (e.g., Every 5th + Last 10) dynamically for ANY vanilla or modded rifle/LMG/belt WITHOUT creating thousands of config classes?**
  **YES — via Unique Magazine ID Tracking (`magazinesDetail` / `currentMagazineDetail`) + `FiredMan` Real-Projectile Substitution (`setShotParents`)!**

---

## 3. Technical Architecture Blueprint

### 3.1 Strict Dual-Pool Round Math (Zero Free Ammo Invariant)
For any target magazine of capacity $C$ (e.g., `30` rounds for an AK mag or `100`–`200` rounds for an LMG belt), given user-selected:
* **Ball Source** (e.g., `30Rnd_762x39_Mag_F`, ball projectile `B_762x39_Ball_F`)
* **Tracer Source** (e.g., `30Rnd_762x39_Mag_Tracer_Green_F`, tracer projectile `B_762x39_Ball_Tracer_Green_F`)
* **Every $X$-th Round** (`_everyX`, `0` = off, `2`–`10`)
* **Last $Y$ Rounds** (`_lastY`, `0`–`C`)

For each shot index $i \in [1..C]$ (where $i = 1$ is the first round fired and $r = C - i + 1$ is rounds remaining BEFORE shot $i$):
$$\text{isTracer}(i) = (r \le Y) \lor \big(X > 0 \land (i \bmod X == 0)\big)$$

* **Example (`C = 30`, `X = 5`, `Y = 10`):**
  - Shots 1–20: shots `5, 10, 15, 20` are tracers (**4** tracers, **16** ball).
  - Shots 21–30 (last 10 rounds): all **10** shots are tracers.
  - **Exact Pool Deduction:** **16 Ball rounds** deducted from Ball Source + **14 Tracer rounds** deducted from Tracer Source = **30 rounds total**. Zero ammo created or destroyed!

### 3.2 Unique Magazine ID Binding (`magazinesDetail`)
1. Repack creates a **pure Ball target magazine** (ensuring native `tracersEvery = 0` does not inject unwanted duplicate tracers).
2. Immediately query `magazinesDetail player` to extract the newly spawned magazine's unique engine `[id, creator]` identifier (e.g., `"1000042/2"`).
3. Register the custom pattern in a lightweight client HashMap:
   ```sqf
   ivn_ammo_customPatterns set ["1000042/2", [_tracerAmmoClass, _everyX, _lastY, _capacity]];
   ```

### 3.3 `FiredMan` Real-Projectile Swap (MP-Synced & Kill-Credit Safe)
Attach a single ultra-lightweight `"FiredMan"` EH to `player`:
1. Parse `[id, creator]` from `currentMagazineDetail _unit` and do an **O(1) HashMap lookup** in `ivn_ammo_customPatterns`.
   - If the magazine is NOT custom-packed $\rightarrow$ **immediate exit (< 0.005 ms, zero FPS impact)**.
2. If custom-packed:
   - Compute shot index from remaining rounds in `currentMagazineDetail`.
   - If `isTracer(shotIndex)` is `true`:
     - Capture exact muzzle transform of `_projectile`: `_pos = getPosASL _projectile`, `_vel = velocity _projectile`, `_dirUp = [vectorDir _projectile, vectorUp _projectile]`.
     - `deleteVehicle _projectile;`
     - Spawn the REAL tracer projectile (`_newProj = createVehicle [_tracerAmmoClass, ASLToAGL _pos, [], 0, "CAN_COLLIDE"]`), set `setPosASL _pos`, `setVectorDirAndUp _dirUp`, `setVelocity _vel`, and call **`_newProj setShotParents [_unit, _unit]`** so kills, damage attribution, multiplayer visibility, and tracer visuals are 100% engine-native!
     - *(Alternative ultra-lightweight option if ACE3 Advanced Ballistics is active: leave real ball projectile intact and attach a local/remote tracer visual effect, OR verify ACE AB projectile registration compatibility during prototyping.)*

---

## 4. Known Engine Edge Cases & Limitations (Brea & Mika)

1. **Container Transfer ID Reset:** In Arma 3, placing a magazine into a vehicle/crate (`addMagazineAmmoCargo`) or dropping it to a `GroundWeaponHolder` strips its unique engine `[id, creator]`, assigning a fresh ID when picked up again.
   - **Mitigation:** Hook `"Put"` / `"Take"` inventory EHs to serialize custom pattern metadata onto the container (`_container setVariable ["ivn_ammo_boxPatterns", ...]`) and re-bind the new ID when a player picks it up; if an unhooked external script moves it, it safely degrades back to a normal ball magazine without losing rounds.
2. **ACE3 Advanced Ballistics Interop:** Deleting `_projectile` inside `FiredMan` may race with `ace_ballistics` projectile tracking if ACE Advanced Ballistics is enabled. Prototyping phase MUST test `FiredMan` vs `CBA_fnc_addEventHandler` / ACE projectile velocity handoff.
3. **Arsenal / Respawn Loadout Serialization:** `getUnitLoadout` does not preserve magazine IDs, so custom patterns apply to live field-packed magazines and do not survive Virtual Arsenal loadout exports.

---

## 5. Planned Advanced UI Panel (Faye)

* Add a collapsible **`[ ADVANCED BELTING ]`** toggle button inside `RscDisplayAmmoRepack` (hidden by default so standard repacking stays clean and fast!).
* When expanded:
  - **Primary Pool Selector:** Ball Ammunition Source
  - **Secondary Pool Selector:** Tracer Ammunition Source (auto-filtered to same caliber + `isTracer == true`)
  - **Slider 1:** `Tracer Every X Rounds` (`Off`, `2`–`10`)
  - **Slider 2:** `Last Y Rounds Tracer` (`0`–`15`, clamped to magazine capacity)
  - **Live Visual Strip Preview:** Color-coded bullet sequence bar showing exact Ball (`#C0C8D0`) vs Tracer (`#E74C3C` / `#2ECC71` / `#F1C40F`) placement + exact round deduction breakdown (`16 Ball + 14 Tracer`).
