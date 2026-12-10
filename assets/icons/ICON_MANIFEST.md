# Inventory Dumper: Logistics Edition — UI Icon Manifest & Animation Guide

**Staging Directory:** `projects/InventoryDumper/assets/icons/`  
**Style Standard:** Pure flat monochrome `#FFFFFF` RGB on true transparent alpha (`_ca` DXT5 `.paa`), zero color fringing. Because every pixel carries pure white RGB `(255, 255, 255)`, every static and animated icon tints cleanly via Arma 3 UI color arrays (`[r,g,b,a]`) or structured-text `<img color='#HEX' .../>`.

---

## 1. Static Hero Icons (`512x512` Power-of-Two)

Use these high-resolution static `.paa` textures for **ACE3 interaction menus**, **vanilla scroll menus**, `mod.cpp`, and static fallbacks.

| Module | Asset Stem | Files Included | Recommended Tint | Target Static Use Cases |
| :--- | :--- | :--- | :--- | :--- |
| **Dump / Mod Logo** | **`icon_inventory_dumper_ca`** | `.paa` (`DXT5`, 58 KB)<br>`.png` (`512x512` RGBA)<br>`.svg` | **Tactical Amber** `#FFBF00` *(untinted white for `mod.cpp`)* | `mod.cpp` (`logo`/`logoOver`/`logoSmall`), ACE3 & Scroll Dump actions (`Dump Container`, `Dump Vehicle`, `Strip Casualty`) |
| **Collect** | **`icon_collect_ca`** | `.paa` (`DXT5`, 56 KB)<br>`.png` (`512x512` RGBA)<br>`.svg` | **Signal Orange** `#FF8C00` | ACE3 & Scroll Collect actions (`Collect to Container`, `Collect to Vehicle`) |
| **Transfer** | **`icon_transfer_ca`** | `.paa` (`DXT5`, 48 KB)<br>`.png` (`512x512` RGBA)<br>`.svg` | **Safety Tangerine** `#FF6600` | ACE3 & Scroll Transfer actions (`Tag as Transfer Source`, `Transfer Cargo to Here`) |
| **Ammo / Reload** | **`icon_mag_reload_ca`** | `.paa` (`DXT5`, 45 KB)<br>`.png` (`512x512` RGBA)<br>`.svg` | **Tactical Emerald** `#2ECC71` | ACE3 & Scroll Ammo actions (`Ammo Repack GUI`, `Consolidate Magazines`), optional `RscDisplayAmmoRepack` header glyph |

---

## 2. Animated 4-Frame Sequences (`256x256` Power-of-Two)

Arma 3 `.paa` textures are static raster files (no native GIF/APNG support), so all four logistics modules include lightweight **4-frame sprite sequences** (~28–32 KB per frame; ~480 KB total across all 16 frames, with only 4 frames / ~120 KB active in VRAM at once).

Every 4-frame sequence is cropped to a **shared locked union bounding box** (and locked ground baseline for Transfer), guaranteeing **zero jitter, zero camera shift, and crisp pure-white `#FFFFFF` rendering** at `32px`–`64px` HUD scales.

| Module | Frame Files (`.paa` + `.png` + `.svg`, `256x256`) | Animation Choreography | Preview GIF |
| :--- | :--- | :--- | :--- |
| **Dump** | `icon_dumper_anim_01_ca.paa` .. `_04_ca.paa` | Upside-down crate shakes left/right with two downward jolts & flap swing while rifle, mag, and staggered cartridges pour out of the hollow cavity. | `preview_dumper_anim.gif` |
| **Collect** | `icon_collect_anim_01_ca.paa` .. `_04_ca.paa` | Twin curved arrows plunge inward while rifle, mag, and staggered cartridges drop inside the open crate (clipped behind front rim) with a grounded catch-bounce. | `preview_collect_anim.gif` |
| **Transfer** | `icon_transfer_walk_01_ca.paa` .. `_04_ca.paa` | Side-profile tactical soldier carrying pixel-locked military crate across a 4-phase stride loop (`Contact A → Passing A → Contact B → Passing B`) with subtle hip bob. | `preview_transfer_walk.gif` |
| **Ammo / Reload** | `icon_mag_reload_anim_01_ca.paa` .. `_04_ca.paa` | Seamless perpetual bullet conveyor feeding cartridges down the fan arc into the curved STANAG feed lips with arrow glide and tactile magazine seating thump. | `preview_mag_reload_anim.gif` |

* **Recommended Playback Rate:** **`6` FPS** (`~165ms` per frame): `floor (diag_tickTime * 6) % 4`.
* **Combined Live Preview:** Open `preview_all_4_animated.gif` to watch all four sequences running side-by-side in their palette colors, or `preview_all_4_anim_strips.png` to inspect all 16 frames at once.

---

## 3. Arma 3 UI Integration Matrix

