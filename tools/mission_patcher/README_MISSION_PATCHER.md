# Inventory Dumper — Mission Patcher

> **Author:** MichaelJMAD  
> **Repository:** [MichaelJmad/Arma3-InventoryDumper](https://github.com/MichaelJmad/Arma3-InventoryDumper)

Add **Inventory Dumper: Logistics Edition** directly into your Arma 3 mission `.pbo` so **players joining your server do not have to download Inventory Dumper from Steam Workshop at all**.

* **No coding or Python required.** Double-click `InventoryDumper_MissionPatcher.exe` and follow 4 simple screens.
* **100% safe for your original files.** Your original mission `.pbo` or Steam Workshop Antistasi mod is **never** edited or overwritten. This tool always creates a brand-new patched copy.
* **Full features & automatic payload updates.** Keeps Dump, Collect, Transfer, Magazine Repack, all 21 custom icons and animations, all 3 custom sounds, and both ACE3 and Vanilla scroll-wheel menus. Automatically pulls the latest verified mission payload from [GitHub Releases](https://github.com/MichaelJmad/Arma3-InventoryDumper/releases) (with built-in offline cache fallback).

---

## What Does This Tool Actually Do?

Think of an Arma 3 mission `.pbo` file like a **sealed shipping box**. Whenever a player connects to your server, Arma 3 automatically sends them a copy of that mission box.

Normally, Inventory Dumper lives in a *separate* Steam Workshop mod box, so every player has to subscribe before joining.

**This patcher puts everything in one box:**

1. It makes a **brand-new copy** of your mission box (leaving your original completely untouched).
2. It opens the copy and neatly tucks Inventory Dumper's scripts, icons, and sounds inside.
3. It seals the copy back up under a clean Arma-safe name (for example: `Antistasi_ID_Altis.Altis.pbo`).
4. You upload that new file into your server's `mpmissions` folder and paste the ready-made `server.cfg` snippet the app hands you.

### What Stays the Same vs. One Small Difference

* **Everything players use stays the same:** Ground Dumping, Area Loot Collection, Walk-to-Deposit & Proximity Transfers, the Magazine Repack & Caliber Conversion GUI, all custom icons/animations, and all custom sound effects work identically—with or without `@CBA_A3` or `@ACE3`.
* **One small difference on pure-vanilla servers (no `@CBA_A3`):** If your server does not load `@CBA_A3` (like pure-vanilla Wasteland or Invade & Annex), players use the server's baked defaults instead of seeing a personal CBA Addon Options menu. On `@CBA_A3` servers (like Antistasi Ultimate), both admins and players still keep live `Addon Options` and CBA keybinds!

---

## 5-Step Quick-Start Guides

Pick the path that matches your server:

### Path 1: I'm Running Antistasi or Antistasi Ultimate

Works with **Antistasi Ultimate**, **Antistasi - The Mod (Community)**, and **Antistasi Plus**.

1. **Open the app and pick Antistasi.** Double-click `InventoryDumper_MissionPatcher.exe`. In Step 1, click your auto-detected Antistasi card (or click **Browse Mission `.pbo`** and select `maps.pbo` / `a3a_maps.pbo`).
2. **Search and select your map.** Type your terrain name in the search box (for example: `Altis`, `Tanoa`, `Malden`, or `Livonia`) and click it.
3. **Keep the safe defaults in Step 2.** Leave Output Suffix as `_ID` (previewing `Antistasi_ID_Altis.Altis.pbo`) and keep the default save folder (`Desktop\Patched_Missions\`). Click **Continue →**.
4. **Click Patch Mission Now in Step 3.** The app checks every file, bundles Antistasi's shared mission headers safely, and builds your new `.pbo` in seconds.
5. **Upload to your server and play.**
   * Click **Open Folder** and upload the new `.pbo` into your server's `mpmissions` folder.
   * Click **Copy `server.cfg` Snippet** and paste it into your `server.cfg`.
   * **Keep your Antistasi mod loaded on the server as usual** — you just do not need `@InventoryDumper`!
   * **Your campaign saves stay 100% safe:** The patcher preserves Antistasi's `missionGroup`, so existing Altis/Tanoa campaign saves load normally with zero progress lost.

> **When Antistasi updates on Steam:** Simply re-open the patcher and re-patch your map — your campaign saves remain intact!

---

### Path 2: I'm Running Wasteland, Liberation, Invade & Annex, or My Own Mission `.pbo`

Works with **A3Wasteland**, **KP Liberation / Liberation RX**, **Invade & Annex**, **Hearts & Minds**, **Direct Action**, and custom **Eden Editor** missions (both `.pbo` files and unpacked mission folders).

1. **Pick your mission.** Open `InventoryDumper_MissionPatcher.exe`. Click a local mission from the detected list, or click **Browse Mission `.pbo`** / **Browse Mission Folder** (pick the folder containing `mission.sqm`).
2. **Check your new filename in Step 2.** Leave `_ID` as the suffix (for example: `KP_Liberation_Altis_ID.Altis.pbo`) and confirm your save folder. Click **Continue →**.
3. **Review the green checks and click Patch Mission Now.** The patcher safely handles compressed PBOs, strict `CfgRemoteExec` whitelists, and existing `stringtable.xml` files automatically.
4. **Upload the new `.pbo`.** Click **Open Folder** and upload your new `.pbo` into your server's `mpmissions` folder.
5. **Update `server.cfg` and restart.** Click **Copy `server.cfg` Snippet**, paste it into your server config (or pick the new mission in your host's panel), and restart your server!

---

## How to Use Your Own Custom Settings

Want to change timers, collection radius, capacity multiplier, or disable a specific module? You can bake your exact settings right into the mission—**without ever touching Antistasi's or your mission's `cba_settings.sqf`**.

1. **Tune your settings inside Arma 3.** Launch Arma 3 (Singleplayer or Eden Editor) with `@InventoryDumper` and `@CBA_A3`. Open **`ESC → Options → Addon Options → Inventory Dumper: Logistics Edition`** and adjust the sliders the way you want.
2. **Export your settings in one click.** Open the Arma 3 Debug Console and run:
   ```sqf
   [] call ivn_dumper_fnc_exportSettings;
   ```
   A clean text window opens with your settings already selected. In Singleplayer or Eden Editor it copies to your clipboard automatically; in Multiplayer press **`Ctrl+A`** then **`Ctrl+C`**.
3. **Paste directly—or save as a file.**
   * **Fastest way:** In Step 2 of the Mission Patcher, click **Paste from Clipboard**.
   * **File way (Notepad tip):** Paste into Notepad, click **File → Save As**, set **"Save as type"** to **`All Files (*.*)`** (important—otherwise Windows secretly saves it as `invd_settings.sqf.txt`!), and save as `invd_settings.sqf`.
4. **Confirm the green badge and patch.** In Step 2, click **Browse `invd_settings.sqf`** (if you saved a file) and confirm you see the green **"Valid settings"** badge. The patcher validates every setting safely and bakes it into `invd\invd_settings.sqf`.

> **Bonus Tip — Optional Client Sideloading (`.bikey` Whitelisting):**  
> Want players to optionally load `@InventoryDumper` from Steam Workshop (for example, to use their own saved client keybinds) while everyone else joins with zero extra mods? Simply copy **`InventoryDumper.bikey`** into your server's **`keys\`** folder!
> * Players **without** the mod automatically run the version embedded inside your patched mission.
> * Players **with** `@InventoryDumper` loaded automatically use their Workshop mod while the mission copy steps aside silently—zero conflicts, zero duplicate scroll menus, and CBA automatically syncs your server's 24 rules to both groups!

---

## What If Something Goes Wrong?

If the patcher ever shows an Amber or Red card, it explains the problem in plain English and gives you a button to fix it. Here is a quick translator for common Arma 3 terms you might see:

| Term You Might See | What It Means in Plain English | How to Fix It |
| :--- | :--- | :--- |
| **`CfgRemoteExec` (`mode = 0` or `1`)** | Your mission blocks or whitelists network commands (common in Wasteland and Liberation) to stop cheaters. | Handled automatically! For `mode = 1`, the patcher whitelists the corpse-strip helper safely; for `mode = 0`, it switches to a safe server-side fallback without weakening your security. |
| **`#include` file not found** *(e.g. `..\missionDescription\master.hpp`)* | Antistasi maps reference shared header files outside the map folder, and Linux servers care about uppercase vs. lowercase names. | Keep **Option B (Recommended Default)** enabled in Step 2 — the patcher bundles the tiny ~9 KB headers directly inside your mission with Linux-safe exact casing. |
| **`LZSS compression` (`Cprs`)** | Some community missions (like A3Wasteland or Liberation) shrink files inside the `.pbo` to save space. | Handled automatically! The patcher unpacks Bohemia LZSS archives cleanly and verifies checksums before patching. |
| **`stringtable.xml` warning or blank text** | Your mission already has a text-translation file, or its XML has a small formatting typo. | Your mission's briefings and shops are never overwritten. Even if a mission's XML is broken, Inventory Dumper falls back to a built-in dictionary so menus never appear blank. |
| **`server.cfg` `template` name** | Arma 3 splits mission filenames at the dot (`Name.Map.pbo`) and requires leaving `.pbo` **off** inside `server.cfg`. | Always use the app's **Copy `server.cfg` Snippet** button (e.g., `template = "Antistasi_ID_Altis.Altis";`) and never add extra periods into the mission name. |
| **`WinError 32` / "File in use"** | Windows locked the `.pbo` file because Arma 3, the Arma Launcher, or your local dedicated server still has it open. | Close Arma 3 / stop your local server, make sure you are saving to `Desktop\Patched_Missions\` (not inside Steam Workshop), and click **Retry Check**. |
| **Duplicate scroll actions or double progress bar** | Seen only with older un-isolated mission scripts when a player also runs the Workshop mod. | Already prevented! The mission payload uses an isolated namespace (`ivn_mis`) and automatically yields whenever `@InventoryDumper` is loaded on a player's client. |

> **Need help on Discord or GitHub?** Click **Save Debug Report** on Step 3 or Step 4. It automatically scrubs your Windows username and sensitive paths so it is safe to share publicly.

---

## Headless Server CLI Quick Reference

Running a dedicated Linux or Windows game server box without a desktop GUI? The exact same patcher supports full headless automation via `--cli`:

```bash
# 1. List all maps inside an Antistasi map pack
python main.py --cli --source "C:\Arma3\@Antistasi Ultimate\addons\maps.pbo" --list-maps

# 2. Patch Antistasi Ultimate (Altis) with default Option B bundling
python main.py --cli ^
  --source "C:\Arma3\@Antistasi Ultimate\addons\maps.pbo" ^
  --map "Antistasi_Altis.Altis" ^
  --output-dir "C:\Arma3Server\mpmissions" ^
  --overwrite

# 3. Patch a standalone mission with custom exported settings & save a debug report
python main.py --cli ^
  --source "C:\Missions\KP_Liberation_Altis.Altis.pbo" ^
  --output-dir "C:\Arma3Server\mpmissions" ^
  --settings "C:\Configs\invd_settings.sqf" ^
  --report-out "C:\Logs\patch_report.txt"

# 4. Patch completely offline using a local payload folder
python main.py --cli ^
  --source "C:\Missions\MyMission.Stratis.pbo" ^
  --output-dir "C:\Output" ^
  --payload-dir "C:\InventoryDumper\mission_template\invd" ^
  --offline

# 5. Cleanly unpatch / restore an already-patched mission into a brand-new copy
python main.py --cli ^
  --source "C:\Arma3Server\mpmissions\MyMission_ID.Altis.pbo" ^
  --output-dir "C:\Output" ^
  --unpatch
```

### CLI Flag Reference

| Flag | Description |
| :--- | :--- |
| `--cli` | Run in headless command-line mode (omit to launch the desktop GUI). |
| `--source PATH` | Source mission `.pbo`, unpacked mission folder, or Antistasi map pack `.pbo`. |
| `--output-dir PATH` | Destination folder for the brand-new patched `.pbo` (never targets Workshop). |
| `--map NAME` | Map folder or terrain name for multi-map packs (e.g., `Antistasi_Altis.Altis` or `Altis`). |
| `--suffix TEXT` | Output suffix inserted into the mission stem (default: `_ID`). |
| `--settings PATH` | Optional path to an exported `invd_settings.sqf` file. |
| `--include-mode` | `bundle_option_b` *(default, self-contained)* or `vfs_prefix_option_a` *(experimental)*. |
| `--payload-dir PATH` | Optional local `invd/` payload directory override. |
| `--overwrite` | Allow atomically replacing an existing output `.pbo` with the same name. |
| `--keep-unpacked` | Also save a sibling unpacked mission folder alongside the `.pbo`. |
| `--offline` | Skip GitHub Releases checks and use cached or bundled payload only. |
| `--unpatch` | Cleanly remove Inventory Dumper from a patched mission into a new copy. |
| `--report-out PATH` | Write a privacy-redacted diagnostics report `.txt` file. |
| `--list-maps` | List every map inside a multi-map `.pbo` and exit. |

Exit codes: `0` on success, `1` on any fatal diagnostic or argument error.

---

## Building From Source (Contributors)

```bash
cd tools/mission_patcher
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# Launch desktop wizard from source
python main.py

# Build standalone Windows executable -> dist/InventoryDumper_MissionPatcher.exe
python build_exe.py
```

---

## Credits & Acknowledgments

* **Author:** MichaelJMAD
* **Contributors:** Captain Mike (`CPTMike197`)
* **Community Credit:** Special thanks to **NutzMcKracken** (Steam Workshop) for inspiring the zero-client-mod server deployment workflow and optional server-key (`.bikey`) client sideloading guidance.
* **Audio Credits:** Magazine reload and gravel walking sound effects provided royalty-free via [Freesound.com](https://freesound.com); bullet drop sound effect provided royalty-free via [BigSoundBank.com](https://bigsoundbank.com).

---

## License

Licensed under the [MIT License](../../LICENSE).
