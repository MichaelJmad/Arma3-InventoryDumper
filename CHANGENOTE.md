# INVENTORY DUMPER: LOGISTICS EDITION CHANGE NOTES: v2.1.0 (Build 1)

**Release Title:** The Logistics & Ammunition Overhaul  
**Release Date:** November 29, 2026  
**Target Platform:** Arma 3 (v2.0+)  
**Core Dependencies:** CBA_A3 (v3.15+)  
**Optional Dependencies:** ACE3 (v3.21.3+)  
**Author / Maintainer:** MichaelJMAD  

---

## 1. Executive Summary & Brand Evolution

**Inventory Dumper v2.1.0** marks the evolution of the mod into **Inventory Dumper: Logistics Edition**. In addition to ground dumping and area cargo collection, v2.1.0 introduces a comprehensive logistics suite: point-to-point container-to-container transfers, an incremental ammo repacking and belt deconstruction engine with zero-patch weapon mod support, a high-contrast aviation visual palette, and an enterprise multi-PBO modular architecture.

---

## 2. Major New Features & Enhancements

### 📦 Multi-PBO Modular Decomposition (Parity with ACE3 / CBA)
* **Binary Isolation:** The addon is now decomposed into 5 discrete `.pbo` components inside `@InventoryDumper/addons/`:
  * `main.pbo`: Shared macros, CBA settings, universal progress bar dispatcher, universal lock evaluator, and stringtable dictionary.
  * `dump.pbo`: The classic ground item dumping engine.
  * `collect.pbo`: Rebranded area loot collection engine (formerly vacuum).
  * `transfer.pbo`: Dual-engine container-to-container transfer suite (Walk-to-Deposit & Proximity Radius).
  * `ammo.pbo`: Tactical magazine repacking, belt deconstruction, caliber cross-loading, and custom GUI.
* **Standalone Release Ready:** Sub-components such as `ammo.pbo` can now be compiled and released as standalone mods (`@MagazineLogistics`) with zero refactoring.

---

### 🚚 Dual-Engine Container Transfer System
* **System A: Walk-to-Deposit (Point-to-Point Tagging):**
  * Walk up to Box or Vehicle A $\rightarrow$ Select `"Tag as Transfer Source"`.
  * Ephemeral 60-second transfer ticket with distance leash tethering (5m to 50m configurable).
  * **3D World-Space Marker (`Draw3D`):** Renders a tactical logistics cargo glyph and real-time distance readout (`Source: [NATO Ammo Box] (14m)`) floating directly over the tagged source container.
  * **3-Stage Color-Coded Tether Telemetry HUD:**
    * *Safe Zone (< 70% leash):* Clean Green (`#2ECC71`) / White.
    * *Caution Zone (70% - 89% leash):* Warning Amber (`#F39C12`).
    * *Critical Boundary Zone (>= 90% leash):* Pulsing Red (`#E74C3C`) with prompt: *"ALERT: Exiting leash range will cancel transfer!"*
  * Walk up to Box or Vehicle B $\rightarrow$ Select `"Transfer Cargo to Here"`.
  * Scaled progress bar moves cargo atomically between containers.
  * Includes explicit on-demand `"Cancel Transfer Tag"` action.
* **System B: Proximity Radius Transfer (Area Broadcast):**
  * Direct one-click transfer from source container into all valid, unlocked containers and vehicles within radius.
* **Independent Toggles:** Both System A and System B have discrete master CBA switches (`ivn_dumper_enableTransferWalk` and `ivn_dumper_enableTransferRadius`).

---

### 🎯 Ammo & Magazine Logistics Engine (`ammo.pbo`)
* **Belt-to-Mag Deconstruction:** Break down heavy vehicle or machine gun belts (100, 150, 200 rounds) into standard rifle magazines for carried weapons.
* **Cross-Platform Magazine Caliber Conversion (Feature 1b):** Pull bullets out of incompatible enemy magazines of the same caliber and repack them into your weapon's magazines (e.g. AKM 7.62x39 $\rightarrow$ AK-12; G36 5.56 $\rightarrow$ STANAG; 9mm SMG $\rightarrow$ pistol).
* **Container Proximity Sourcing (Field Armory within 2.0m):** When standing within 2 meters of any friendly ammunition cache, crate, or vehicle trunk, the GUI allows drawing rounds directly from the container's ammo stock without carrying heavy boxes into inventory.
* **One-Click Like-for-Like Combat Consolidation:** Fast context action (Scroll Menu, Keybind, or ACE self-interaction) that merges fragmented magazines of identical classes across Uniform, Vest, and Backpack into full magazines without opening the GUI.
* **Tracer Class-Variant Synthesis:** Deconstruct tracer belts into tracer rifle magazines, or synthesize 1:4 combat tracer / full tracer variants from mixed ammo pools.
* **Tactical Stance Modes (Bench vs. Combat):**
  * *Bench Repack Mode:* Activated when Crouching, Prone (`stance player in ["CROUCH", "PRONE"]`), or within 2m of a crate/vehicle. Slower, methodical execution with **100% round retention guaranteed**.
  * *Combat Repack Mode:* Activated when standing on foot. Runs 2x faster, with a slight configurable chance (default: 3%) to fumble and drop 1 round on the ground.