| UI Surface | Animate? | Notes |
| :--- | :---: | :--- |
| **CBA Fallback Progress Bar** (`fn_progressBar.sqf`) | **Yes** | Runs per-frame PFH; pass the 4-frame array into `_icon` and render via `<img image='%1' size='1.35' color='%2'/>` in `titleText`. |
| **Tether Telemetry HUD PFH** (`fn_transferWalk.sqf`) | **Yes** | Runs every `0.1s` via `CBA_fnc_addPerFrameHandler`; cycles `icon_transfer_walk_01..04_ca.paa` next to tether distance readout. |
| **`Draw3D` Source Marker** (`fn_transferWalk.sqf`) | **Yes** | Runs every frame; pass current `icon_transfer_walk_0X_ca.paa` directly to `drawIcon3D`. |
| **Custom `RscTitles` Progress HUD** *(if added)* | **Yes** | Swap an `RscPicture` control via `ctrlSetText (_frames select _idx)`. |
| **ACE3 Progress Bar** (`ace_common_fnc_progressBar`) | **No** | ACE3's built-in progress bar renders plain text + bar only (no inline `<img>` inside its title unless paired with a separate `RscTitles` overlay). |
| **ACE3 Action Menu & Vanilla Scroll Menu** | **Static only** | Use the `512x512` static hero `.paa` icons (`icon_inventory_dumper_ca.paa`, `icon_collect_ca.paa`, `icon_transfer_ca.paa`, `icon_mag_reload_ca.paa`). Never loop `setUserActionText` on scroll menus. |

---

## 4. Reference SQF Integration Snippets

*(Assumes `.paa` files are placed in `addons/main/ui/` under `$PBOPREFIX$ = main`, yielding `\main\ui\...` paths.)*

### A. Centralized Frame Registry (e.g., `XEH_preInit.sqf` or `script_component.hpp`)
```sqf
GVAR(animIcons_dump) = [
    "\main\ui\icon_dumper_anim_01_ca.paa",
    "\main\ui\icon_dumper_anim_02_ca.paa",
    "\main\ui\icon_dumper_anim_03_ca.paa",
    "\main\ui\icon_dumper_anim_04_ca.paa"
];
GVAR(animIcons_collect) = [
    "\main\ui\icon_collect_anim_01_ca.paa",
    "\main\ui\icon_collect_anim_02_ca.paa",
    "\main\ui\icon_collect_anim_03_ca.paa",
    "\main\ui\icon_collect_anim_04_ca.paa"
];
GVAR(animIcons_transfer) = [
    "\main\ui\icon_transfer_walk_01_ca.paa",
    "\main\ui\icon_transfer_walk_02_ca.paa",
    "\main\ui\icon_transfer_walk_03_ca.paa",
    "\main\ui\icon_transfer_walk_04_ca.paa"
];
GVAR(animIcons_ammo) = [
    "\main\ui\icon_mag_reload_anim_01_ca.paa",
    "\main\ui\icon_mag_reload_anim_02_ca.paa",
    "\main\ui\icon_mag_reload_anim_03_ca.paa",
    "\main\ui\icon_mag_reload_anim_04_ca.paa"
];
```

### B. Polymorphic Icon Resolver for `fn_progressBar.sqf`
Add an optional `_icon` parameter (accepting either a static `STRING` path or a 4-frame `ARRAY`) and optional `_accentHex` (default `"#FFBF00"`):
```sqf
private _resolvedIcon = "";
if (_icon isEqualType []) then {
    private _cnt = count _icon;
    if (_cnt > 0) then {
        _resolvedIcon = _icon select (floor (diag_tickTime * 6) % _cnt);
    };
} else {
    if (_icon isEqualType "") then { _resolvedIcon = _icon; };
};

private _iconMarkup = if (_resolvedIcon != "") then {
    format ["<img image='%1' size='1.35' color='%2'/> ", _resolvedIcon, _accentHex]
} else {
    ""
};

private _hudText = format [
    "%1<t font='PuristaMedium' size='1.15' color='%2'>%3</t><br/><t font='LucidaConsoleB' size='0.9' color='#2ECC71'>%4</t><t font='LucidaConsoleB' size='0.9' color='#555555'>%5</t> <t font='PuristaBold' size='1.0' color='#FFFFFF'>%6%%</t>",
    _iconMarkup,
    _accentHex,
    _title,
    _filled,
    _empty,
    _percent
];
```

### C. Animated `Draw3D` Marker & Tether HUD (`addons/transfer/functions/fn_transferWalk.sqf`)
```sqf
// Inside Draw3D Mission Event Handler:
private _walkFrames = missionNamespace getVariable [QGVAR(animIcons_transfer), []];
private _iconPath = if (count _walkFrames > 0) then {
    _walkFrames select (floor (diag_tickTime * 6) % (count _walkFrames))
} else {
    "\main\ui\icon_transfer_ca.paa"
};

drawIcon3D [
    _iconPath,
    _color,
    _pos,
    1.15,
    1.15,
    0,
    _text,
    2,
    0.038,
    "PuristaMedium"
];
```

---

## 5. PBO Deployment & Packaging Guardrails

* **Centralized PBO Layout (Recommended):** Copy all `20` `*_ca.paa` files (`4` static heroes + `16` animated frames) into `addons/main/ui/` (prefix `main` → `\main\ui\...`). Since `main.pbo` is required by all sub-modules, no missing-texture errors can occur if a server omits individual sub-PBOs.
* **Standalone `@MagazineLogistics` Packaging:** If packaging `ammo.pbo` standalone without `main.pbo`, also copy `icon_mag_reload_ca.paa` and `icon_mag_reload_anim_01..04_ca.paa` into `addons/ammo/ui/`.
* **Do NOT Pack Into PBOs:** Keep `preview_*.png`, `preview_*.gif`, `*.svg`, `*.png`, and `ICON_MANIFEST.md` strictly inside `assets/icons/` (only `*_ca.paa` belongs inside `.pbo` addons; `mod.cpp` can reference `.paa` or `.png`).
