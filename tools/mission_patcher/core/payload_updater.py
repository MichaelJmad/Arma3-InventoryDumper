"""Live GitHub Releases payload auto-fetcher, SHA-256 verifier, and offline cache.

Resolves the Inventory Dumper mission payload (`invd/`) through a resilient
three-tier waterfall so server administrators automatically receive updated
mission templates without re-downloading the patcher `.exe`, while still
working cleanly offline:

  1. **Tier 1 (Online Latest):** Queries GitHub Releases (`releases/latest`),
     downloads `payload_manifest.json` + mission template ZIP into a temporary
     file, enforces strict SHA-256 digest equality before extracting, and
     atomically promotes into `%LOCALAPPDATA%\\InventoryDumper_MissionPatcher\\cache\\`.
  2. **Tier 2 (Local Verified Cache):** Reuses the latest (or pinned) verified
     cached payload if offline, timed out, or GitHub API rate-limited.
  3. **Tier 3 (Local Repo / Bundled Snapshot):** Falls back to `bundled_root`,
     PyInstaller `sys._MEIPASS/mission_template/invd`, or the repository's
     `projects/InventoryDumper/mission_template/invd` directory.

Safety Guarantee:
    Never extracts an unverified download, blocks Zip-Slip path traversal inside
    remote archives, and rejects tampered payloads with `INVD-DIAG-007` or `008`.

Author:
    MichaelJMAD
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Optional

from core.diagnostics import make_diag
from core.models import DiagnosticItem, PayloadStatus

DEFAULT_RELEASES_API_URL = (
    "https://api.github.com/repos/MichaelJmad/Arma3-InventoryDumper/releases/latest"
)
DEFAULT_MANIFEST_ASSET = "payload_manifest.json"
DEFAULT_TIMEOUT_SECONDS = 5

# Minimum structural files that MUST exist and be non-empty in any valid invd/ payload.
REQUIRED_PAYLOAD_REL_FILES: tuple[str, ...] = (
    "cfgFunctions.hpp",
    "ui\\hud.hpp",
    "ui\\dialogs.hpp",
)


def get_cache_root() -> Path:
    """Return the per-user payload cache directory under `%LOCALAPPDATA%`."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "InventoryDumper_MissionPatcher" / "cache"
    return Path.home() / ".cache" / "InventoryDumper_MissionPatcher" / "cache"


def _sha256_file(path: Path) -> str:
    """Compute lowercase hex SHA-256 digest of ``path`` in streaming 256 KB chunks."""
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(262144)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _parse_version_tuple(version_str: str) -> tuple[int, ...]:
    """Convert semantic version strings like `'v2.2.0'` into sortable int tuples."""
    cleaned = version_str.strip().lstrip("vV")
    nums: list[int] = []
    for part in cleaned.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        nums.append(int(digits) if digits else 0)
    return tuple(nums) or (0,)


def _load_payload_config(config_path: Optional[Path]) -> dict[str, Any]:
    """Load `config.json` payload source parameters with safe defaults."""
    cfg = {
        "releases_api_url": DEFAULT_RELEASES_API_URL,
        "manifest_asset_name": DEFAULT_MANIFEST_ASSET,
        "request_timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
        "verify_sha256": True,
    }
    if config_path is not None and config_path.is_file():
        try:
            raw = json.loads(config_path.read_text(encoding="utf-8-sig"))
            source_cfg = raw.get("payload_source", {})
            if isinstance(source_cfg, dict):
                cfg.update({k: v for k, v in source_cfg.items() if v is not None})
        except (OSError, json.JSONDecodeError):
            pass
    return cfg


