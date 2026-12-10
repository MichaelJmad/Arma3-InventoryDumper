# R&D SPECIFICATION: Native Empty Magazine Retention & Optional Mod Compat Switches

> **Document Code:** CONCEPT-005 (Rev 2 — Updated with Native `deleteIfEmpty = 0` & `skipWhenMissingDependencies = 1`)  
> **Working Title:** Dynamic Empty Magazine Retention & Shell-Limited Repacking  
> **Target Module:** `ammo.pbo` (`addons/ammo/`) + Optional Auto-Skipping Compat PBOs  
> **Target Milestone:** `v2.3.0` (Optional Hardcore/Milsim CBA Toggle)  
> **Lead Researchers:** Mika (Engine Configs), Faye (UI/UX), Brea (Data Integrity), Commander April  
> **Status:** VERIFIED ENGINE ARCHITECTURE (Ready for `v2.3.0` Implementation)  
> **Date:** 2026-12-03

---

## 1. Engine Verification Breakthrough: `deleteIfEmpty = 0;`

Verified against Bohemia Interactive's `CfgMagazines` specification: Arma 3 **natively supports** `deleteIfEmpty` on `CfgMagazines`:

```cpp
class CfgMagazines {
    class Default;
    class CA_Magazine: Default {
        deleteIfEmpty = 0; // -1 = delete if count==1 (vanilla default), 0 = never delete, 1 = always delete
    };
};
```

### Why This Solves the "Base Game + All DLCs + Most Mods" Requirement Automatically
* Nearly every rifle, pistol, SMG, sniper, and LMG magazine in **Vanilla Arma 3**, **all official DLCs** (Marksmen, Apex, Jets, Tanks, Contact, CDLCs), and **95%+ of weapon mods** (RHS, CUP, 3CB, NIArms) inherits from `CA_Magazine` without explicitly overriding `deleteIfEmpty`.
* Overriding `CA_Magazine { deleteIfEmpty = 0; }` retains the **real, original empty magazine item** (exact classname, exact 3D model, exact mod icon, real weight, native drag/drop into backpacks/crates/vehicles) with **zero custom models and zero per-magazine boilerplate**.

---

## 2. Critical Engine Gotchas & Safeguards (Mika's Red-Team Audit)

### Gotcha 1: Making a Static `config.cpp` Property Toggleable via CBA Settings at Runtime
* `deleteIfEmpty = 0` is baked into `configFile` at game startup and cannot be modified at runtime.
* **Clean Runtime Switch Solution:**
  - Ship `deleteIfEmpty = 0;` on `CA_Magazine` inside `ammo.pbo`.
  - Attach a lightweight client `"Reloaded"` + `"FiredMan"` event handler gated by CBA setting `ivn_dumper_enableEmptyMags` (Default: `false`):
    * **When `enableEmptyMags == false` (Default):** Whenever `_oldMagazine` is depleted (`ammo == 0`), immediately remove that 0-round magazine from the player's inventory — preserving **100% stock Arma 3 behavior** seamlessly!
    * **When `enableEmptyMags == true`:** Keep the real 0-round magazine in the player's vest/backpack (or drop to ground if inventory cannot hold it).

### Gotcha 2: Preventing Empty Grenades, Smokes, Rockets & Single-Shot Ordnance
* Vanilla's `deleteIfEmpty = -1` auto-deleted `count == 1` items (hand grenades, smoke grenades, chemlights, 40mm UGL shells, AT rockets).
* Setting `CA_Magazine { deleteIfEmpty = 0; }` would retain empty 0-round grenades/rockets unless explicitly excluded!
* **Dual-Layer Guard:**
  1. In `config.cpp`, restore `deleteIfEmpty = 1;` on vanilla ordnance base classes (`HandGrenade`, `SmokeShell`, `Chemlight_base`, `1Rnd_HE_Grenade_shell`, `CA_LauncherMagazine`, `VehicleMagazine`).
  2. In our `"Reloaded"` / `"FiredMan"` EH, automatically remove any 0-round magazine failing `[_magClass] call FUNC(isRepackableMag)` (catches 100% of modded grenades/rockets/mines automatically!).

### Gotcha 3: Prepackaged Optional Compatibility Switches (`skipWhenMissingDependencies = 1`)
* For weapon packs (RHS, CUP, NIArms, 3CB) that explicitly set `deleteIfEmpty = 1;` on specific magazine classes (overriding `CA_Magazine`), Arma 3 v2.14+ natively provides **`skipWhenMissingDependencies = 1;`** inside `CfgPatches`!
* **How We Package It:** Place lightweight compat PBOs directly inside `@InventoryDumper\addons\`:
  - `compat_rhs.pbo` (`requiredAddons[] = {"ivn_dumper_ammo", "rhsusf_c_weapons", ...}; skipWhenMissingDependencies = 1;`)
  - `compat_cup.pbo` (`requiredAddons[] = {"ivn_dumper_ammo", "CUP_Weapons_WeaponsCore"}; skipWhenMissingDependencies = 1;`)
  - `compat_niarms.pbo` (`requiredAddons[] = {"ivn_dumper_ammo", "hlcweapons_core"}; skipWhenMissingDependencies = 1;`)
* **Behavior:** If a player/server loads RHS, `compat_rhs.pbo` activates automatically. If RHS is **not** loaded, Arma 3 silently skips `compat_rhs.pbo` with **zero missing-addon error popups**!
* **BI Rule:** Never chain one `skipWhenMissingDependencies = 1` addon as a dependency of another skippable addon.

---

## 3. Approved Repack GUI Behavior When Empty Mag Retention Is Enabled

When `ivn_dumper_enableEmptyMags == true`:
1. **No Free Magazine Creation:** Repacking can ONLY pack rounds into **empty (0-round) or partial (`ammo < maxCount`) magazines currently carried by the player** (or in a proximity crate within 2m).
2. **Weapon-Agnostic Packing:** Target availability depends strictly on **what empty/partial magazines you physically have**, NOT on what weapons you have equipped.
3. **Smart Equipped-Weapon Sorting & Visual Indicators (Faye):**
   * Magazines matching the player's **equipped/carried weapons** are **sorted to the very top** of the Target List.
   * Equipped-weapon magazines for which the player currently has **0 empty or partial shells** are displayed **grayed out** (`[No Empty/Partial Mag]`) and non-packable, giving instant tactical feedback.
   * All other empty/partial magazines carried (e.g., looted teammate/enemy mags) appear below and remain fully packable.
4. **Partial Magazine Topping-Up:** Both empty (0-round) and partially depleted magazines are valid repack targets, computing exact remaining capacity:
   $$\text{AvailableSpace} = \sum (\text{MaxCapacity}_i - \text{CurrentRounds}_i)$$
5. **When Disabled (`enableEmptyMags == false`):** Mod functions identically to `v2.1.0` — target magazines are manufactured freely from compatible source ammo.

---

## 4. Mission-Embedded Caveat
* Because `description.ext` inside a mission `.pbo` cannot modify `CfgMagazines`, native `deleteIfEmpty = 0` requires the client/server mod (`-mod=@InventoryDumper`). Mission-embedded deployments would fall back to standard mode (or a virtual shell ledger).