* **Lightweight Custom GUI (`RscDisplayAmmoRepack`):** Sleek glassmorphic dialog with Source Ammo list, Target Magazine cards, quantity stepper, real-time round budget telemetry, and a dynamic Bench Mode disclaimer banner.
* **Strict Ammo Conservation Invariant & Incremental Transaction Shield:**
  * $\sum \text{Output} + \text{Remainder} = \text{Input}$. Zero free ammo.
  * Interruption preserves the exact unspent round count in the source belt (e.g. 49 rounds remaining in 100-round belt).
* **Universal Zero-Patch Mod Support:** Dynamically evaluates `compatibleMagazines` + `CfgAmmo` ballistic inheritance + semantic caliber parsing (`5.56x45`, `7.62x39`, `7.62x51`, `9x19`, `.300`, `.338`, etc.). Supports RHS, CUP, NIArsenal, and 3CB on day one without compatibility patches.

---

### 🎨 Visual Systems & Interaction Polish
* **Aviation High-Contrast Palette:** Replaced low-contrast `#00CED1` (cyan) with an aviation amber/orange palette for high legibility across desert sand, water, and sky:
  * **Dump Actions:** `<t color='#FFBF00'>` (Tactical Amber)
  * **Collect Actions:** `<t color='#FF8C00'>` (Signal Orange)
  * **Transfer Actions:** `<t color='#FF6600'>` (Safety Tangerine)
  * **Ammo Repack Actions:** `<t color='#3498DB'>` (Logistics Blue)
  * **Cancel Tag:** `<t color='#A0A0A0'>` (Muted Slate)
* **Dynamic Tokenized Action Titles:**
  * Seated in Cabin: `Dump Vehicle Cargo` / `Collect Nearby Cargo to Vehicle`
  * Targeting Vehicle: `Dump Vehicle Cargo` / `Collect Nearby Cargo to Vehicle`
  * Targeting Storage Crate: `Dump Container Cargo` / `Collect Nearby Cargo to Container`
  * Targeting Dead Casualty: `Strip Casualty Equipment`
* **Styled HUD Progress Bar:** Upgraded fallback progress bar with structured HUD telemetry (`PuristaMedium` header, smooth Unicode block fill, and real-time percentage text).

---

### ⚖️ Universal Capacity Multiplier
* Added CBA setting `ivn_dumper_capacityMultiplier` (Range: `1.0x` to `10.0x`, Default: `2.0x`). Allows mod scripts to pack vehicles and logistics containers beyond restrictive vanilla engine limits for both vanilla and modded vehicles.

---

## 3. Configuration & CBA Settings Reference

| Setting | Variable Name | Default | Options / Range | Description |
| :--- | :--- | :--- | :--- | :--- |
| **Interaction Mode** | `ivn_dumper_interactionType` | `Auto (0)` | Auto, Scroll, ACE, Both, Hotkeys, Disabled | Delivery interface |
| **Honor Container Locks** | `ivn_dumper_ignoreLocked` | `true` | Boolean | Respects engine, ACE & Antistasi locks |
| **Interrupt on Action** | `ivn_dumper_interruptOnAction` | `true` | Boolean | Aborts progress on move > 1.5m, shot, or damage |
| **Enable Dump Module** | `ivn_dumper_enableDump` | `true` | Boolean | Master switch for ground dumping |
| **Enable Collect Module** | `ivn_dumper_enableCollect` | `true` | Boolean | Master switch for cargo collection |
| **Collect Radius** | `ivn_dumper_collectRadius` | `15` | `1m` – `50m` | Search radius for nearby loot |
| **Enable Transfer (Walk)** | `ivn_dumper_enableTransferWalk` | `true` | Boolean | Walk-to-deposit point-to-point transfer |
| **Enable Transfer (Radius)** | `ivn_dumper_enableTransferRadius`| `true` | Boolean | Bulk proximity radius transfer |
| **Transfer Leash Radius** | `ivn_dumper_transferRadius` | `25` | `5m` – `50m` | Max tether distance between containers |
| **Enable Capacity Override**| `ivn_dumper_enableCapacityOverride`| `true` | Boolean | Script capacity multiplier switch |
| **Capacity Multiplier** | `ivn_dumper_capacityMultiplier` | `2.0` | `1.0x` – `10.0x` | Cargo capacity expansion multiplier |
| **Enable Ammo Module** | `ivn_dumper_enableAmmoModule` | `true` | Boolean | Master switch for ammo repacking |
| **Enable Tactical Modes** | `ivn_dumper_enableTacticalModes` | `true` | Boolean | Enforces Bench vs Combat Repack modes |
| **Enforce Tracer Rules** | `ivn_dumper_strictTracerCheck` | `true` | Boolean | Requires tracer source for dedicated tracer mags |
| **Enable Transfer Sound** | `ivn_dumper_enableTransferSound` | `true` | Boolean (Client) | Plays gravel walking audio during cargo transfer |
| **Enable Ammo Sound** | `ivn_dumper_enableAmmoSound` | `true` | Boolean (Client) | Plays mag loading & combat fumble bullet drop audio |

---

## 4. Audio Credits & Acknowledgments

* **Freesound.com:** Magazine reload (`Bullet-MagReload.ogg`) and gravel walking (`Gravel-walking.ogg`) sound effects provided royalty-free via Freesound.com.
* **BigSoundBank.com:** Bullet drop (`bullet-drop.ogg`) sound effect provided royalty-free via BigSoundBank.com.