def _find_case_insensitive_subpath(base: Path, rel_win: str) -> Optional[Path]:
    """Locate a relative backslash subpath inside ``base`` case-insensitively."""
    current = base
    for part in rel_win.replace("/", "\\").split("\\"):
        if not part:
            continue
        direct = current / part
        if direct.exists():
            current = direct
            continue
        if not current.is_dir():
            return None
        match = None
        part_low = part.lower()
        try:
            for child in current.iterdir():
                if child.name.lower() == part_low:
                    match = child
                    break
        except OSError:
            return None
        if match is None:
            return None
        current = match
    return current if current.is_file() else None


def validate_payload_dir(
    payload_dir: Path,
) -> tuple[bool, str, int, list[DiagnosticItem]]:
    """Verify that an `invd/` payload directory is complete and cryptographically intact.

    Checks all required mission-payload hook files (`cfgFunctions.hpp`,
    `ui\\hud.hpp`, `ui\\dialogs.hpp`) for non-zero size, and if a
    `payload_manifest.json` with per-file SHA-256 entries exists alongside or
    inside the payload directory, validates every listed file digest.

    Args:
        payload_dir: Path to the `invd/` payload directory.

    Returns:
        Tuple of ``(is_valid, version_str, build_int, diagnostics)``.
    """
    diags: list[DiagnosticItem] = []
    root = Path(payload_dir)

    if not root.is_dir():
        diags.append(
            make_diag(
                "INVD-DIAG-007",
                technical_details=f"Payload directory does not exist: '{root}'.",
            )
        )
        return False, "0.0.0", 0, diags

    for rel in REQUIRED_PAYLOAD_REL_FILES:
        found = _find_case_insensitive_subpath(root, rel)
        if found is None or found.stat().st_size == 0:
            diags.append(
                make_diag(
                    "INVD-DIAG-007",
                    technical_details=(
                        f"Required payload asset '{rel}' is missing or empty inside '{root}'."
                    ),
                )
            )
            return False, "0.0.0", 0, diags

    # Read optional metadata/checksum manifest next to or inside invd/.
    version = "0.0.0"
    build = 0
    settings_file = _find_case_insensitive_subpath(root, "invd_settings.sqf")
    if settings_file is not None:
        try:
            for line in settings_file.read_text(encoding="utf-8-sig", errors="replace").splitlines()[:10]:
                if "INVD_VERSION:" in line:
                    parsed_ver = line.split("INVD_VERSION:", 1)[1].strip()
                    if parsed_ver:
                        version = parsed_ver
                        break
        except OSError:
            pass
    manifest_candidates = [
        root / "payload_manifest.json",
        root.parent / "payload_manifest.json",
    ]
    for m_path in manifest_candidates:
        if not m_path.is_file():
            continue
        try:
            manifest = json.loads(m_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            diags.append(
                make_diag(
                    "INVD-DIAG-007",
                    technical_details=f"Malformed payload_manifest.json at '{m_path}': {exc}",
                )
            )
            return False, "0.0.0", 0, diags

        if isinstance(manifest, dict):
            version = str(
                manifest.get("invd_version")
                or manifest.get("version")
                or manifest.get("currentVersion")
                or version
            )
            try:
                build = int(manifest.get("invd_build", manifest.get("build", 0)))
            except (TypeError, ValueError):
                build = 0

            # Verify per-file SHA-256 digests when published in the manifest.
            files_map = manifest.get("files") or manifest.get("sha256_files")
            if isinstance(files_map, dict):
                for rel_file, expected_hash in files_map.items():
                    if not isinstance(expected_hash, str):
                        continue
                    rel_clean = rel_file.replace("/", "\\").lstrip("\\")
                    if rel_clean.lower().startswith("invd\\"):
                        rel_clean = rel_clean[5:]
                    target = _find_case_insensitive_subpath(root, rel_clean)
                    if target is None:
                        diags.append(
                            make_diag(
                                "INVD-DIAG-007",
                                technical_details=(
                                    f"Manifest-listed payload file '{rel_file}' is missing."
                                ),
                            )
                        )
                        return False, version, build, diags
                    actual_hash = _sha256_file(target)
                    if actual_hash.lower() != expected_hash.strip().lower():
                        diags.append(
                            make_diag(
                                "INVD-DIAG-007",
                                technical_details=(
                                    f"SHA-256 mismatch for payload file '{rel_file}': "
                                    f"computed {actual_hash}, expected {expected_hash}."
                                ),
                            )
                        )
                        return False, version, build, diags
        break

    return True, version, build, diags


def _list_cached_versions(cache_root: Path) -> list[str]:
    """Return sorted list of valid cached payload versions (newest first)."""
    if not cache_root.is_dir():
        return []
    versions: list[str] = []
    try:
        for child in cache_root.iterdir():
            if not child.is_dir() or child.name.startswith("."):
                continue
            invd_dir = child / "invd"
            if invd_dir.is_dir() and _find_case_insensitive_subpath(invd_dir, "cfgFunctions.hpp"):
                versions.append(child.name)
    except OSError:
        return []
    versions.sort(key=_parse_version_tuple, reverse=True)
    return versions


def _http_get_bytes(url: str, timeout: float) -> bytes:
    """Perform a simple HTTPS GET request with a clean user-agent."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "InventoryDumper-MissionPatcher/1.0",
            "Accept": "application/vnd.github+json, application/octet-stream, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> Path:
    """Extract a downloaded mission-template ZIP safely with Zip-Slip protection."""
    dest_resolved = dest_dir.resolve()
    dest_resolved.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            member_name = member.filename.replace("\\", "/")
            if member_name.startswith("/") or ".." in member_name.split("/"):
                raise ValueError(f"Zip-Slip path blocked inside archive: {member.filename!r}")
            target = (dest_resolved / member_name).resolve()
            try:
                target.relative_to(dest_resolved)
            except ValueError as exc:
                raise ValueError(
                    f"Archive member '{member.filename}' escapes extraction directory."
                ) from exc
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src_fh, target.open("wb") as dst_fh:
                    shutil.copyfileobj(src_fh, dst_fh)

    # Locate the extracted `invd/` directory (either at root or one folder deep).
    direct_invd = dest_resolved / "invd"
    if direct_invd.is_dir():
        return direct_invd
    for child in dest_resolved.iterdir():
        if child.is_dir() and (child / "invd").is_dir():
            return child / "invd"
    if _find_case_insensitive_subpath(dest_resolved, "cfgFunctions.hpp"):
        # Archive packed contents of invd/ directly at root -> normalize into invd/
        normalized_invd = dest_resolved / "invd"
        normalized_invd.mkdir(exist_ok=True)
        for item in list(dest_resolved.iterdir()):
            if item == normalized_invd:
                continue
            shutil.move(str(item), str(normalized_invd / item.name))
        return normalized_invd

    raise ValueError("Downloaded mission template archive does not contain an 'invd/' folder.")


def _try_fetch_github_latest(
    cfg: dict[str, Any],
    cache_root: Path,
    progress_cb: Optional[Callable[[str, float], None]] = None,
) -> tuple[Optional[tuple[Path, str, int, str]], list[DiagnosticItem]]:
    """Attempt Tier 1 GitHub Releases lookup + SHA-256-verified download."""
    diags: list[DiagnosticItem] = []
    api_url = str(cfg["releases_api_url"])
    manifest_name = str(cfg["manifest_asset_name"])
    timeout = float(cfg.get("request_timeout_seconds", DEFAULT_TIMEOUT_SECONDS))
    verify_sha256 = bool(cfg.get("verify_sha256", True))

    if progress_cb:
        progress_cb("Checking GitHub Releases for latest mission payload...", 0.1)

    try:
        release_bytes = _http_get_bytes(api_url, timeout=timeout)
        release = json.loads(release_bytes.decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        diags.append(
            make_diag(
                "INVD-DIAG-008",
                technical_details=f"GitHub Releases query failed ({api_url}): {exc}",
            )
        )
        return None, diags

    assets = release.get("assets", [])
    if not isinstance(assets, list):
        diags.append(
            make_diag(
                "INVD-DIAG-008",
                technical_details="GitHub release response contained no assets list.",
            )
        )
        return None, diags

    manifest_asset = next(
        (
            a
            for a in assets
            if isinstance(a, dict)
            and str(a.get("name", "")).lower() == manifest_name.lower()
        ),
        None,
    )
    if manifest_asset is None or not manifest_asset.get("browser_download_url"):
        diags.append(
            make_diag(
                "INVD-DIAG-008",
                technical_details=(
                    f"Latest GitHub release '{release.get('tag_name', 'unknown')}' "
                    f"does not publish '{manifest_name}'."
                ),
            )
        )
        return None, diags

    try:
        manifest_bytes = _http_get_bytes(
            str(manifest_asset["browser_download_url"]), timeout=timeout
        )
        manifest = json.loads(manifest_bytes.decode("utf-8-sig"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        diags.append(
            make_diag(
                "INVD-DIAG-008",
                technical_details=f"Failed downloading '{manifest_name}': {exc}",
            )
        )
        return None, diags

    version = str(
        manifest.get("invd_version")
        or manifest.get("version")
        or release.get("tag_name", "0.0.0")
    ).lstrip("vV")
    try:
        build = int(manifest.get("invd_build", manifest.get("build", 0)))
    except (TypeError, ValueError):
        build = 0

    # If this exact version is already cached and valid, return immediately!
    cached_ver_dir = cache_root / version
    cached_invd = cached_ver_dir / "invd"
    if cached_invd.is_dir():
        ok, _v, _b, _d = validate_payload_dir(cached_invd)
        if ok:
            return (cached_invd, version, build, "github_latest"), diags

    # Locate the matching MissionTemplate ZIP asset on the release.
    expected_zip_name = str(
        manifest.get("zip_filename")
        or manifest.get("archive_name")
        or manifest.get("asset_name")
        or manifest.get("zip_name")
        or ""
    )
    expected_zip_sha256 = str(
        manifest.get("archive_sha256")
        or manifest.get("zip_sha256")
        or manifest.get("sha256")
        or ""
    ).strip().lower()

    zip_asset = None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        aname = str(asset.get("name", ""))
        if expected_zip_name and aname.lower() == expected_zip_name.lower():
            zip_asset = asset
            break
        if (
            not expected_zip_name
            and aname.lower().endswith(".zip")
            and "missiontemplate" in aname.lower().replace("_", "").replace("-", "")
        ):
            zip_asset = asset
            break

    if zip_asset is None or not zip_asset.get("browser_download_url"):
        diags.append(
            make_diag(
                "INVD-DIAG-008",
                technical_details="No MissionTemplate .zip asset found in GitHub release.",
            )
        )
        return None, diags

    if verify_sha256 and not expected_zip_sha256:
        diags.append(
            make_diag(
                "INVD-DIAG-008",
                technical_details=(
                    "payload_manifest.json omitted required SHA-256 digest; "
                    "refusing unverified remote download."
                ),
            )
        )
        return None, diags

    if progress_cb:
        progress_cb(f"Downloading mission payload v{version}...", 0.5)

    cache_root.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix=".dl_", dir=str(cache_root)))
    try:
        tmp_zip = tmp_dir / "payload.zip.tmp"
        zip_bytes = _http_get_bytes(
            str(zip_asset["browser_download_url"]), timeout=max(timeout * 3.0, 15.0)
        )
        tmp_zip.write_bytes(zip_bytes)

        actual_sha = _sha256_file(tmp_zip)
        if verify_sha256 and actual_sha != expected_zip_sha256:
            diags.append(
                make_diag(
                    "INVD-DIAG-008",
                    technical_details=(
                        f"Downloaded payload ZIP failed SHA-256 verification: "
                        f"computed {actual_sha}, expected {expected_zip_sha256}."
                    ),
                )
            )
            return None, diags

        extract_stage = tmp_dir / "extracted"
        invd_stage = _safe_extract_zip(tmp_zip, extract_stage)

        # Save verified manifest alongside invd/ for future cache validation.
        (invd_stage.parent / "payload_manifest.json").write_bytes(manifest_bytes)
        ok, _v, _b, val_diags = validate_payload_dir(invd_stage)
        if not ok:
            diags.append(
                make_diag(
                    "INVD-DIAG-008",
                    technical_details=(
                        "Downloaded archive failed post-extraction payload validation: "
                        + "; ".join(d.technical_details for d in val_diags)
                    ),
                )
            )
            return None, diags

        # Atomically promote staged directory into cache/<version>/.
        if cached_ver_dir.exists():
            shutil.rmtree(cached_ver_dir, ignore_errors=True)
        shutil.move(str(invd_stage.parent), str(cached_ver_dir))
        return (cached_ver_dir / "invd", version, build, "github_latest"), diags
    except (urllib.error.URLError, TimeoutError, OSError, zipfile.BadZipFile, ValueError) as exc:
        diags.append(
            make_diag(
                "INVD-DIAG-008",
                technical_details=f"Failed downloading/extracting payload v{version}: {exc}",
            )
        )
        return None, diags
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _discover_fallback_payload_dirs(
    config_path: Path,
    bundled_root: Optional[Path],
) -> list[tuple[Path, str]]:
    """Return ordered Tier 3 candidate `(invd_dir, source_tag)` pairs."""
    candidates: list[tuple[Path, str]] = []

    if bundled_root is not None:
        br = Path(bundled_root)
        if (br / "invd").is_dir():
            candidates.append((br / "invd", "bundled"))
        if (br / "mission_template" / "invd").is_dir():
            candidates.append((br / "mission_template" / "invd", "bundled"))
        if br.is_dir():
            candidates.append((br, "bundled"))

    # PyInstaller frozen bundle (`sys._MEIPASS/mission_template/invd`)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        mp_invd = Path(meipass) / "mission_template" / "invd"
        if mp_invd.is_dir():
            candidates.append((mp_invd, "bundled_exe"))

    # Workspace-relative `projects/InventoryDumper/mission_template/invd`
    # (from `tools/mission_patcher/config.json` -> `../../mission_template/invd`)
    cfg_dir = Path(config_path).resolve().parent
    for ancestor in (cfg_dir, cfg_dir.parent, cfg_dir.parent.parent):
        repo_invd = ancestor / "mission_template" / "invd"
        if repo_invd.is_dir():
            candidates.append((repo_invd, "local_repo"))

    # Deduplicate while preserving priority order.
    deduped: list[tuple[Path, str]] = []
    seen: set[str] = set()
    for p, src in candidates:
        key = str(p.resolve()).lower()
        if key not in seen:
            seen.add(key)
            deduped.append((p, src))
    return deduped


def resolve_payload(
    config_path: Path,
    bundled_root: Optional[Path] = None,
    allow_network: bool = True,
    pinned_version: Optional[str] = None,
    progress_cb: Optional[Callable[[str, float], None]] = None,
) -> PayloadStatus:
    """Resolve and verify the Inventory Dumper mission payload directory.

    Executes the 3-tier waterfall:
      1. Online GitHub Releases latest (with SHA-256 verification) when
         ``allow_network=True`` and ``pinned_version`` is not set.
      2. Local verified cache under `%LOCALAPPDATA%\\InventoryDumper_MissionPatcher\\cache\\`.
      3. Local workspace `mission_template/invd` or bundled snapshot inside `.exe`.

    Args:
        config_path: Path to `tools/mission_patcher/config.json`.
        bundled_root: Optional path to a bundled payload root directory.
        allow_network: When False, skips GitHub Releases API completely.
        pinned_version: Optional cached version string (e.g., ``"2.2.0"``) to use.
        progress_cb: Optional callback ``(message: str, fraction: float) -> None``.

    Returns:
        ``PayloadStatus`` indicating readiness, version, source, and diagnostics.
    """
    cfg = _load_payload_config(Path(config_path) if config_path else None)
    cache_root = get_cache_root()
    diags: list[DiagnosticItem] = []

    # Pinned cached version lookup (Advanced rollback mode)
    if pinned_version:
        pin_clean = pinned_version.strip().lstrip("vV")
        pin_invd = cache_root / pin_clean / "invd"
        ok, ver, bld, val_diags = validate_payload_dir(pin_invd)
        cached_list = _list_cached_versions(cache_root)
        if ok:
            return PayloadStatus(
                ready=True,
                version=ver if ver != "0.0.0" else pin_clean,
                build=bld,
                source="cache_pinned",
                payload_dir=pin_invd,
                message=f"Payload: v{ver if ver != '0.0.0' else pin_clean} (Pinned Cache)",
                available_cached_versions=cached_list,
                diagnostics=diags,
            )
        diags.extend(val_diags)
        return PayloadStatus(
            ready=False,
            version="0.0.0",
            build=0,
            source="none",
            payload_dir=None,
            message=f"Pinned payload version '{pinned_version}' is unavailable or invalid.",
            available_cached_versions=cached_list,
            diagnostics=diags,
        )

    # Tier 1: Online GitHub Releases latest
    if allow_network:
        fetched, net_diags = _try_fetch_github_latest(cfg, cache_root, progress_cb)
        diags.extend(net_diags)
        if fetched is not None:
            invd_path, ver, bld, src = fetched
            return PayloadStatus(
                ready=True,
                version=ver,
                build=bld,
                source=src,
                payload_dir=invd_path,
                message=f"Payload: v{ver} — Up to date",
                available_cached_versions=_list_cached_versions(cache_root),
                diagnostics=diags,
            )

    # Tier 2: Local verified cache
    cached_versions = _list_cached_versions(cache_root)
    for ver_name in cached_versions:
        cand_invd = cache_root / ver_name / "invd"
        ok, ver, bld, _val_diags = validate_payload_dir(cand_invd)
        if ok:
            display_ver = ver if ver != "0.0.0" else ver_name
            return PayloadStatus(
                ready=True,
                version=display_ver,
                build=bld,
                source="cache",
                payload_dir=cand_invd,
                message=f"Payload: v{display_ver} (Offline Cache)",
                available_cached_versions=cached_versions,
                diagnostics=diags,
            )

    # Tier 3: Bundled snapshot / local workspace mission_template/invd
    for fallback_invd, src_tag in _discover_fallback_payload_dirs(Path(config_path), bundled_root):
        ok, ver, bld, val_diags = validate_payload_dir(fallback_invd)
        if ok:
            return PayloadStatus(
                ready=True,
                version=ver,
                build=bld,
                source=src_tag,
                payload_dir=fallback_invd,
                message=f"Payload: v{ver} (Bundled Snapshot)",
                available_cached_versions=cached_versions,
                diagnostics=diags,
            )
        diags.extend(val_diags)

    # Nothing available -> report fatal INVD-DIAG-007 clearly.
    if not any(d.code == "INVD-DIAG-007" for d in diags):
        diags.append(
            make_diag(
                "INVD-DIAG-007",
                technical_details=(
                    "No valid mission payload found online, in local cache, "
                    "or in bundled/workspace mission_template/invd."
                ),
            )
        )

    return PayloadStatus(
        ready=False,
        version="0.0.0",
        build=0,
        source="none",
        payload_dir=None,
        message="Mission payload unavailable — check internet or run payload exporter.",
        available_cached_versions=cached_versions,
        diagnostics=diags,
    )
