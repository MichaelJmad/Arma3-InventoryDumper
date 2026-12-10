# RELEASE PACKAGING STANDARD: Inventory Dumper Ecosystem

> **Document Code:** REL-STD-001  
> **Scope:** `Arma3-InventoryDumper` (Flagship Mod + Mission Template) & `Arma3-InventoryDumper-MissionPatcher` (Standalone Patcher Sub-Project)  
> **Trigger Phrase (AI-Runnable SOP):** *"Go ahead and update our release package"* / *"Cut a release for vX.Y.Z"*  
> **Status:** AUTHORITATIVE RELEASE SPECIFICATION (WPS)  
> **Last Updated:** 2026-12-10

---

## 1. Purpose & Three-Package Architecture

Every official release of **Inventory Dumper: Logistics Edition** produces **three separate, self-contained ZIP distributions** plus **cryptographic verification manifests** and **standardized Release Notes**. Separating the three packages ensures:
1. **Players & Modded Servers** download a lean ~1.35 MB signed Arma 3 mod without carrying a 20 MB Python `.exe`.
2. **The Mission Patcher** automatically pulls the newest `MissionTemplate` payload from GitHub Releases whenever the mod updates—admins never need to re-download the `.exe` just to get new mod fixes.
3. **Server Admins ("Little Timmy")** download the standalone `.exe` once and re-run it whenever a new mod version ships.

| Package # | Release Filename | Host GitHub Repository | Target Audience |
| :--- | :--- | :--- | :--- |
| **Package 1** | `InventoryDumper_vX.Y.Z.zip` | `MichaelJmad/Arma3-InventoryDumper` (+ Steam Workshop) | Players & modded servers running `-mod=@InventoryDumper` |
| **Package 2** | `InventoryDumper_MissionTemplate_vX.Y.Z.zip` + `payload_manifest.json` | `MichaelJmad/Arma3-InventoryDumper` (GitHub Releases Asset) | Auto-fetched by Mission Patcher AND manual mission-makers |
| **Package 3** | `InventoryDumper_MissionPatcher_vX.Y.Z_win64.zip` | `MichaelJmad/Arma3-InventoryDumper-MissionPatcher` | Server admins patching Antistasi / Wasteland / Liberation / custom `.pbo` missions |

---

## 2. Mandatory Pre-Release Gates (Execute In Order)

Before building ANY ZIP or cutting ANY GitHub Release, execute all 5 gates without skipping:

