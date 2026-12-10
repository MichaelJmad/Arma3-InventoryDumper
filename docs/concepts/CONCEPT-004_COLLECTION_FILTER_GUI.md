# SPECIFICATION & CONCEPT: Interactive Collection Filter GUI

> **Document Code:** CONCEPT-004  
> **Working Title:** Area Collection Filter & Live Telemetry Dialog  
> **Target Module:** `collect.pbo` (`addons/collect/`) — Standalone Compatible  
> **Target Milestone:** `v2.2.0`  
> **Lead Designers:** Faye (UI/UX) & Commander April  
> **Status:** CONCEPT SPECIFICATION (Documented from `INVD-DUMP.md`)  
> **Date:** 2026-12-03

---

## 1. Executive Summary & User Intent

During heavy combat looting (e.g., clearing a battlefield with dozens of casualties and loose weapon holders), players rarely want to fill limited vehicle/container cargo with low-value junk (enemy uniforms, basic helmets, empty vests, or stray maps).

**CONCEPT-004** introduces an optional, non-intrusive **Interactive Collection Filter GUI** (`RscDisplayCollectFilter`, `IDD 78700`) that scans the configured collection radius around the destination container, displays **live detected item counts broken down by gear category**, previews **projected container weight impact**, and lets the player selectively check/uncheck exactly which categories to sweep into the container.

---

## 2. Functional Requirements

### 2.1 Live Radius Pre-Scan & Categorization Engine (`fn_scanCollectArea.sqf`)
Before executing any transfer, a pure read-only scanner inspects all valid sources within `ivn_dumper_collectRadius` (ground holders, `allDeadMen`, and optionally unlocked nearby containers/vehicles) and classifies every detected item into discrete categories:

| Category Key | Display Label | Included Classes / Types |
| :--- | :--- | :--- |
| `ALL` | **Select / Deselect All** | Master toggle synchronizing all category checkboxes |
| `WEAPONS` | **Weapons & Launchers** | Primary rifles, LMGs, SMGs, sidearms, AT/AA launchers (`CfgWeapons` types 1, 2, 4) |
| `AMMO` | **Ammunition & Magazines** | Magazines, belts, grenades, rockets, flares (`CfgMagazines`) |
| `BACKPACKS` | **Backpacks & Rucks** | All backpack classes (`CfgVehicles` `isBackpack == 1`) |
| `UNIFORMS` | **Uniforms** | Uniform items (`ItemInfo >> type == 801`) |
| `VESTS` | **Vests & Rigging** | Chest rigs & plate carriers (`ItemInfo >> type == 701`) |
| `HEADGEAR` | **Headgear & Facewear** | Helmets, caps, hats (`type == 605`) & `CfgGlasses` goggles/masks |
| `ATTACHMENTS` | **Optics & Attachments** | Scopes, suppressors, lasers, bipods (`type in [101, 201, 301, 302]`) |
| `MEDICAL` | **Medical Supplies** | Vanilla FAKs/Medikits + ACE3/KAT medical classes (`ACE_fieldDressing`, `ACE_morphine`, `ACE_epinephrine`, `ACE_bloodIV*`, `ACE_tourniquet`, etc.) |
| `MISC` | **Tools, Radios & Misc** | NVGs, binoculars, rangefinders, toolkits, mine detectors, TFAR/ACRE radios, maps, compasses, watches |

