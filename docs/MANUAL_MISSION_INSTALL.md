# Inventory Dumper: Logistics Edition — Manual Mission Install Guide (v2.1.0, Build 9)

Use this guide if you want to drop **Inventory Dumper** directly into an Eden Editor mission folder without using the automated Mission Patcher utility.

---

## What Is Included in `invd\`?

* **All 5 Logistics Modules:** Ground Dump, Area & Casualty Collect, Container Transfer (Walk-to-Deposit & Proximity Radius), Capacity Override, and Magazine Repack / Consolidation.
* **Works With OR Without `@CBA_A3` & `@ACE3`:** Automatically uses CBA Addon Options, keybinds, and ACE Interaction menus when loaded—and seamlessly falls back to vanilla scroll actions and a built-in scheduler on pure-vanilla servers.
* **Safe Alongside `@InventoryDumper`:** If a player already has the `@InventoryDumper` Workshop mod loaded, the mission copy detects it and steps aside automatically with zero errors or duplicate menus.
* **Zero `CfgSounds` or `init.sqf` Edits Required:** Custom icons, glassmorphic HUD, MagRepack dialog, and royalty-free sounds are 100% self-contained.

---

## Step 1 — Copy the `invd` Folder Into Your Mission

Copy the entire `invd\` folder into your mission root directory (right beside `mission.sqm`):

```text
YourMission.Altis\
├── mission.sqm
├── description.ext
└── invd\
    ├── cfgFunctions.hpp
    ├── script_component.hpp
    ├── invd_settings.sqf
    ├── stringtable_package.xml
    ├── functions\
    ├── ui\
    └── sounds\
```

---

## Step 2 — Add 3 `#include` Lines to `description.ext`

### Option A: Your mission does NOT have `CfgFunctions` or `RscTitles` yet
Open (or create) `description.ext` in your mission root and paste:

```cpp
#include "invd\ui\dialogs.hpp"

class CfgFunctions {
    #include "invd\cfgFunctions.hpp"
};

class RscTitles {
    #include "invd\ui\hud.hpp"
};
```

### Option B: Your mission ALREADY defines `class CfgFunctions` or `class RscTitles`
Never declare a second duplicate `class CfgFunctions` or `class RscTitles` block (Arma 3 will refuse to load). Instead:
1. Add `#include "invd\ui\dialogs.hpp"` once at the root level of `description.ext`.
2. Paste `#include "invd\cfgFunctions.hpp"` **inside** your existing `class CfgFunctions { ... };` block, just before its closing `};`.
3. Paste `#include "invd\ui\hud.hpp"` **inside** your existing `class RscTitles { ... };` block, just before its closing `};`.

### Multiplayer Note: Missions with Strict `CfgRemoteExec` (`mode = 1`)
If your mission defines `class CfgRemoteExec` with `mode = 1;` (whitelist mode, common in Liberation/Wasteland), add this single line inside `class CfgRemoteExec >> class Functions` so server-owned dead AI bodies strip cleanly:

```cpp
class ivn_mis_fnc_stripUnit { allowedTargets = 0; };
```

*(Missions with `mode = 2` or no `CfgRemoteExec` need no change. Missions with `mode = 0` automatically fall back to a safe server event handler.)*

---

## Step 3 — Optional: Merge `stringtable.xml`

Inventory Dumper ships an automatic English fallback inside SQF, so menus work even if you skip this step. If you want full stringtable integration:
* **No existing `stringtable.xml`:** Copy `invd\stringtable_package.xml` to your mission root and rename it to `stringtable.xml`.
* **Existing `stringtable.xml`:** Copy the `<Package name="InventoryDumper"> ... </Package>` section from `invd\stringtable_package.xml` and paste it just before `</Project>` in your mission's `stringtable.xml`.

---

## Step 4 — Optional: Customize Server Settings (`invd\invd_settings.sqf`)

All **24 server logistics rules** and **3 default client preferences** live in `invd\invd_settings.sqf`:
* You can edit the `true`/`false` and numeric values directly in any text editor (keep the 2-tuple bracket structure intact), **OR**
* Tune your sliders in-game using `@InventoryDumper` + CBA Addon Options, run `[] call ivn_dumper_fnc_exportSettings;` (or `[] call ivn_mis_fnc_exportSettings;` inside a patched mission) from the Debug Console, copy the exported text, and save it as `invd\invd_settings.sqf`.

---

## Credits & Acknowledgments

* **Author:** MichaelJMAD
* **Contributors:** Captain Mike (`CPTMike197`)
* **Community Credit:** Special thanks to **NutzMcKracken** for inspiring the zero-client-mod server workflow and optional server-key sideloading approach.
* **Audio Credits:** Magazine reload (`Bullet-MagReload.ogg`) and gravel walking (`Gravel-walking.ogg`) audio courtesy of Freesound.com (royalty-free); bullet drop (`bullet-drop.ogg`) audio courtesy of BigSoundBank.com (royalty-free).