### Gate 1 — Backup Snapshot Gate
Run the workspace backup engine before modifying versions, packing PBOs, or staging releases:
```powershell
powershell -ExecutionPolicy Bypass -File K:\Projects\Arma\Scripts\backup.ps1
```
Confirm a fresh timestamped `.zip` exists in `K:\Projects\Arma\backups\`.

### Gate 2 — Version Synchronization
Verify that semantic version `X.Y.Z` and integer `build` match identically across:
* `projects/InventoryDumper/docs/INVD-VERSION.json`
* `projects/InventoryDumper/docs/INVENTORYDUMPER-VERSION.json`
* `projects/InventoryDumper/docs/VERSION.json`
* `projects/InventoryDumper/CHANGENOTE.md` & `@InventoryDumper/CHANGENOTE.txt`
* `projects/InventoryDumper-MissionPatcher/version.json` *(when Package 3 also increments)*

### Gate 3 — Security, Amnesia & Cleanliness Audit
Verify **ZERO** violations across all staged release files:
* **ZERO private keys** (`*.biprivatekey`) anywhere inside any ZIP or Git repository.
* **ZERO third-party binaries** (`docs/maps/maps.pbo`, `docs/maps/core.pbo`, etc.).
* **ZERO prohibited strings** (AI tool names, internal team/persona names, or dev scratchpads) inside any shipped source file, `mod.cpp`, `README.md`, `CHANGENOTE.txt`, `payload_manifest.json`, or `RELEASE_NOTES`.
* **Valid BI Signatures:** Every `.pbo` inside `@InventoryDumper\addons\` has a freshly generated matching `.pbo.InventoryDumper.bisign` signed by `shared\keys\InventoryDumper.biprivatekey`, and `keys\InventoryDumper.bikey` matches that authority.

### Gate 4 — Automated Verification Tests
* Confirm all 5 flagship PBOs (`main`, `dump`, `collect`, `transfer`, `ammo`) pack cleanly via `Scripts/pack_invd.py` with valid `.bisign` files.
* Confirm mission template export (`Scripts/pack_invd.py --export-mission-template`) passes static validation (zero leading-`\` addon paths, zero `CfgPatches` self-checks, self-contained `Invd_Rsc*` UI classes, zero bare `class Rsc*`, both `<Original>` + `<English>` stringtable tags).
* When packaging the Mission Patcher (Package 3), confirm `pytest` passes 100% of unit & PBO integration tests before compiling the PyInstaller `.exe`.

### Gate 5 — Staging Output Directory
Stage all release artifacts into an isolated, git-ignored directory:
```text
projects/InventoryDumper/release/vX.Y.Z/
├── InventoryDumper_vX.Y.Z.zip
├── InventoryDumper_MissionTemplate_vX.Y.Z.zip
├── payload_manifest.json
├── InventoryDumper_MissionPatcher_vX.Y.Z_win64.zip   (when Patcher ships/updates)
├── SHA256SUMS.txt
└── RELEASE_NOTES_vX.Y.Z.md
```

---

## 3. Exact Package Contents & Build Steps

### Package 1: Flagship Mod (`InventoryDumper_vX.Y.Z.zip`)
1. Run `python K:\Projects\Arma\Scripts\pack_invd.py` to compile and sign all 5 PBOs into `projects/InventoryDumper/@InventoryDumper/addons/`.
2. Sync `mod.cpp`, `meta.cpp`, `README.md`, `CHANGENOTE.md` -> `CHANGENOTE.txt`, `LICENSE`, `icon_inventory_dumper_ca.paa`, `inventorydumper.png`, and `keys/InventoryDumper.bikey` into `@InventoryDumper/`.
3. Zip `@InventoryDumper/` **preserving the top-level `@InventoryDumper/` folder** inside the archive:

```text
InventoryDumper_vX.Y.Z.zip
└── @InventoryDumper/
    ├── addons/
    │   ├── main.pbo       + main.pbo.InventoryDumper.bisign
    │   ├── dump.pbo       + dump.pbo.InventoryDumper.bisign
    │   ├── collect.pbo    + collect.pbo.InventoryDumper.bisign
    │   ├── transfer.pbo   + transfer.pbo.InventoryDumper.bisign
    │   └── ammo.pbo       + ammo.pbo.InventoryDumper.bisign
    ├── keys/
    │   └── InventoryDumper.bikey
    ├── mod.cpp
    ├── meta.cpp
    ├── icon_inventory_dumper_ca.paa
    ├── inventorydumper.png
    ├── README.md
    ├── CHANGENOTE.txt
    └── LICENSE