### 2.2 Live Count Badges & Mass Telemetry
Each category row dynamically renders:
* Checkbox state (persisted in `profileNamespace` so a player's preferred looting preset survives across sessions/missions!).
* **Detected item count** in radius — e.g., `Weapons & Launchers (18)` / `Ammunition & Magazines (142)`. Categories with `0` detected items are auto-dimmed to reduce visual noise.
* **Source Summary Header:** e.g., `Scanned 15m Radius: 12 Ground Holders • 24 Casualties • 0 Vehicles`.
* **Capacity Forecast Bar:**
  - Displays current destination fill (`Current: 1,240 / 4,000`) + projected delta from currently checked categories (`Selected: +1,890 mass`) with color-coded warning if selection exceeds remaining container space (`#2ECC71` Fits Completely / `#F39C12` Partial Fit — Overflow Will Remain / `#E74C3C` Container Already Full).

### 2.3 Quick-Collect vs. Filtered GUI Workflow (Zero Friction!)
To ensure power users don't lose speed during hot combat looting, Faye & Mika recommend supporting **BOTH** interaction paths via CBA setting (`ivn_dumper_collectGuiMode`):
1. **Quick Collect (Instant / Direct):** Existing 1-click "Collect Nearby Cargo" action (uses either All or the player's last saved filter preset).
2. **Filtered Collect (GUI Dialog):** Dedicated sub-action / keybind `"Collect Nearby Cargo (Filter...)"` opening `RscDisplayCollectFilter`, OR setting `Always Open Filter GUI` in client CBA preferences.

---

## 3. UI/UX Layout Specification (Faye)

* **Design Language:** Glassmorphic tactical slate (`[0.08, 0.10, 0.13, 0.93]`), Signal Orange (`#FF8C00`) accent stripe matching `collect.pbo` branding, monochrome `\collect\ui\icon_collect_ca.paa` title icon.
* **Strict Layout Rules:**
  - Isolated `IDD 78700`, `IDCs 78701–78740` defined exclusively inside `addons/collect/config.cpp` (maintaining full standalone module isolation!).
  - Zero native synchronous dialogs (`window.alert` / `BIS_fnc_guiMessage` modal traps); all feedback rendered inline inside the dialog footer.
  - Preset bar at top: `[ ALL ]` `[ COMBAT LOOT (Weps+Ammo+Med+Att) ]` `[ AMMO & MED ONLY ]` `[ CLEAR ]`.
  - Bottom action bar: `[ COLLECT SELECTED (N items) ]` (Signal Orange `#FF8C00`) + `[ CANCEL ]` (Muted Red).

---

## 4. Modular Architecture & Integration Points

* **New / Updated Files in `addons/collect/`:**
  - `addons/collect/config.cpp` $\rightarrow$ Add `RscDisplayCollectFilter` (`IDD 78700`) and register `fn_scanCollectArea` & `fn_openCollectGUI`.
  - `addons/collect/functions/fn_scanCollectArea.sqf` $\rightarrow$ Read-only radius scan returning categorized item pools, counts, source breakdown, and mass totals (leverages `main\fn_getFilterDefinitions.sqf` and `main\fn_getItemMass.sqf`).
  - `addons/collect/functions/fn_openCollectGUI.sqf` $\rightarrow$ Dialog controller, live capacity forecast updater, preset buttons, `profileNamespace` checkbox persistence.
  - `addons/collect/functions/fn_processCollect.sqf` $\rightarrow$ Accept optional 2nd parameter `["_allowedCategories", []]` (empty array = collect all, preserving 100% backwards compatibility with existing callers!).
* **Partial-Loot Safety Invariant (Brea):**
  - When a player chooses e.g. `Weapons + Ammo` ONLY from dead bodies, `fn_processCollect` MUST ONLY remove the collected items/weapons from each corpse/holder and **NEVER strip unselected uniforms/vests/backpacks**! (Requires item-level selective removal on `Man` containers — `removeWeaponGlobal`, `removeMagazineGlobal`, `removeItemFromUniform/Vest/Backpack` — rather than blanket `removeAllItems`!)

---

## 5. Performance Guardrails (Mika)

* **80-Body Battlefield Stress Cap:** Scanning 80 corpses via recursive `everyContainer` + `weaponsItems` executes in ~15–40ms in unscheduled SQF.
  - Cache the scan result in a UI variable when opening the dialog so toggling checkboxes updates projected counts & mass in **< 0.5ms** without re-scanning the world.
  - Provide a manual `[ REFRESH SCAN ]` button in case bodies move or allies loot nearby items while the dialog is open.
  - Re-validate source existence (`!isNull _src`) at actual execution time after the progress bar finishes to prevent duplication races in multiplayer.
