"""Exhaustive INVD-DIAG-* diagnostic catalog and redacted support report exporter.

Centralizes every structured diagnostic emitted across all six stages of the
patching pipeline (`PREFLIGHT`, `INSPECT`, `EXTRACT`, `CONFIG`, `PACK`,
`POSTFLIGHT`) so that GUI cards, CLI logs, and saved debug reports always speak
clear, plain English without leaking sensitive user paths or credentials.

Safety Guarantee:
    All exported diagnostic reports pass through strict privacy redaction
    (scrubbing Windows user profile directories, SteamID64 identifiers, and
    password/token patterns) before being returned or written to disk.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import datetime as _dt
import platform
import re
import sys
from pathlib import Path
from typing import Any, Optional

from core.models import DiagnosticItem, Severity


class _SafeFormatDict(dict[str, Any]):
    """Dictionary wrapper that preserves unresolved `{placeholder}` tokens."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


# Complete diagnostic catalog covering stages 0..5:
# 001-008 (Pre-Flight), 101-112 (Inspect), 201-205 (Extract),
# 301-315 & 320-321 (Config & Settings), 401-402 (Pack), 501-507 (Post-Flight).
DIAGNOSTIC_CATALOG: dict[str, dict[str, Any]] = {
    # ------------------------------------------------------------------
    # Stage 0: Pre-Flight (001-008)
    # ------------------------------------------------------------------
    "INVD-DIAG-001": {
        "stage": "PREFLIGHT",
        "severity": Severity.FATAL,
        "title": "Mission File Missing or Locked",
        "what_happened": "The selected mission file or folder could not be opened for reading.",
        "why_it_matters": "Arma 3 or a running dedicated server locks open `.pbo` files on Windows (WinError 32), preventing safe reading.",
        "how_to_fix": "Verify the file still exists and close Arma 3 or your local server before clicking Retry.",
        "recovery_action": "retry_check",
    },
    "INVD-DIAG-002": {
        "stage": "PREFLIGHT",
        "severity": Severity.FATAL,
        "title": "Not Enough Free Disk Space",
        "what_happened": "The destination drive does not have enough free space to stage and seal a new mission copy.",
        "why_it_matters": "Running out of disk space mid-pack would abort the build and leave your server without a valid file.",
        "how_to_fix": "Free up disk space on the target drive or choose a different output folder.",
        "recovery_action": "pick_different_folder",
    },
    "INVD-DIAG-003": {
        "stage": "PREFLIGHT",
        "severity": Severity.FATAL,
        "title": "Protected Output Location Blocked",
        "what_happened": "The chosen save folder is inside a protected zone (Steam Workshop, a mod `addons` folder, or the original source path).",
        "why_it_matters": "Writing into Steam Workshop or a signed `@Mod\\addons` folder can get wiped by Steam updates, break `.bisign` signatures, or overwrite your original file.",
        "how_to_fix": "Choose a safe folder such as Desktop\\Patched_Missions or your server's `mpmissions` directory.",
        "recovery_action": "pick_different_folder",
    },
    "INVD-DIAG-004": {
        "stage": "PREFLIGHT",
        "severity": Severity.FATAL,
        "title": "Output File Already Exists",
        "what_happened": "A mission file with the exact same output name already exists in the chosen folder.",
        "why_it_matters": "Safe Mode prevents accidentally replacing an existing patched mission unless you confirm.",
        "how_to_fix": "Change the output filename/suffix, pick another folder, or enable overwrite mode.",
        "recovery_action": "enable_overwrite",
    },
    "INVD-DIAG-005": {
        "stage": "PREFLIGHT",
        "severity": Severity.FATAL,
        "title": "Invalid Arma 3 Mission Filename",
        "what_happened": "The requested output filename violates Arma 3's `<MissionName>.<WorldName>.pbo` single-dot naming rule.",
        "why_it_matters": "Spaces, special characters, or extra dots in a mission `.pbo` name break Arma 3's map loader and `server.cfg` rotation.",
        "how_to_fix": "Use only letters, numbers, underscores, and hyphens in the mission name (keeping exactly one dot before the map world name).",
        "recovery_action": None,
    },
    "INVD-DIAG-006": {
        "stage": "PREFLIGHT",
        "severity": Severity.WARNING,
        "title": "Mission Name Automatically Cleaned for Arma 3",
        "what_happened": "Extra dots, spaces, or special characters in the mission stem were replaced with underscores.",
        "why_it_matters": "Arma 3 splits mission filenames on `.` to determine the map world; extra dots can prevent servers from loading the mission.",
        "how_to_fix": "No action needed — use the cleaned filename shown in the preview and copy the generated `server.cfg` snippet.",
        "recovery_action": None,
    },
    "INVD-DIAG-007": {
        "stage": "PREFLIGHT",
        "severity": Severity.FATAL,
        "title": "Mission Payload Integrity Check Failed",
        "what_happened": "The bundled or cached Inventory Dumper mission payload is missing required files or failed its SHA-256 verification.",
        "why_it_matters": "Patching with an incomplete or corrupted payload would produce a broken mission with missing scripts or icons.",
        "how_to_fix": "Re-download the latest Mission Template payload or reinstall the patcher package.",
        "recovery_action": "retry_check",
    },
    "INVD-DIAG-008": {
        "stage": "PREFLIGHT",
        "severity": Severity.WARNING,
        "title": "Live Payload Update Unavailable — Using Offline Fallback",
        "what_happened": "Could not fetch or verify the latest mission payload from GitHub Releases; falling back to local cache or bundled snapshot.",
        "why_it_matters": "You can still patch missions offline right away, though newer Inventory Dumper releases won't be pulled until internet access resumes.",
        "how_to_fix": "Check your internet connection later or place a verified `mission_template` folder in the local cache.",
        "recovery_action": None,
    },
    # ------------------------------------------------------------------
    # Stage 1: Inspect (101-112)
    # ------------------------------------------------------------------
    "INVD-DIAG-101": {
        "stage": "INSPECT",
        "severity": Severity.FATAL,
        "title": "Encrypted PBO / EBO Cannot Be Patched",
        "what_happened": "The selected file is an encrypted `.ebo` archive or uses the Bohemia `Encr` (`0x456e6372`) packing method.",
        "why_it_matters": "Encrypted official DLC or protected archives cannot be legally or technically unpacked by third-party tools.",
        "how_to_fix": "Select a standard unencrypted `.pbo` mission, unpacked mission folder, or Antistasi map pack.",
        "recovery_action": None,
    },
    "INVD-DIAG-102": {
        "stage": "INSPECT",
        "severity": Severity.FATAL,
        "title": "Unsupported PBO Packing Method",
        "what_happened": "An entry inside the source `.pbo` uses an unknown compression or packing four-character code.",
        "why_it_matters": "Only standard uncompressed (`0x0`) and Bohemia LZSS (`Cprs` / `0x43707273`) PBO entries can be safely extracted.",
        "how_to_fix": "Repack the mission with standard Arma 3 Tools or Mikero tools, or point the patcher at the unpacked mission folder instead.",
        "recovery_action": None,
    },
    "INVD-DIAG-103": {
        "stage": "INSPECT",
        "severity": Severity.FATAL,
        "title": "Obfuscated or Duplicate-Entry PBO Rejected",
        "what_happened": "The `.pbo` header table declares duplicate case-insensitive file paths, a common PBO obfuscation signature.",
        "why_it_matters": "Obfuscated archives intentionally confuse unpackers and cannot be safely repacked without breaking scripts.",
        "how_to_fix": "Use an unobfuscated mission source or unpacked mission folder.",
        "recovery_action": None,
    },
    "INVD-DIAG-104": {
        "stage": "INSPECT",
        "severity": Severity.FATAL,
        "title": "Corrupted Source PBO (SHA-1 Mismatch)",
        "what_happened": "The source `.pbo` file failed its built-in SHA-1 integrity checksum verification.",
        "why_it_matters": "The source download may be truncated or corrupted; patching it would carry corruption into your server mission.",
        "how_to_fix": "Re-download the mission or verify the Workshop mod files in Steam, then retry.",
        "recovery_action": "retry_check",
    },
    "INVD-DIAG-105": {
        "stage": "INSPECT",
        "severity": Severity.WARNING,
        "title": "Legacy PBO Without SHA-1 Footer",
        "what_happened": "The source `.pbo` does not contain a modern 21-byte SHA-1 trailer (common in older Arma tools).",
        "why_it_matters": "The archive can still be extracted safely, and the newly patched `.pbo` will be sealed with a fresh valid SHA-1 checksum.",
        "how_to_fix": "No action needed — inspect the patched mission in-game as usual.",
        "recovery_action": None,
    },
    "INVD-DIAG-106": {
        "stage": "INSPECT",
        "severity": Severity.FATAL,
        "title": "Malformed PBO Header or Trailer Bytes",
        "what_happened": "The `.pbo` binary structure is truncated or contains invalid trailer bytes.",
        "why_it_matters": "A structurally malformed `.pbo` cannot be parsed reliably.",
        "how_to_fix": "Confirm you selected a valid Arma 3 `.pbo` file and re-download it if corrupted.",
        "recovery_action": None,
    },
    "INVD-DIAG-107": {
        "stage": "INSPECT",
        "severity": Severity.FATAL,
        "title": "No Mission (`mission.sqm`) Found",
        "what_happened": "The selected `.pbo` or folder does not contain a `mission.sqm` file at root or inside map subfolders.",
        "why_it_matters": "This usually means a code/content mod (such as `core.pbo` or a weapon pack) was selected instead of a mission or `maps.pbo`.",
        "how_to_fix": "For Antistasi, select `maps.pbo` (or `a3a_maps.pbo`). For standalone missions, pick the `.pbo` or folder containing `mission.sqm`.",
        "recovery_action": None,
    },
    "INVD-DIAG-108": {
        "stage": "INSPECT",
        "severity": Severity.FATAL,
        "title": "Option A Unavailable — Missing PBO Addon Prefix",
        "what_happened": "Addon VFS Prefix mode (Option A) was requested, but this `.pbo` has no `prefix` property in its `Vers` header.",
        "why_it_matters": "Without an addon prefix, Arma 3 cannot resolve external `\\prefix\\...` includes back to the mod archive.",
        "how_to_fix": "Switch back to the recommended default Option B (Self-Contained Mission Bundling).",
        "recovery_action": "switch_option_b",
    },
    "INVD-DIAG-109": {
        "stage": "INSPECT",
        "severity": Severity.INFO,
        "title": "Previously Patched Mission Detected (Clean Upgrade Ready)",
        "what_happened": "An existing `.invd_patch_manifest.json` marker was found inside this mission.",
        "why_it_matters": "The patcher will cleanly strip prior sentinel blocks and old `invd\\` files before installing the fresh payload, avoiding duplicate config errors.",
        "how_to_fix": "No action needed — proceed to upgrade or use Unpatch to restore a clean copy.",
        "recovery_action": None,
    },
    "INVD-DIAG-110": {
        "stage": "INSPECT",
        "severity": Severity.INFO,
        "title": "Binarized `mission.sqm` Locked for Raw Passthrough",
        "what_happened": "The selected mission uses a Bohemia binarized (`raP`) `mission.sqm`.",
        "why_it_matters": "Text tools corrupt binarized `mission.sqm` files; this patcher copies `mission.sqm` untouched as raw bytes and verifies exact SHA-256 identity.",
        "how_to_fix": "No action needed — your binarized `mission.sqm` is 100% preserved.",
        "recovery_action": None,
    },
    "INVD-DIAG-111": {
        "stage": "INSPECT",
        "severity": Severity.INFO,
        "title": "Mission Source Classified Successfully",
        "what_happened": "The mission structure was analyzed and matched to a supported patching profile.",
        "why_it_matters": "Confirms the patcher knows how to extract and assemble this mission safely.",
        "how_to_fix": "No action needed.",
        "recovery_action": None,
    },
    "INVD-DIAG-112": {
        "stage": "INSPECT",
        "severity": Severity.WARNING,
        "title": "Untested Multi-Mission Pack",
        "what_happened": "This multi-mission addon `.pbo` does not match known Antistasi signatures and has not been individually tested with the patcher.",
        "why_it_matters": "Generalized map extraction and parent-include bundling will be attempted, which may behave unexpectedly on custom addon frameworks.",
        "how_to_fix": "Test the patched `.pbo` locally on a test server before deploying it to a live community server.",
        "recovery_action": None,
    },
    # ------------------------------------------------------------------
    # Stage 2: Extract (201-205)
    # ------------------------------------------------------------------
    "INVD-DIAG-201": {
        "stage": "EXTRACT",
        "severity": Severity.FATAL,
        "title": "Unsafe Archive Path Blocked (PBO-Slip Defense)",
        "what_happened": "An archive entry tried to write outside the isolated staging directory (e.g., `..\\`, leading slash, or drive letter).",
        "why_it_matters": "Path traversal entries inside untrusted archives can overwrite unrelated files on your computer.",
        "how_to_fix": "Do not patch untrusted or tampered `.pbo` archives.",
        "recovery_action": None,
    },
    "INVD-DIAG-202": {
        "stage": "EXTRACT",
        "severity": Severity.INFO,
        "title": "Bohemia LZSS Compressed Entries Decompressed",
        "what_happened": "One or more `Cprs` (`0x43707273`) LZSS-compressed files were decompressed and checksum-verified.",
        "why_it_matters": "Ensures missions packed by Mikero MakePbo or Addon Builder extract cleanly without corruption.",
        "how_to_fix": "No action needed.",
        "recovery_action": None,
    },
    "INVD-DIAG-203": {
        "stage": "EXTRACT",
        "severity": Severity.FATAL,
        "title": "LZSS Decompression Integrity Failure",
        "what_happened": "An LZSS-compressed file failed either its expected uncompressed size check or its 32-bit additive checksum.",
        "why_it_matters": "Using corrupted decompressed data would crash Arma 3 or break mission scripts.",
        "how_to_fix": "Re-download the source `.pbo` or unpack it using official Arma tools and point the patcher to the unpacked folder.",
        "recovery_action": None,
    },
    "INVD-DIAG-204": {
        "stage": "EXTRACT",
        "severity": Severity.FATAL,
        "title": "Selected Map Folder Not Found",
        "what_happened": "The requested map folder does not exist inside the selected multi-mission `.pbo`.",
        "why_it_matters": "Cannot extract mission files for a map that is absent from the archive.",
        "how_to_fix": "Return to Step 1 and pick a map listed inside the map picker.",
        "recovery_action": None,
    },
    "INVD-DIAG-205": {
        "stage": "EXTRACT",
        "severity": Severity.FATAL,
        "title": "Required Parent Include File Missing From Map Pack",
        "what_happened": "A parent-escaping `#include \"..\\...\"` referenced by `description.ext` could not be found inside the source map-pack `.pbo`.",
        "why_it_matters": "Arma 3 will crash on mission load if an included `.hpp` header is missing.",
        "how_to_fix": "Verify your mod files in Steam or inspect the technical details to see which header file is missing.",
        "recovery_action": "retry_check",
    },
    # ------------------------------------------------------------------
    # Stage 3: Config & Settings (301-315, 320-321)
    # ------------------------------------------------------------------
    "INVD-DIAG-301": {
        "stage": "CONFIG",
        "severity": Severity.FATAL,
        "title": "Unbalanced Braces in Mission Config",
        "what_happened": "The mission's `description.ext` or an included `.hpp` file contains mismatched `{` and `}` braces.",
        "why_it_matters": "Auto-splicing into a file with unbalanced braces risks corrupting the mission config.",
        "how_to_fix": "Review the generated Manual Integration Guide to inspect the exact line and patch safely by hand.",
        "recovery_action": "save_manual_guide",
    },
    "INVD-DIAG-302": {
        "stage": "CONFIG",
        "severity": Severity.FATAL,
        "title": "Target Config Class Inside Conditional `#ifdef` Block",
        "what_happened": "A target config class (`CfgFunctions`, `RscTitles`, or `CfgRemoteExec`) is declared inside a preprocessor `#ifdef` / `#if` / `#else` branch.",
        "why_it_matters": "Automatic splicing cannot guarantee which preprocessor branch will be active at runtime on your server.",
        "how_to_fix": "Save the generated Manual Integration Guide and paste the 3 short `#include` lines into the active branch manually.",
        "recovery_action": "save_manual_guide",
    },
    "INVD-DIAG-303": {
        "stage": "CONFIG",
        "severity": Severity.FATAL,
        "title": "Macro-Generated Class or Dynamic `#include` Detected",
        "what_happened": "The mission uses preprocessor macros to synthesize a target config class or compute an `#include` path dynamically.",
        "why_it_matters": "Static patching cannot safely expand arbitrary custom mission macros without risking duplicate definitions.",
        "how_to_fix": "Save the generated Manual Integration Guide for exact manual paste instructions.",
        "recovery_action": "save_manual_guide",
    },
    "INVD-DIAG-304": {
        "stage": "CONFIG",
        "severity": Severity.FATAL,
        "title": "Target Config Class Lives Inside External Addon",
        "what_happened": "A config class that needs patching is defined inside an external `\\addon\\...` VFS include outside the mission folder.",
        "why_it_matters": "The patcher cannot edit external signed mod PBOs and Arma 3 forbids declaring a second duplicate class in `description.ext`.",
        "how_to_fix": "If using Option A on Antistasi, switch to Option B. Otherwise save the Manual Integration Guide.",
        "recovery_action": "save_manual_guide",
    },
    "INVD-DIAG-305": {
        "stage": "CONFIG",
        "severity": Severity.WARNING,
        "title": "Strict `CfgRemoteExec` (`mode = 0`) Preserved",
        "what_happened": "This mission blocks all `remoteExec` calls (`mode = 0`). The patcher left that security rule completely untouched.",
        "why_it_matters": "Weakening `mode = 0` could expose your server. Inventory Dumper automatically activates its built-in `publicVariableServer` fallback so corpse stripping still works cleanly.",
        "how_to_fix": "No action needed — your mission's strict security posture is preserved.",
        "recovery_action": None,
    },
    "INVD-DIAG-306": {
        "stage": "CONFIG",
        "severity": Severity.INFO,
        "title": "`CfgRemoteExec` Security Audit Passed",
        "what_happened": "Inspected `CfgRemoteExec` and applied the minimal safe policy for corpse-stripping remote execution.",
        "why_it_matters": "Prevents loot-duplication bugs on strict-whitelist servers without weakening mission security.",
        "how_to_fix": "No action needed.",
        "recovery_action": None,
    },
    "INVD-DIAG-307": {
        "stage": "CONFIG",
        "severity": Severity.FATAL,
        "title": "Duplicate Root Config Class Found in Source Mission",
        "what_happened": "The source mission already declares more than one root `CfgFunctions`, `RscTitles`, or `CfgRemoteExec` block.",
        "why_it_matters": "Arma 3 refuses to load missions with duplicate root config classes, and auto-patching cannot choose which block is authoritative.",
        "how_to_fix": "Save the Manual Integration Guide to merge the duplicate blocks first.",
        "recovery_action": "save_manual_guide",
    },
    "INVD-DIAG-308": {
        "stage": "CONFIG",
        "severity": Severity.FATAL,
        "title": "Inherited Empty Target Class Cannot Be Auto-Spliced",
        "what_happened": "A target config class uses inherited empty syntax (such as `class CfgFunctions : BaseClass {};`).",
        "why_it_matters": "Injecting into an inherited class stub can break the mission's custom inheritance hierarchy.",
        "how_to_fix": "Save the Manual Integration Guide and merge the `#include` directives manually.",
        "recovery_action": "save_manual_guide",
    },
    "INVD-DIAG-309": {
        "stage": "CONFIG",
        "severity": Severity.FATAL,
        "title": "Binarized `description.ext` Cannot Be Edited Directly",
        "what_happened": "The mission's `description.ext` (or an included `.hpp`) is stored in Bohemia binary `raP` format instead of plain text.",
        "why_it_matters": "Plain-text config splicing cannot modify binarized config files directly.",
        "how_to_fix": "De-binarize `description.ext` with Bohemia Arma 3 Tools (`CfgConvert`) or Mikero `DeRap`, then run the patcher on the unpacked folder.",
        "recovery_action": "save_manual_guide",
    },
    "INVD-DIAG-310": {
        "stage": "CONFIG",
        "severity": Severity.FATAL,
        "title": "Circular `#include` Loop Detected",
        "what_happened": "Two or more mission header files include each other in an endless cycle.",
        "why_it_matters": "Arma 3's preprocessor will fail to load a mission containing circular `#include` loops.",
        "how_to_fix": "Break the circular `#include` reference noted in Technical Details before patching.",
        "recovery_action": "save_manual_guide",
    },
    "INVD-DIAG-311": {
        "stage": "CONFIG",
        "severity": Severity.WARNING,
        "title": "Created Minimal `description.ext`",
        "what_happened": "This mission did not have a `description.ext` file, so a clean minimal one was created.",
        "why_it_matters": "Inventory Dumper needs `description.ext` to register its functions and HUD without editing `init.sqf`.",
        "how_to_fix": "No action needed — common for fresh Eden Editor scenarios.",
        "recovery_action": None,
    },
    "INVD-DIAG-312": {
        "stage": "CONFIG",
        "severity": Severity.INFO,
        "title": "Ignored Non-Entrypoint `mapInfo.hpp` Build File",
        "what_happened": "Detected Antistasi's addon build artifact `mapInfo.hpp` (which references `..\\BuildObjectsList.hpp`) and confirmed it is not included by `description.ext`.",
        "why_it_matters": "Skipping unused addon build files prevents false include errors while keeping the mission folder intact.",
        "how_to_fix": "No action needed.",
        "recovery_action": None,
    },
    "INVD-DIAG-313": {
        "stage": "CONFIG",
        "severity": Severity.WARNING,
        "title": "Linux Case-Sensitivity Path Mismatch Normalized",
        "what_happened": "An `#include` path in `description.ext` used different letter casing than the actual file stored inside the archive.",
        "why_it_matters": "Windows ignores filename case, but Linux Arma 3 dedicated servers crash with 'Include file not found' unless casing matches exactly.",
        "how_to_fix": "No action needed — the patcher automatically normalized the `#include` casing to match the file on disk.",
        "recovery_action": None,
    },
    "INVD-DIAG-314": {
        "stage": "CONFIG",
        "severity": Severity.FATAL,
        "title": "Unmanaged `invd\\` Folder or UI Dialog IDD Collision",
        "what_happened": "The source mission already contains an unmanaged `invd\\` folder (without a patcher manifest) or defines conflicting UI IDD `78500`/`78600`.",
        "why_it_matters": "Overwriting an existing manual installation or colliding dialog IDDs would break the mission's UI.",
        "how_to_fix": "Start from a clean unpatched copy of the mission or remove the conflicting manual files first.",
        "recovery_action": "save_manual_guide",
    },
    "INVD-DIAG-315": {
        "stage": "CONFIG",
        "severity": Severity.WARNING,
        "title": "Existing `stringtable.xml` Left Untouched (SQF Fallback Active)",
        "what_happened": "The mission's `stringtable.xml` lacks a valid `</Project>` closing tag or cannot be safely merged.",
        "why_it_matters": "Your mission's existing translations were kept 100% untouched. Inventory Dumper's built-in SQF localization fallback will supply all English labels automatically.",
        "how_to_fix": "No action needed — menus and tooltips will still render cleanly.",
        "recovery_action": None,
    },
    "INVD-DIAG-320": {
        "stage": "CONFIG",
        "severity": Severity.FATAL,
        "title": "Invalid or Unsafe Custom Settings Rejected",
        "what_happened": "The custom `invd_settings.sqf` text contains unknown keys, out-of-range values, invalid syntax, or executable SQF code.",
        "why_it_matters": "Only allowlisted Inventory Dumper declarative settings are permitted so unsafe scripts can never be injected into your server.",
        "how_to_fix": "Re-export your settings cleanly in-game with `[] call ivn_dumper_fnc_exportSettings;` or clear the custom settings field.",
        "recovery_action": None,
    },
    "INVD-DIAG-321": {
        "stage": "CONFIG",
        "severity": Severity.WARNING,
        "title": "Partial Custom Settings Filled With Safe Defaults",
        "what_happened": "Your custom settings file provided only a subset of the 27 Inventory Dumper settings.",
        "why_it_matters": "Any omitted settings were filled with their standard defaults so older exports keep working seamlessly.",
        "how_to_fix": "No action needed — review the settings summary in the debug report if desired.",
        "recovery_action": None,
    },
    # ------------------------------------------------------------------
    # Stage 4: Pack (401-402)
    # ------------------------------------------------------------------
    "INVD-DIAG-401": {
        "stage": "PACK",
        "severity": Severity.FATAL,
        "title": "Failed to Write or Commit Patched PBO",
        "what_happened": "A filesystem error occurred while packing the temporary `.pbo` or atomically moving it to the destination folder.",
        "why_it_matters": "Because writes are atomic, no corrupted partial `.pbo` was left behind in your destination folder.",
        "how_to_fix": "Check folder write permissions, antivirus exclusions, or make sure the destination file is not open in Arma 3.",
        "recovery_action": "pick_different_folder",
    },
    "INVD-DIAG-402": {
        "stage": "PACK",
        "severity": Severity.FATAL,
        "title": "Unsupported Non-Latin1 Filename Inside Mission",
        "what_happened": "One or more files inside the mission use Unicode characters outside Bohemia's Latin-1 PBO header specification.",
        "why_it_matters": "Arma 3's PBO format cannot encode non-Latin1 paths inside the archive directory table.",
        "how_to_fix": "Rename the offending file listed in Technical Details to plain ASCII letters/numbers and retry.",
        "recovery_action": None,
    },
    # ------------------------------------------------------------------
    # Stage 5: Post-Flight Verify (501-507)
    # ------------------------------------------------------------------
    "INVD-DIAG-501": {
        "stage": "POSTFLIGHT",
        "severity": Severity.FATAL,
        "title": "Post-Flight PBO SHA-1 Checksum Verification Failed",
        "what_happened": "Re-reading the newly packed `.pbo` from disk produced a SHA-1 checksum mismatch; commit aborted.",
        "why_it_matters": "Guards against silent disk or I/O corruption before touching your output folder.",
        "how_to_fix": "Retry the patch or try saving to a different local drive.",
        "recovery_action": "retry_check",
    },
    "INVD-DIAG-502": {
        "stage": "POSTFLIGHT",
        "severity": Severity.FATAL,
        "title": "Post-Flight `mission.sqm` Byte-Identity Check Failed",
        "what_happened": "The SHA-256 hash of `mission.sqm` inside the packed `.pbo` did not match the original source bytes; commit aborted.",
        "why_it_matters": "The patcher guarantees `mission.sqm` is never altered by a single byte.",
        "how_to_fix": "Save the debug report and retry on a clean local disk.",
        "recovery_action": "retry_check",
    },
    "INVD-DIAG-503": {
        "stage": "POSTFLIGHT",
        "severity": Severity.FATAL,
        "title": "Post-Flight Config Verification Failed",
        "what_happened": "Re-parsing `description.ext` inside the newly packed `.pbo` detected unbalanced braces, broken local includes, or missing Inventory Dumper hooks; commit aborted.",
        "why_it_matters": "Prevents shipping a mission that would crash Arma 3 on lobby load.",
        "how_to_fix": "Save the debug report to review the exact config validation error.",
        "recovery_action": "save_manual_guide",
    },
    "INVD-DIAG-504": {
        "stage": "POSTFLIGHT",
        "severity": Severity.FATAL,
        "title": "Unresolved Parent-Escaping `..\\` Include Detected",
        "what_happened": "An active `#include` inside the packed mission still escapes above the mission root folder; commit aborted.",
        "why_it_matters": "Standalone `mpmissions` PBOs cannot traverse above their own root folder and will crash on mission load.",
        "how_to_fix": "Use Option B bundling or inspect Technical Details for the escaping `#include` line.",
        "recovery_action": "switch_option_b",
    },
    "INVD-DIAG-505": {
        "stage": "POSTFLIGHT",
        "severity": Severity.FATAL,
        "title": "Required Payload Asset Missing From Output PBO",
        "what_happened": "One or more required `invd\\` payload files were missing or zero bytes inside the newly packed archive; commit aborted.",
        "why_it_matters": "Ensures every script, icon, and audio clip is sealed inside the `.pbo` before delivery.",
        "how_to_fix": "Re-verify your mission payload cache and retry patching.",
        "recovery_action": "retry_check",
    },
    "INVD-DIAG-506": {
        "stage": "POSTFLIGHT",
        "severity": Severity.INFO,
        "title": "All Post-Flight Verification Gates Passed",
        "what_happened": "The patched `.pbo` passed SHA-1, `mission.sqm` SHA-256 byte-identity, config syntax, include-escape, and payload checks and was atomically committed.",
        "why_it_matters": "Confirms your patched mission is sealed, verified, and ready to upload to `mpmissions`.",
        "how_to_fix": "Upload the `.pbo` to your server's `mpmissions` folder and paste the generated `server.cfg` snippet.",
        "recovery_action": None,
    },
    "INVD-DIAG-507": {
        "stage": "POSTFLIGHT",
        "severity": Severity.FATAL,
        "title": "Antistasi `missionGroup` Integrity Check Failed",
        "what_happened": "The Antistasi `missionGroup` property could not be verified in the patched mission; commit aborted.",
        "why_it_matters": "Antistasi uses `missionGroup` so renamed missions share the same persistent campaign saves in `missionProfileNamespace`.",
        "how_to_fix": "Do not strip `MissionDescription\\master.hpp`; retry using Option B default settings.",
        "recovery_action": "switch_option_b",
    },
}