```

---

### Package 2: Mission Template Payload (`InventoryDumper_MissionTemplate_vX.Y.Z.zip` + `payload_manifest.json`)
1. Run `python K:\Projects\Arma\Scripts\pack_invd.py --export-mission-template` to generate the self-contained mission payload (`invd\`).
2. Package into `InventoryDumper_MissionTemplate_vX.Y.Z.zip` with exact top-level layout:

```text
InventoryDumper_MissionTemplate_vX.Y.Z.zip
├── invd/
│   ├── cfgFunctions.hpp         # Native preInit=1 / postInit=1 under isolated tag ivn_mis
│   ├── script_component.hpp
│   ├── invd_settings.sqf        # Default 27-setting declarative table
│   ├── functions/               # All converted mission SQF + vanilla PFH shim + fn_exportSettings.sqf
│   ├── ui/                      # dialogs.hpp (Invd_Rsc*), hud.hpp (RscTitleIvnMisProgressBar), 21x *.paa
│   ├── sounds/                  # Bullet-MagReload.ogg, bullet-drop.ogg, Gravel-walking.ogg
│   └── stringtable_package.xml  # <Package name="InventoryDumper"> with <Original> + <English>
├── README_MANUAL_INSTALL.md     # Plain-English manual drop-in steps for Eden/mission makers
├── CHANGENOTE.txt
└── LICENSE
```

3. Generate **`payload_manifest.json`** immediately beside the ZIP (read by `InventoryDumper-MissionPatcher`'s `payload_updater.py`):

```json
{
  "schema_version": "1.0",
  "invd_version": "X.Y.Z",
  "invd_build": 10,
  "release_date_utc": "YYYY-MM-DDTHH:MM:SSZ",
  "zip_filename": "InventoryDumper_MissionTemplate_vX.Y.Z.zip",
  "zip_sha256": "<64-char lowercase hex sha256 of InventoryDumper_MissionTemplate_vX.Y.Z.zip>",
  "zip_size_bytes": 1412000,
  "file_count": 56,
  "min_patcher_version": "1.0.0",
  "changelog_summary": "Short 1-sentence summary shown in the Mission Patcher update pill."
}
```

---

### Package 3: Standalone Mission Patcher (`InventoryDumper_MissionPatcher_vX.Y.Z_win64.zip`)
1. From `projects/InventoryDumper-MissionPatcher/`, run `pytest` and verify 100% pass.
2. Refresh the bundled offline baseline payload snapshot inside the patcher build staging directory using the latest verified `InventoryDumper_MissionTemplate_vX.Y.Z.zip`.
3. Build the standalone Windows executable via `python build_exe.py` (PyInstaller `--onefile --windowed`).
4. Package into `InventoryDumper_MissionPatcher_vX.Y.Z_win64.zip`:

```text
InventoryDumper_MissionPatcher_vX.Y.Z_win64.zip
└── InventoryDumper_MissionPatcher/
    ├── InventoryDumper_MissionPatcher.exe
    ├── config.json                  # Points to MichaelJmad/Arma3-InventoryDumper GitHub Releases API
    ├── README_MISSION_PATCHER.md    # Zero-jargon "Little Timmy" user guide
    ├── CHANGENOTE.txt
    └── LICENSE
```

---

### Checksums File (`SHA256SUMS.txt`)
Generate using PowerShell `Get-FileHash -Algorithm SHA256` (or Python `hashlib.sha256`) covering all generated artifacts:
```text
<sha256>  InventoryDumper_vX.Y.Z.zip
<sha256>  InventoryDumper_MissionTemplate_vX.Y.Z.zip
<sha256>  payload_manifest.json
<sha256>  InventoryDumper_MissionPatcher_vX.Y.Z_win64.zip
```

---

## 4. Standardized Release Notes Template (`RELEASE_NOTES_vX.Y.Z.md`)

Every release MUST include a populated `RELEASE_NOTES_vX.Y.Z.md` following this exact structure (clean, plain English, zero internal meta-tags):

```markdown
# Inventory Dumper: Logistics Edition — vX.Y.Z (Build N)

**Release Date:** YYYY-MM-DD  
**Arma 3 Compatibility:** v2.12+ (64-bit, SP / MP / Dedicated Servers)

---

## Which Download Do I Need?

| If you are... | Download This |
| :--- | :--- |
| **A player or modded server host** running `-mod=` | **`InventoryDumper_vX.Y.Z.zip`** *(or subscribe on Steam Workshop)* |
| **A server host who wants zero extra client mods** (Antistasi, Wasteland, Liberation, custom missions) | **`InventoryDumper_MissionPatcher_vX.Y.Z_win64.zip`** *(automatically pulls the newest mission payload!)* |
| **A mission maker embedding scripts manually in Eden** | **`InventoryDumper_MissionTemplate_vX.Y.Z.zip`** |

