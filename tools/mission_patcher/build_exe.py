"""PyInstaller standalone Windows executable packager for the Mission Patcher.

Builds ``dist/InventoryDumper_MissionPatcher.exe`` as a single-file, windowed
Windows desktop utility bundling CustomTkinter assets, ``config.json``,
``version.json``, and an optional offline baseline ``mission_template/invd``
snapshot so server admins never have to install Python.

Safety Guarantee:
    Only writes inside ``tools/mission_patcher/build/`` and
    ``tools/mission_patcher/dist/`` (plus the temporary ``.spec`` file). Never
    modifies game files, addons, or source mission archives.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

# ==============================================================================
# CONSTANTS & PATHS
# ==============================================================================

APP_EXE_NAME = "InventoryDumper_MissionPatcher"
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent


def find_baseline_payload_dir() -> Path | None:
    """Locate an offline ``mission_template/invd`` snapshot to bundle inside the EXE.

    Searches both ``tools/mission_patcher/mission_template/invd`` and the
    repository-level ``mission_template/invd`` output produced by
    ``pack_invd.py --export-mission-template``.

    Returns:
        Path to the ``invd/`` payload directory if found, else ``None``.
    """
    candidates = [
        SCRIPT_DIR / "mission_template" / "invd",
        REPO_ROOT / "mission_template" / "invd",
    ]
    for candidate in candidates:
        if candidate.is_dir() and (candidate / "cfgFunctions.hpp").is_file():
            return candidate
    return None


def compute_sha256(file_path: Path) -> str:
    """Compute a streaming lowercase SHA-256 hex digest for the built executable.

    Args:
        file_path: Path to the finished executable binary.

    Returns:
        64-character lowercase hex SHA-256 digest.
    """
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ==============================================================================
# PYINSTALLER COMMAND ASSEMBLY
# ==============================================================================


def build_pyinstaller_command(
    *,
    console: bool = False,
    include_payload: bool = True,
    icon_path: Path | None = None,
    clean: bool = False,
) -> list[str]:
    """Assemble the exact PyInstaller CLI invocation for ``main.py``.

    Args:
        console: When ``True``, builds with a console window for debugging
            instead of ``--windowed``.
        include_payload: When ``True``, embeds the offline baseline
            ``mission_template/invd`` snapshot if available on disk.
        icon_path: Optional ``.ico`` path for the Windows executable icon.
        clean: When ``True``, passes ``--clean`` to wipe PyInstaller's cache.

    Returns:
        Argument list suitable for ``subprocess.run()``.
    """
    sep = os.pathsep  # ';' on Windows, ':' on POSIX

    cmd: list[str] = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--console" if console else "--windowed",
        "--name",
        APP_EXE_NAME,
        "--noconfirm",
        "--collect-all",
        "customtkinter",
        "--hidden-import",
        "tkinter.filedialog",
        "--hidden-import",
        "ui.app",
    ]

    if clean:
        cmd.append("--clean")

    # Always bundle required runtime configuration & version manifests
    for filename in ("config.json", "version.json"):
        asset = SCRIPT_DIR / filename
        if not asset.is_file():
            raise FileNotFoundError(f"Required runtime manifest missing: {asset}")
        cmd.extend(["--add-data", f"{asset}{sep}."])

    # Optionally bundle the offline baseline mission payload (~1.35 MB)
    if include_payload:
        payload_dir = find_baseline_payload_dir()
        if payload_dir is not None:
            cmd.extend(["--add-data", f"{payload_dir}{sep}mission_template/invd"])
            print(f"[INFO] Bundling offline baseline payload: {payload_dir}")
        else:
            print(
                "[WARN] No local mission_template/invd snapshot found — EXE will rely "
                "on GitHub Releases auto-fetch + local cache on first run."
            )

    if icon_path is not None and icon_path.is_file():
        cmd.extend(["--icon", str(icon_path)])

    cmd.append(str(SCRIPT_DIR / "main.py"))
    return cmd


# ==============================================================================
# CLI ENTRY POINT
# ==============================================================================


def main(argv: list[str] | None = None) -> int:
    """Build ``dist/InventoryDumper_MissionPatcher.exe`` via PyInstaller.

    Args:
        argv: Optional CLI argument list.

    Returns:
        Process exit code (``0`` on success, non-zero on failure).
    """
    parser = argparse.ArgumentParser(
        description="Package the Inventory Dumper Mission Patcher into a standalone Windows .exe."
    )
    parser.add_argument(
        "--console",
        action="store_true",
        help="Build with a visible console window for diagnostic troubleshooting.",
    )
    parser.add_argument(
        "--no-payload",
        action="store_true",
        help="Skip bundling the optional offline baseline mission_template/invd folder.",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Delete previous build/ and dist/ artifacts before packaging.",
    )
    parser.add_argument(
        "--icon",
        type=Path,
        default=None,
        help="Optional path to a .ico file for the Windows executable.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the resolved PyInstaller command without executing it.",
    )
    args = parser.parse_args(argv)

    if args.clean and not args.dry_run:
        for folder in (SCRIPT_DIR / "build", SCRIPT_DIR / "dist"):
            if folder.exists():
                shutil.rmtree(folder, ignore_errors=True)

    cmd = build_pyinstaller_command(
        console=args.console,
        include_payload=not args.no_payload,
        icon_path=args.icon,
        clean=args.clean,
    )

    print("PyInstaller command:")
    print("  " + " ".join(f'"{part}"' if " " in part else part for part in cmd))

    if args.dry_run:
        return 0

    completed = subprocess.run(cmd, cwd=str(SCRIPT_DIR), check=False)
    if completed.returncode != 0:
        print(
            f"\nERROR: PyInstaller exited with code {completed.returncode}.",
            file=sys.stderr,
        )
        return completed.returncode

    exe_suffix = ".exe" if sys.platform == "win32" else ""
    out_binary = SCRIPT_DIR / "dist" / f"{APP_EXE_NAME}{exe_suffix}"
    if out_binary.is_file():
        size_mb = out_binary.stat().st_size / (1024 * 1024)
        sha256_hex = compute_sha256(out_binary)
        print("\n" + "=" * 64)
        print(f"BUILD SUCCEEDED: {out_binary}")
        print(f"Size   : {size_mb:.2f} MB")
        print(f"SHA-256: {sha256_hex}")
        print("=" * 64)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