# Annotated redaction patterns for support-ready diagnostic exports.
_WIN_USER_PATH_RE = re.compile(
    r"""
    (?P<drive>[A-Za-z]:)             # Windows drive letter (e.g., C:)
    (?P<sep>[\\/])                   # Backslash or forward slash
    Users                            # Windows Users directory
    (?P=sep)                         # Matching separator
    [^\\/\s"':;<>|?*]+               # Local Windows username segment
    """,
    re.IGNORECASE | re.VERBOSE,
)

_STEAMID64_RE = re.compile(
    r"""
    (?<!\d)                          # Not preceded by another digit
    7656119\d{10}                    # Standard 17-digit SteamID64 prefix + body
    (?!\d)                           # Not followed by another digit
    """,
    re.VERBOSE,
)

_CREDENTIAL_RE = re.compile(
    r"""
    (?P<prefix>
        \b(?:
            passwordAdmin
            | serverCommandPassword
            | password
            | api[_-]?key
            | access[_-]?token
            | auth[_-]?token
            | secret
        )
        \s*[:=]\s*
    )
    (?P<val>
        "[^"\r\n]*"                  # Quoted secret value
        | '[^'\r\n]*'                # Single-quoted secret value
        | [^\s;,]+                   # Unquoted secret token
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)

_TOKEN_PREFIX_RE = re.compile(
    r"""
    \b(?:
        ghp_[A-Za-z0-9]{20,}         # GitHub classic personal access token
        | github_pat_[A-Za-z0-9_]{20,} # GitHub fine-grained PAT
        | Bearer\s+[A-Za-z0-9._\-]{16,} # HTTP Bearer token
    )
    """,
    re.VERBOSE,
)


def normalize_diag_code(code: str) -> str:
    """Normalize short or full diagnostic codes into ``INVD-DIAG-XXX`` form.

    Args:
        code: Either ``"INVD-DIAG-101"`` or shorthand ``"101"``.

    Returns:
        Canonical diagnostic code string.
    """
    cleaned = code.strip().upper()
    if cleaned.startswith("INVD-DIAG-"):
        return cleaned
    if cleaned.isdigit():
        return f"INVD-DIAG-{cleaned.zfill(3)}"
    return cleaned


def make_diag(
    code: str,
    technical_details: str = "",
    **fmt_kwargs: Any,
) -> DiagnosticItem:
    """Construct a typed ``DiagnosticItem`` from the canonical catalog.

    Args:
        code: Diagnostic code (e.g., ``"INVD-DIAG-101"`` or ``"101"``).
        technical_details: Raw technical details (path, offset, error trace).
        **fmt_kwargs: Optional overrides (``title``, ``what_happened``,
            ``why_it_matters``, ``how_to_fix``, ``severity``,
            ``recovery_action``) and string-format interpolation variables.

    Returns:
        Populated ``DiagnosticItem`` ready for pipeline logs and UI cards.

    Raises:
        KeyError: If ``code`` is not registered in ``DIAGNOSTIC_CATALOG``.
    """
    canon = normalize_diag_code(code)
    if canon not in DIAGNOSTIC_CATALOG:
        raise KeyError(f"Unknown diagnostic code: {canon}")

    entry = DIAGNOSTIC_CATALOG[canon]
    safe_fmt = _SafeFormatDict(fmt_kwargs)

    severity = fmt_kwargs.get("severity", entry["severity"])
    if isinstance(severity, str) and not isinstance(severity, Severity):
        severity = Severity(severity.upper())

    title_tpl = fmt_kwargs.get("title", entry["title"])
    what_tpl = fmt_kwargs.get("what_happened", entry["what_happened"])
    why_tpl = fmt_kwargs.get("why_it_matters", entry["why_it_matters"])
    fix_tpl = fmt_kwargs.get("how_to_fix", entry["how_to_fix"])
    recovery = fmt_kwargs.get("recovery_action", entry.get("recovery_action"))

    def _render(tpl: Any) -> str:
        text = str(tpl)
        if not fmt_kwargs:
            return text
        try:
            return text.format_map(safe_fmt)
        except (ValueError, IndexError):
            return text

    return DiagnosticItem(
        code=canon,
        stage=entry["stage"],
        severity=severity,
        title=_render(title_tpl),
        what_happened=_render(what_tpl),
        why_it_matters=_render(why_tpl),
        how_to_fix=_render(fix_tpl),
        technical_details=technical_details,
        recovery_action=recovery,
    )


def redact_sensitive_text(text: str) -> str:
    """Scrub personal paths, SteamID64s, and secret tokens from report text.

    Args:
        text: Raw diagnostic or log string.

    Returns:
        Redacted string safe to share on Discord, GitHub, or Steam forums.
    """
    if not text:
        return text

    redacted = _WIN_USER_PATH_RE.sub(lambda m: f"%USERPROFILE%", text)
    redacted = _STEAMID64_RE.sub("[REDACTED_STEAMID64]", redacted)
    redacted = _CREDENTIAL_RE.sub(r"\g<prefix>[REDACTED_SECRET]", redacted)
    redacted = _TOKEN_PREFIX_RE.sub("[REDACTED_TOKEN]", redacted)
    return redacted


def export_diagnostics_report(
    diagnostics: list[DiagnosticItem],
    target_summary: dict[str, Any],
    output_path: Optional[Path] = None,
) -> str:
    """Render and optionally save a privacy-redacted support debug report.

    Produces six structured blocks (Environment, Target Summary, Settings
    Override Summary, Config Merge Plan, Ordered Diagnostic Log, and
    Post-Flight Cryptographic Receipt) with all Windows usernames,
    SteamID64s, and credentials scrubbed.

    Args:
        diagnostics: Ordered list of diagnostics emitted during the run.
        target_summary: Structured summary metadata dictionary from the
            pipeline (source info, settings summary, merge plan, hashes).
        output_path: Optional filesystem path where the UTF-8 report should
            be saved.

    Returns:
        Full redacted report string.
    """
    timestamp_utc = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines: list[str] = [
        "========================================================================",
        "INVENTORY DUMPER MISSION PATCHER — DIAGNOSTIC SUPPORT REPORT",
        "========================================================================",
        "",
        "[1. ENVIRONMENT]",
        f"  Generated (UTC) : {timestamp_utc}",
        f"  OS Platform     : {platform.platform()}",
        f"  Python Runtime  : {sys.version.split()[0]}",
        f"  Patcher Version : {target_summary.get('patcher_version', 'unknown')}",
        f"  Payload Version : {target_summary.get('payload_version', 'unknown')}",
        "",
        "[2. TARGET SUMMARY]",
        f"  Source Path     : {target_summary.get('source_path', 'N/A')}",
        f"  Target Kind     : {target_summary.get('target_kind', 'N/A')}",
        f"  Selected Map    : {target_summary.get('selected_map', 'N/A')}",
        f"  Include Mode    : {target_summary.get('include_mode', 'N/A')}",
        f"  Output PBO      : {target_summary.get('output_pbo', 'N/A')}",
        f"  server.cfg Name : {target_summary.get('server_cfg_template', 'N/A')}",
        "",
        "[3. SETTINGS OVERRIDE SUMMARY]",
        f"  Custom Settings : {target_summary.get('settings_status', 'Default (unmodified)')}",
        f"  Override Count  : {target_summary.get('settings_override_count', 0)}",
        f"  Settings SHA256 : {target_summary.get('settings_sha256', 'N/A')}",
        "",
        "[4. CONFIG MERGE PLAN]",
    ]

    merge_plan = target_summary.get("config_merge_plan")
    if isinstance(merge_plan, dict) and merge_plan:
        for key, value in merge_plan.items():
            lines.append(f"  {key:<16}: {value}")
    else:
        lines.append("  (No config modifications recorded)")

    lines.extend(["", "[5. ORDERED DIAGNOSTIC LOG]"])
    if not diagnostics:
        lines.append("  (No diagnostics emitted)")
    else:
        for idx, diag in enumerate(diagnostics, start=1):
            lines.append(
                f"  {idx:02d}. [{diag.stage}][{diag.severity.value}][{diag.code}] {diag.title}"
            )
            lines.append(f"      What   : {diag.what_happened}")
            lines.append(f"      Impact : {diag.why_it_matters}")
            lines.append(f"      Fix    : {diag.how_to_fix}")
            if diag.technical_details:
                for tech_line in diag.technical_details.splitlines():
                    lines.append(f"      Detail : {tech_line}")

    lines.extend(
        [
            "",
            "[6. POST-FLIGHT CRYPTOGRAPHIC RECEIPT]",
            f"  Source SHA-256      : {target_summary.get('source_sha256', 'N/A')}",
            f"  mission.sqm SHA-256 : {target_summary.get('mission_sqm_sha256', 'N/A')}",
            f"  Output PBO SHA-256  : {target_summary.get('output_sha256', 'N/A')}",
            f"  Output PBO SHA-1    : {target_summary.get('output_pbo_sha1', 'N/A')}",
            f"  Output Size (bytes) : {target_summary.get('output_size_bytes', 0)}",
            "========================================================================",
            "",
        ]
    )

    report_text = redact_sensitive_text("\n".join(lines))

    if output_path is not None:
        out_path = Path(output_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report_text, encoding="utf-8")

    return report_text