---

## Highlights
* *(2–4 plain-English bullet points summarizing headline additions or fixes)*

## Detailed Changes
### Added
* ...
### Fixed
* ...
### Changed
* ...

## Upgrade & Re-Patching Notes
* **Mod Users:** Replace `@InventoryDumper` (or let Steam Workshop auto-update). Public signing key `InventoryDumper.bikey` is unchanged unless noted.
* **Patched Mission Servers (Antistasi / Wasteland / Liberation):** Simply open your existing **Mission Patcher** — it will automatically download the new `vX.Y.Z` mission template from GitHub! Re-patch your mission and upload the refreshed `.pbo` to `mpmissions/` (your Antistasi campaign save stays completely intact).

## SHA-256 Checksums
```text
<paste SHA256SUMS.txt contents here>
```

## Credits & Acknowledgments
* **Author:** MichaelJMAD
* **Community Credit:** Special thanks to **NutzMcKracken** for inspiring the zero-client-mod server workflow and optional server-key sideloading guidance.
* **Audio Credits:** Magazine reload & gravel walking sounds courtesy of Freesound.com (royalty-free); bullet drop sound courtesy of BigSoundBank.com (royalty-free).
```

---

## 5. GitHub & Steam Workshop Publishing Commands

1. **Publish Flagship Mod + Mission Template Release (`MichaelJmad/Arma3-InventoryDumper`):**
   ```powershell
   gh release create vX.Y.Z `
     --repo MichaelJmad/Arma3-InventoryDumper `
     --title "Inventory Dumper: Logistics Edition vX.Y.Z (Build N)" `
     --notes-file "K:\Projects\Arma\projects\InventoryDumper\release\vX.Y.Z\RELEASE_NOTES_vX.Y.Z.md" `
     "K:\Projects\Arma\projects\InventoryDumper\release\vX.Y.Z\InventoryDumper_vX.Y.Z.zip" `
     "K:\Projects\Arma\projects\InventoryDumper\release\vX.Y.Z\InventoryDumper_MissionTemplate_vX.Y.Z.zip" `
     "K:\Projects\Arma\projects\InventoryDumper\release\vX.Y.Z\payload_manifest.json" `
     "K:\Projects\Arma\projects\InventoryDumper\release\vX.Y.Z\SHA256SUMS.txt"
   ```
   > **CRITICAL:** `payload_manifest.json` and `InventoryDumper_MissionTemplate_vX.Y.Z.zip` MUST remain attached to the `latest` release on `MichaelJmad/Arma3-InventoryDumper` so `InventoryDumper-MissionPatcher` auto-discovers them!

2. **Publish Mission Patcher Release (`MichaelJmad/Arma3-InventoryDumper-MissionPatcher` — whenever the patcher `.exe` changes):**
   ```powershell
   gh release create vP.Q.R `
     --repo MichaelJmad/Arma3-InventoryDumper-MissionPatcher `
     --title "Inventory Dumper Mission Patcher vP.Q.R" `
     --notes-file "K:\Projects\Arma\projects\InventoryDumper\release\vX.Y.Z\RELEASE_NOTES_vX.Y.Z.md" `
     "K:\Projects\Arma\projects\InventoryDumper\release\vX.Y.Z\InventoryDumper_MissionPatcher_vP.Q.R_win64.zip" `
     "K:\Projects\Arma\projects\InventoryDumper\release\vX.Y.Z\SHA256SUMS.txt"
   ```

3. **Steam Workshop Sync:** Push the compiled `@InventoryDumper` directory via `Scripts/ArmaModBuilder.py` (or Arma 3 Tools `Publisher.exe`) using the matching `CHANGENOTE.txt` summary.
