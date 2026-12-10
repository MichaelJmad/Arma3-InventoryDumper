# Inventory Dumper — Mission Patcher

> **Project Status:** Initialized (v1.0 Architecture Finalized — Implementation Starting Soon)  
> **Repository:** [MichaelJmad/Arma3-InventoryDumper](https://github.com/MichaelJmad/Arma3-InventoryDumper) (`tools/mission_patcher/`)

Add **Inventory Dumper: Logistics Edition** directly into any Arma 3 mission `.pbo` so **players on your server do not have to download or enable Inventory Dumper from Steam Workshop at all**.

* **No coding required.** Designed as a simple 4-step Windows app (`InventoryDumper_MissionPatcher.exe`) — no Python install needed.
* **100% safe for your original files.** Your original mission `.pbo` or Steam Workshop Antistasi mod is **never** edited or overwritten. This tool always creates a brand-new patched copy.
* **Always up to date.** Automatically pulls the latest verified mission payload from [Arma3-InventoryDumper Releases](https://github.com/MichaelJmad/Arma3-InventoryDumper/releases) (with automatic offline cache fallback). When Inventory Dumper updates, just re-run the patcher!
* **Full experience included.** Keeps Dump, Collect, Transfer, Magazine Repack, all 21 custom icons & animations, custom audio, and both Vanilla Scroll & ACE3 menus.

---

## What Does This Tool Actually Do?

Think of an Arma 3 mission `.pbo` file like a **sealed shipping box**. Whenever a player joins your server, Arma 3 automatically sends them a copy of that mission box.

Normally, Inventory Dumper lives in a *separate* Steam Workshop mod box, which means every player has to subscribe before joining.

**This patcher puts everything in one box:**
1. It makes a **brand-new copy** of your mission box (leaving your original untouched).
2. It opens the copy and neatly tucks Inventory Dumper's scripts, icons, and sounds inside.
3. It seals the copy back up under a new Arma-safe name (for example: `Antistasi_ID_Altis.Altis.pbo`).
4. You upload that new file into your server's `mpmissions` folder and paste the ready-made `server.cfg` line the app gives you.

Every player who joins your server gets Inventory Dumper automatically — **with zero extra mod downloads**.

---

## Supported Missions

* **Antistasi Variants (Native Support):** *Antistasi Ultimate*, *Antistasi - The Mod (Community)*, and *Antistasi Plus* — auto-detects your Steam Workshop maps pack, lets you pick any map (Altis, Tanoa, Malden, Livonia, etc.), bundles shared mission headers safely, and preserves your existing Antistasi campaign saves!
* **Standard Standalone Missions:** *A3Wasteland*, *KP Liberation / Liberation RX*, *Invade & Annex*, *Hearts & Minds*, *Direct Action*, and custom Eden Editor `.pbo` files or unpacked mission folders.
* **Other Multi-Mission Mod Packs:** Supported with an automatic heads-up banner advising you to test locally before deploying live.

---

## Planned 4-Step Workflow

1. **Pick Your Mission or Antistasi Mod** — Click your auto-detected Antistasi install (and search for your map) or browse to any `.pbo` / mission folder.
2. **Customize Options *(Optional)*** — Safe defaults are pre-filled (previewing `Antistasi_ID_Altis.Altis.pbo`). Optionally drop in an `invd_settings.sqf` exported from Arma 3 to bake your server's exact settings into the mission.
3. **Pre-Flight Check & Patch** — Plain-English Green / Amber / Red safety checks explain any issue clearly with step-by-step fixes (zero cryptic crashes).
4. **Upload & Play** — Click **Open Folder**, upload the new `.pbo` to `mpmissions`, click **Copy `server.cfg` Snippet**, and restart your server!

---

## Development Setup (Contributors)

```bash
cd tools/mission_patcher
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and the full planning blueprint in [../../docs/concepts/ARCH-PLAN-002_MISSION_PATCHER_BLUEPRINT.md](../../docs/concepts/ARCH-PLAN-002_MISSION_PATCHER_BLUEPRINT.md).

---

## Credits & Acknowledgments

* **Author:** MichaelJMAD
* **Community Credit:** Special thanks to **NutzMcKracken** for inspiring the zero-client-mod server workflow and optional server-key sideloading guidance.

---

## License

Licensed under the [MIT License](../../LICENSE).
