# Inventory Dumper: Logistics Edition

A modular, multiplayer-safe Arma 3 battlefield logistics suite for rapid ground dumping, localized area loot collection, container-to-container cargo transfers, and tactical magazine repacking.

[![Arma 3](https://img.shields.io/badge/Arma%203-v2.12%2B-2ECC71)](https://arma3.com/)
[![Version](https://img.shields.io/badge/Version-2.1.0%20(Build%209)-3B8ED0)](docs/INVD-VERSION.json)
[![License: MIT](https://img.shields.io/badge/License-MIT-E5C07B)](LICENSE)

---

## Key Features

* **Modular 5-PBO Architecture:** Split into `main.pbo`, `dump.pbo`, `collect.pbo`, `transfer.pbo`, and `ammo.pbo` so server admins can run the full suite or deploy only the modules they want.
* **Smart Ground Dumping (`dump.pbo`):** Recursively unpacks containers (backpacks, vests, uniforms), strips weapon attachments and chambered magazines cleanly, and supports casualties, vehicles, and storage crates.
* **Area Loot Collection (`collect.pbo`):** Sweeps loose ground piles, dead casualties (`allDeadMen`), and optionally nearby unlocked containers into a vehicle or crate with live `setMaxLoad` capacity synchronization, best-fit packing, and zero-loss corpse overflow handling.
* **Dual-Engine Container Transfer (`transfer.pbo`):**
  * **Walk-to-Deposit:** Tag a source container, walk to a destination with a 3D world-space icon and 3-stage color-coded leash telemetry HUD, and transfer cargo cleanly.
  * **Proximity Radius Transfer:** Bulk-transfer cargo directly to unlocked containers within a configurable radius.
* **Ammo & Magazine Logistics (`ammo.pbo`):**
  * Belt-to-magazine deconstruction and cross-platform caliber conversion across vanilla and modded weapons (RHS, CUP, 3CB, NIArms) with zero compatibility patches required.
  * Container proximity sourcing (Field Armory within 2m), one-click like-for-like magazine consolidation, Bench vs. Combat stance modes, strict round conservation, and infantry/tracer target filtering.
* **ACE3, Vanilla Scroll & CBA Keybind Parity:** Full ACE3 interaction support with automatic vanilla scroll-menu fallback, configurable CBA Addon Options, unassigned CBA hotkeys, custom 6 FPS animated progress bar HUD, and immersive royalty-free logistics audio with client-side mute toggles.
* **Universal Lock Protection:** Respects vanilla vehicle locks, `lockedInventory`, ACE vehicle locks, and Antistasi lock variables (`isLocked`, `A3A_locked`).

---

## Installation

### Option 1: Standard Mod (`-mod=@InventoryDumper`)
1. Subscribe via Steam Workshop or download `InventoryDumper_vX.Y.Z.zip` from [GitHub Releases](https://github.com/MichaelJmad/Arma3-InventoryDumper/releases).
2. Extract `@InventoryDumper` into your Arma 3 directory and enable `@CBA_A3` + `@InventoryDumper` in the Arma 3 Launcher.
3. For dedicated servers with `verifySignatures = 2`, copy `keys/InventoryDumper.bikey` into the server's `keys/` folder.

### Option 2: Optional Client Sideloading (Server Key Whitelist)
Want players to optionally run `@InventoryDumper` on your server without requiring everyone to subscribe? Copy `keys/InventoryDumper.bikey` into your server's `keys/` directory.

### Option 3: Zero-Client-Mod Server Setup (Mission-Embedded)
Hosting a server where players should not have to download any extra mod (such as **Antistasi Ultimate**, **Antistasi Community**, **A3Wasteland**, **KP Liberation**, **Invade & Annex**, or custom Eden missions)?
* Use the companion **[Inventory Dumper Mission Patcher](tools/mission_patcher/README.md)** (downloaded as a separate standalone ZIP from [GitHub Releases](https://github.com/MichaelJmad/Arma3-InventoryDumper/releases) — it automatically pulls the latest mission template payload from this repository's Releases!).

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
├── mod.cpp                  # Arma 3 mod metadata
├── CHANGENOTE.md            # Full release changelog
└── LICENSE                  # MIT License
```

---

## Building & Release Packaging

Official releases produce three separate distributions (Flagship Mod ZIP, Mission Template Payload ZIP + `payload_manifest.json`, and the standalone Mission Patcher ZIP). See [docs/RELEASE_PACKAGING_GUIDE.md](docs/RELEASE_PACKAGING_GUIDE.md) for the complete packaging checklist and release verification gates.

---

## Credits & Acknowledgments

* **Author:** MichaelJMAD
* **Community Credit:** Special thanks to **NutzMcKracken** for inspiring the zero-client-mod server workflow and optional server-key sideloading approach.
* **Audio Credits:** Magazine reload and gravel walking sound effects provided royalty-free via [Freesound.com](https://freesound.com); bullet drop sound effect provided royalty-free via [BigSoundBank.com](https://bigsoundbank.com).

---

## License

Licensed under the [MIT License](LICENSE).
