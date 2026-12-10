# Inventory Dumper: Logistics Edition

A modular, multiplayer-safe Arma 3 battlefield logistics suite for rapid ground dumping, localized area loot collection, container-to-container cargo transfers, and tactical magazine repacking.

[![Arma 3](https://img.shields.io/badge/Arma%203-v2.12%2B-2ECC71)](https://arma3.com/)
[![Version](https://img.shields.io/badge/Version-2.1.0%20(Build%209)-3B8ED0)](docs/INVD-VERSION.json)
[![Steam Workshop](https://img.shields.io/badge/Steam%20Workshop-3630690023-1b2838)](https://steamcommunity.com/sharedfiles/filedetails/?id=3630690023)
[![License: MIT](https://img.shields.io/badge/License-MIT-E5C07B)](LICENSE)

---

## Key Features

* **Modular 5-PBO Architecture:** Split into `main.pbo`, `dump.pbo`, `collect.pbo`, `transfer.pbo`, and `ammo.pbo` so server admins can run the full suite, toggle individual systems off in settings, or deploy only the PBOs they want.
* **Smart Ground Dumping (`dump.pbo`):** Recursively unpacks containers (backpacks, vests, uniforms), strips weapon attachments and chambered magazines cleanly onto the ground, and supports casualties, vehicles, and storage crates.
* **Area Loot Collection (`collect.pbo`):** Sweeps loose ground piles, dead casualties (`allDeadMen`), and optionally nearby unlocked containers into a vehicle or crate with live `setMaxLoad` capacity synchronization, best-fit packing, MP-safe corpse stripping, and zero-loss corpse overflow handling.
* **Dual-Engine Container Transfer (`transfer.pbo`):**
  * **Walk-to-Deposit:** Tag a source container, walk to a destination with a 3D world-space icon and 3-stage color-coded leash telemetry HUD (Green / Amber / Red), and deposit cargo atomically.
  * **Proximity Radius Transfer:** Bulk-transfer cargo directly to unlocked containers within a configurable radius.
* **Ammo & Magazine Logistics (`ammo.pbo`):**
  * Belt-to-magazine deconstruction and cross-platform caliber conversion across vanilla and modded weapons (RHS, CUP, 3CB, NIArms) with zero compatibility patches required.
  * Smart infantry-firearm allowlist (blocks vehicle minigun belts and AT missiles/rockets), live source-driven caliber & strict tracer target filtering, container proximity sourcing (Field Armory within 2m), one-click like-for-like magazine consolidation, Bench vs. Combat stance modes, and strict round conservation.
* **ACE3, Vanilla Scroll & CBA Keybind Parity:** Full ACE3 interaction support with automatic vanilla scroll-menu fallback, unassigned CBA hotkeys, custom glassmorphic 6 FPS animated progress bar HUD, and immersive royalty-free logistics audio with client-side mute toggles.
* **Universal Lock Protection:** Respects vanilla vehicle locks, `lockedInventory`, ACE vehicle locks, and Antistasi lock variables (`isLocked`, `A3A_locked`).

---

## Installation

### Option 1: Standard Mod (`-mod=@InventoryDumper`)
1. Subscribe on the **[Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3630690023)** or download `InventoryDumper_vX.Y.Z.zip` from **[GitHub Releases](https://github.com/MichaelJmad/Arma3-InventoryDumper/releases)**.
2. Extract `@InventoryDumper` into your Arma 3 directory and enable `@CBA_A3` + `@InventoryDumper` in the Arma 3 Launcher.
3. For dedicated servers with `verifySignatures = 2`, copy `keys/InventoryDumper.bikey` into the server's `keys/` directory.

### Option 2: Optional Client Sideloading (Server Key Whitelist)
Want players to optionally run `@InventoryDumper` on your server without forcing everyone to subscribe? Copy `keys/InventoryDumper.bikey` into your server's `keys/` directory.

### Option 3: Zero-Client-Mod Server Setup (Mission Patcher & Separate Mission Template)
Hosting a server where players should not have to download any extra mod (such as **Antistasi Ultimate**, **Antistasi Community**, **A3Wasteland**, **KP Liberation**, **Invade & Annex**, or custom Eden missions)? To keep the Steam Workshop `@InventoryDumper` download lean, both zero-client-mod options are distributed separately via **[GitHub Releases](https://github.com/MichaelJmad/Arma3-InventoryDumper/releases)**:
* **Easiest (No Coding — Automated GUI/CLI):** Download **`InventoryDumper_MissionPatcher_v1.0.0_win64.zip`** ([User Guide](tools/mission_patcher/README.md)) — automatically pulls the latest verified mission payload from GitHub Releases and patches Antistasi or standard mission `.pbo` files safely in 4 clicks.
* **Manual Drop-In (Eden / Mission Makers):** Download **`InventoryDumper_MissionTemplate_vX.Y.Z.zip`** from GitHub Releases and follow our step-by-step **[Manual Mission Template Install Guide](docs/MANUAL_MISSION_INSTALL.md)**.

---

## Complete Settings Reference (Full Mod & Mission-Embedded Package)

Every module, timer, interaction style, and audio/HUD option can be individually enabled, disabled, or tuned.

### How Settings Work Across Deployment Modes
* **Full Mod (`-mod=@InventoryDumper` + `@CBA_A3`):** Configure live in-game via **`ESC -> Options -> Addon Options -> Inventory Dumper: Logistics Edition`** (or via your server's `cba_settings.sqf`). Settings marked **Server** apply globally across the server/mission; settings marked **Client** are individual player preferences.
* **Mission-Embedded / Mission Patcher Package (Zero Client Mods):** Uses the **exact same 27 settings** stored cleanly inside `invd\invd_settings.sqf` (without modifying Antistasi's or your mission's `cba_settings.sqf`). Tune settings in-game with CBA and run `[] call ivn_dumper_fnc_exportSettings;` to export your exact server table straight into the Mission Patcher or manual template!
  * **With `@CBA_A3` on server:** All 27 settings still appear in `Addon Options`, pre-populated with your mission's baked defaults.
  * **Pure-Vanilla Server (No `@CBA_A3`):** All 24 server rules and 3 client defaults load automatically at mission start with zero mods required.

### 1. General & Interaction

| Setting | Variable Name | Default | Options / Range | Scope | What It Does |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Interaction Mode** | `ivn_dumper_interactionType` | `Auto (0)` | `0: Auto`, `1: Scroll Only`, `2: ACE Only`, `3: Both`, `4: Hotkeys Only`, `5: Disabled` | Server | Controls how players access actions. `Auto` uses ACE3 when loaded and automatically falls back to the vanilla scroll wheel otherwise. |
| **Honor Container Locks** | `ivn_dumper_ignoreLocked` | `true` | `true` / `false` | Server | Blocks dumping, collecting, and transferring on locked vehicles, `lockedInventory` crates, ACE-locked vehicles, and Antistasi locked boxes (`isLocked`, `A3A_locked`). |
| **Interrupt on Movement / Damage** | `ivn_dumper_interruptOnAction` | `true` | `true` / `false` | Server | Immediately cancels active actions if the player moves away, changes stance, fires a weapon, or takes damage. |
| **Use Custom Tactical Progress Bar HUD** | `ivn_dumper_useCustomProgressBar` | `true` | `true` / `false` | Client | Displays the glassmorphic progress bar with 6 FPS animated module icons. Disable to fall back to ACE3's default progress bar when ACE3 is loaded. |

### 2. Timing & Interruption

| Setting | Variable Name | Default | Range | Scope | What It Does |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Base Dump Duration (Seconds)** | `ivn_dumper_dumpDuration` | `3.0` | `0` – `30s` | Server | Fixed dump time when scaling is OFF, or starting base duration before scaling is added. |
| **Enable Scaled Dump Timing** | `ivn_dumper_enableDumpScaling` | `true` | `true` / `false` | Server | Dynamically increases dump duration based on total cargo item count. |
| **Enable Scaled Collect Timing** | `ivn_dumper_enableCollectScaling` | `true` | `true` / `false` | Server | Dynamically increases collection duration based on nearby ground piles, bodies, and containers. |
| **Time per Ground Weapon Holder (s)** | `ivn_dumper_timeGround` | `0.5` | `0` – `5s` | Server | Extra seconds added per loose ground item pile swept during collection. |
| **Time per Casualty Body (s)** | `ivn_dumper_timeBody` | `1.5` | `0` – `10s` | Server | Extra seconds added per dead casualty swept during collection. |
| **Time per Container / Vehicle (s)** | `ivn_dumper_timeVehicle` | `3.0` | `0` – `15s` | Server | Extra seconds added per nearby unlocked crate or vehicle swept during collection. |
| **Maximum Duration Cap (Seconds)** | `ivn_dumper_maxDuration` | `30.0` | `1` – `60s` | Server | Hard upper time ceiling so large dumps, collections, transfers, or repacks never exceed this limit. |

### 3. Dump Module

| Setting | Variable Name | Default | Range | Scope | What It Does |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Enable Dump Module** | `ivn_dumper_enableDump` | `true` | `true` / `false` | Server | Master switch to enable or completely disable all ground dumping & casualty stripping actions and keybinds. |

### 4. Collect Module

| Setting | Variable Name | Default | Range | Scope | What It Does |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Enable Collect Module** | `ivn_dumper_enableCollect` | `true` | `true` / `false` | Server | Master switch to enable or completely disable all area loot collection actions and keybinds. |
| **Collection Radius (Meters)** | `ivn_dumper_collectRadius` | `15` | `1` – `50m` | Server | Search radius around the destination container or vehicle when sweeping loot. |
| **Collect Ground Holders** | `ivn_dumper_collectGround` | `true` | `true` / `false` | Server | Includes loose ground weapon holders and dropped items during collection. |
| **Collect Dead Casualties** | `ivn_dumper_collectBodies` | `true` | `true` / `false` | Server | Strips weapons, gear, and cargo from dead casualties within radius during collection. |
| **Collect Other Vehicles / Crates** | `ivn_dumper_collectVehicles` | `false` | `true` / `false` | Server | Also pulls cargo out of other nearby unlocked vehicles and storage crates. |

### 5. Transfer Module

| Setting | Variable Name | Default | Range | Scope | What It Does |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Enable Transfer (Walk-to-Deposit)** | `ivn_dumper_enableTransferWalk` | `true` | `true` / `false` | Server | Master switch for point-to-point "Tag as Transfer Source" -> walk -> deposit transfers. |
| **Enable Transfer (Proximity Radius)** | `ivn_dumper_enableTransferRadius` | `true` | `true` / `false` | Server | Master switch for direct bulk transfers to all nearby unlocked containers in radius. |
| **Transfer Leash Radius (Meters)** | `ivn_dumper_transferRadius` | `25` | `5` – `50m` | Server | Max tether distance allowed between source and destination containers (and range for Proximity Transfer). |
| **Enable Cargo Transfer Walking Sound** | `ivn_dumper_enableTransferSound` | `true` | `true` / `false` | Client | Plays gravel walking footsteps while transferring cargo between containers (stops immediately on completion or abort). |

### 6. Capacity Override

| Setting | Variable Name | Default | Range | Scope | What It Does |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Enable Capacity Multiplier** | `ivn_dumper_enableCapacityOverride` | `true` | `true` / `false` | Server | Master switch allowing Inventory Dumper to scale container/vehicle capacity beyond stock values and synchronize Arma's inventory bar (`setMaxLoad`). |
| **Capacity Multiplier** | `ivn_dumper_capacityMultiplier` | `2.0` | `1.0x` – `10.0x` | Server | Storage multiplier applied to vanilla and modded vehicles and storage boxes. |

### 7. Ammo & Magazine Logistics

| Setting | Variable Name | Default | Range | Scope | What It Does |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Enable Ammo Logistics Module** | `ivn_dumper_enableAmmoModule` | `true` | `true` / `false` | Server | Master switch for the Ammo Repack & Belting dialog, cross-platform caliber conversion, and one-click consolidation. |
| **Enable Tactical Stance Modes** | `ivn_dumper_enableTacticalModes` | `true` | `true` / `false` | Server | Enforces Bench Mode (Crouch, Prone, or within 2m of a crate/vehicle: 100% round retention) vs. Combat Mode (standing on foot: 2x faster with a 3% fumble chance). |
| **Enforce Tracer Ammunition Rules** | `ivn_dumper_strictTracerCheck` | `true` | `true` / `false` | Server | Requires a compatible tracer source to pack dedicated full-tracer magazines (and hides unavailable tracer targets). Disable to let standard ball ammo pack tracer magazines of the same caliber. |
| **Enable Magazine Repack & Drop Sounds** | `ivn_dumper_enableAmmoSound` | `true` | `true` / `false` | Client | Plays magazine loading audio while repacking/consolidating and bullet drop audio on Combat Mode fumbles (stops immediately on completion or abort). |

### 8. Configurable CBA Keybindings
Configure under **`Options -> Controls -> Configure Addons -> Inventory Dumper: Logistics Edition`** *(all unassigned by default)*:
* **Dump Inventory** (`ivn_dumper_key_dump`)
* **Collect Inventory** (`ivn_dumper_key_collect`)
* **Transfer Inventory** (`ivn_dumper_key_transfer`)
* **Ammo Repack Dialog** (`ivn_dumper_key_ammoRepack`)
* **Quick Magazine Consolidate** (`ivn_dumper_key_consolidate`)

---

## Third-Party Mod Support Policy

Inventory Dumper is built to dynamically detect and work with a wide variety of community mods—including **RHS**, **CUP**, **3CB**, **NIArms**, **ACE3**, **Antistasi Ultimate / Community**, and **KP Liberation**—without requiring dedicated compatibility patches.

However, please understand that **supporting a wide range of mods does not mean we can guarantee support for every third-party mod**. Investigating unique third-party configs, custom inventory frameworks, or non-standard weapon/ammo definitions takes significant development time. Compatibility requests are always welcome via our [Issue Tracker](https://github.com/MichaelJmad/Arma3-InventoryDumper/issues) (please include your Arma 3 version, mod version, and Steam Workshop link) and will be evaluated on a best-effort basis.

---

## Repository Structure

```text
Arma3-InventoryDumper/
├── addons/
│   ├── main/                # Core engine, CBA settings, progress HUD, lock & capacity utilities
│   ├── dump/                # Ground dumping & attachment stripping
│   ├── collect/             # Area loot collection & casualty sweeping
│   ├── transfer/            # Walk-to-deposit & proximity radius transfers
│   └── ammo/                # Magazine repack GUI, caliber engine & combat consolidation
├── tools/
│   └── mission_patcher/     # Standalone Mission Patcher sub-project (GUI .exe + CLI)
├── keys/                    # Public InventoryDumper.bikey (private keys are never committed)
├── assets/                  # Source icon assets & Workshop artwork
├── docs/                    # Blueprints, feature pipeline, decision ledger & release SOP
├── .github/ISSUE_TEMPLATE/  # Structured Bug Report, Mod Compat & Feature Request forms
├── mod.cpp                  # Arma 3 mod metadata
├── CHANGENOTE.md            # Full release changelog
└── LICENSE                  # MIT License
```

---

## Building & Release Packaging

Official releases produce three separate distributions attached to this repository's GitHub Releases (Flagship Mod ZIP, Mission Template Payload ZIP + `payload_manifest.json`, and the standalone Mission Patcher ZIP). See [docs/RELEASE_PACKAGING_GUIDE.md](docs/RELEASE_PACKAGING_GUIDE.md) for the complete packaging checklist and verification gates.

---

## Credits & Acknowledgments

* **Author:** MichaelJMAD
* **Contributors:** Captain Mike (`CPTMike197`)
* **Community Credit:** Special thanks to **NutzMcKracken** for inspiring the zero-client-mod server workflow and optional server-key sideloading guidance.
* **Audio Credits:** Magazine reload and gravel walking sound effects provided royalty-free via [Freesound.com](https://freesound.com); bullet drop sound effect provided royalty-free via [BigSoundBank.com](https://bigsoundbank.com).

---

## License

Licensed under the [MIT License](LICENSE).
