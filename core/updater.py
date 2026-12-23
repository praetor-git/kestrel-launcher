"""Seamless in-app updater — supports manifest JSON, GitHub Releases, and local .exe/.zip updates."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any

from .cloud_sync import create_local_safety_snapshot
from .storage import APP_ROOT, APP_VERSION, DATA_DIR, Storage

_ALLOWED_HOSTS_SUFFIXES = (
    "github.com",
    "githubusercontent.com",
    "gitlab.com",
    "cloudflarestorage.com",
)
MAX_UPDATE_BYTES = 250 * 1024 * 1024  # 250 MB safety limit


def parse_version(v: str) -> tuple[int, ...]:
    cleaned = re.sub(r"^[^0-9]*", "", str(v or "").strip())
    parts = re.findall(r"\d+", cleaned)
    if not parts:
        return (0,)
    return tuple(int(p) for p in parts[:4])


def is_newer_version(candidate: str, current: str = APP_VERSION) -> bool:
    a = parse_version(candidate)
    b = parse_version(current)
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(262144), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def _is_safe_https_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(str(url or "").strip())
    return parsed.scheme == "https" and bool(parsed.hostname)


def check_for_updates(storage: Storage, timeout: float = 12.0) -> dict[str, Any]:
    """Check configured update manifest URL or GitHub repo for a newer Kestrel Launcher release."""
    import requests

    settings = storage.get_settings()
    manifest_url = str(settings.get("update_manifest_url") or "").strip()
    gh_repo = str(settings.get("update_github_repo") or "").strip().strip("/")
    channel = str(settings.get("update_channel") or "stable").lower()

    if not manifest_url and not gh_repo:
        return {
            "ok": True,
            "configured": False,
            "current_version": APP_VERSION,
            "update_available": False,
            "message": "No update server configured yet. Add an update manifest URL or GitHub repo (owner/repo), or install a local update package (.exe / .zip).",
        }

    # 1. Direct JSON manifest URL: {version, download_url, sha256?, notes?, published_at?, kind?}
    if manifest_url:
        if not _is_safe_https_url(manifest_url):
            return {"ok": False, "configured": True, "current_version": APP_VERSION, "error": "Update manifest URL must use https://."}
        try:
            r = requests.get(manifest_url, headers={"User-Agent": f"KestrelLauncher/{APP_VERSION}"}, timeout=timeout)
            if r.status_code != 200:
                return {"ok": False, "configured": True, "current_version": APP_VERSION, "error": f"Update check failed (HTTP {r.status_code})."}
            data = r.json()
            ver = str(data.get("version") or "").strip()
            dl_url = str(data.get("download_url") or "").strip()
            if not ver or not _is_safe_https_url(dl_url):
                return {"ok": False, "configured": True, "current_version": APP_VERSION, "error": "Invalid update manifest format."}
            avail = is_newer_version(ver, APP_VERSION)
            return {
                "ok": True,
                "configured": True,
                "source": "manifest",
                "current_version": APP_VERSION,
                "latest_version": ver,
                "update_available": avail,
                "download_url": dl_url,
                "sha256": str(data.get("sha256") or "").strip().lower(),
                "notes": str(data.get("notes") or "")[:600],
                "published_at": str(data.get("published_at") or "")[:10],
                "kind": "exe" if dl_url.lower().endswith(".exe") else "zip",
            }
        except Exception as exc:
            return {"ok": False, "configured": True, "current_version": APP_VERSION, "error": f"Could not check updates: {exc}"}

    # 2. GitHub Releases API (owner/repo)
    if not re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", gh_repo):
        return {"ok": False, "configured": True, "current_version": APP_VERSION, "error": "GitHub repo must look like owner/repo."}
    try:
        ep = f"https://api.github.com/repos/{gh_repo}/releases" if channel == "beta" else f"https://api.github.com/repos/{gh_repo}/releases/latest"
        r = requests.get(ep, headers={"User-Agent": f"KestrelLauncher/{APP_VERSION}", "Accept": "application/vnd.github+json"}, timeout=timeout)
        if r.status_code != 200:
            return {"ok": False, "configured": True, "current_version": APP_VERSION, "error": f"GitHub returned HTTP {r.status_code}."}
        raw = r.json()
        rel = raw[0] if isinstance(raw, list) and raw else (raw if isinstance(raw, dict) else None)
        if not rel:
            return {"ok": True, "configured": True, "current_version": APP_VERSION, "update_available": False, "message": "No releases published yet."}
        tag = str(rel.get("tag_name") or rel.get("name") or "").strip()
        chosen = None
        for a in (rel.get("assets") or []):
            an = str(a.get("name") or "").lower()
            au = str(a.get("browser_download_url") or "")
            if not _is_safe_https_url(au):
                continue
            if an.endswith(".exe") and "setup" in an:
                chosen = a
                break
            if an.endswith(".zip") and "kestrel" in an and chosen is None:
                chosen = a
        if not chosen:
            return {"ok": True, "configured": True, "current_version": APP_VERSION, "latest_version": tag, "update_available": False, "message": f"Release {tag} has no .exe or .zip asset."}
        dl_url = str(chosen["browser_download_url"])
        return {
            "ok": True,
            "configured": True,
            "source": "github",
            "current_version": APP_VERSION,
            "latest_version": tag,
            "update_available": is_newer_version(tag, APP_VERSION),
            "download_url": dl_url,
            "sha256": "",
            "size_mb": round(int(chosen.get("size") or 0) / (1024 * 1024), 2),
            "notes": str(rel.get("body") or "")[:600],
            "published_at": str(rel.get("published_at") or "")[:10],
            "kind": "exe" if dl_url.lower().endswith(".exe") else "zip",
        }
    except Exception as exc:
        return {"ok": False, "configured": True, "current_version": APP_VERSION, "error": f"Could not reach GitHub: {exc}"}


def _launch_exe_upgrade(exe_path: Path) -> dict[str, Any]:
    """Launch Kestrel Setup in silent upgrade mode targeting APP_ROOT and relaunching when complete."""
    args = [
        str(exe_path),
        "--silent",
        "--upgrade",
        f"--dir={APP_ROOT}",
        "--relaunch",
    ]
    cflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    subprocess.Popen(args, cwd=str(exe_path.parent), close_fds=True, creationflags=cflags)
    return {"ok": True, "mode": "exe", "restart_required": True, "message": "Launching silent updater — Kestrel will restart automatically."}


def _launch_zip_patch(zip_path: Path) -> dict[str, Any]:
    """Validate a patch zip (never overwriting user data/) and apply it via a detached updater script."""
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = [n.replace("\\", "/") for n in zf.namelist() if not n.endswith("/")]
        has_app = any(n.lower() in ("kestrel.pyw", "antigravity.pyw", "ui/app.js") for n in names)
        if not has_app:
            return {"ok": False, "error": "ZIP package does not look like a Kestrel Launcher update."}
        for n in names:
            if ".." in Path(n).parts or n.lower().startswith("data/"):
                return {"ok": False, "error": f"Unsafe entry in update archive: {n}"}

    pid = os.getpid()
    py_exe = sys.executable
    pyw = Path(py_exe).with_name("pythonw.exe")
    launch_exe = str(pyw if pyw.is_file() else py_exe)
    entry_file = str(APP_ROOT / ("Kestrel.pyw" if (APP_ROOT / "Kestrel.pyw").is_file() else "Antigravity.pyw"))
    script_dir = Path(tempfile.gettempdir()) / "kestrel_update_runner"
    script_dir.mkdir(parents=True, exist_ok=True)
    ps1 = script_dir / "apply_update.ps1"
    ps1_content = f'''$ErrorActionPreference = "SilentlyContinue"
$targetPid = {pid}
for ($i = 0; $i -lt 40; $i++) {{
    if (-not (Get-Process -Id $targetPid -ErrorAction SilentlyContinue)) {{ break }}
    Start-Sleep -Milliseconds 300
}}
$appRoot = "{str(APP_ROOT).replace('"', '`"')}"
$zipFile = "{str(zip_path).replace('"', '`"')}"
$stage = Join-Path $env:TEMP "kestrel_patch_stage"
if (Test-Path $stage) {{ Remove-Item $stage -Recurse -Force }}
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::ExtractToDirectory($zipFile, $stage)
Get-ChildItem -Path $stage -Recurse -File | ForEach-Object {{
    $rel = $_.FullName.Substring($stage.Length).TrimStart('\\','/')
    if ($rel.ToLower().StartsWith("data\\") -or $rel.ToLower().StartsWith("data/")) {{ return }}
    $dest = Join-Path $appRoot $rel
    $parent = Split-Path -Parent $dest
    if (-not (Test-Path $parent)) {{ New-Item -ItemType Directory -Path $parent -Force | Out-Null }}
    Copy-Item -LiteralPath $_.FullName -Destination $dest -Force
}}
Remove-Item $stage -Recurse -Force
Start-Process -FilePath "{launch_exe.replace('"', '`"')}" -ArgumentList '"{entry_file.replace('"', '`"')}"' -WorkingDirectory $appRoot
'''
    ps1.write_text(ps1_content, encoding="utf-8")
    cflags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS if os.name == "nt" else 0
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
        close_fds=True,
        creationflags=cflags,
    )
    return {"ok": True, "mode": "zip", "restart_required": True, "message": "Applying update — Kestrel will restart automatically."}


def apply_local_update_package(storage: Storage, package_path: str) -> dict[str, Any]:
    """Apply a user-selected local Kestrel Setup (.exe) or update patch (.zip) while keeping all user data."""
    p = Path(str(package_path or ""))
    if not p.is_file():
        return {"ok": False, "error": "Update file not found."}
    ext = p.suffix.lower()
    if ext not in (".exe", ".zip"):
        return {"ok": False, "error": "Select a Kestrel Setup (.exe) or update archive (.zip)."}
    try:
        create_local_safety_snapshot(storage)
    except Exception:
        pass
    if ext == ".exe":
        return _launch_exe_upgrade(p)
    return _launch_zip_patch(p)


def download_and_apply_update(storage: Storage, download_url: str, expected_sha256: str = "", version: str = "") -> dict[str, Any]:
    """Download an HTTPS update package, verify SHA-256 (if provided), snapshot user data, and apply."""
    import requests

    url = str(download_url or "").strip()
    if not _is_safe_https_url(url):
        return {"ok": False, "error": "Update download URL must use https://."}

    ext = ".exe" if urllib.parse.urlparse(url).path.lower().endswith(".exe") else ".zip"
    dl_dir = DATA_DIR / "_updates"
    dl_dir.mkdir(parents=True, exist_ok=True)
    safe_ver = re.sub(r"[^0-9A-Za-z._-]+", "_", str(version or "latest"))
    dest = dl_dir / f"Kestrel_Update_{safe_ver}{ext}"
    tmp = dest.with_suffix(dest.suffix + ".kestrel_tmp")

    try:
        r = requests.get(url, headers={"User-Agent": f"KestrelLauncher/{APP_VERSION}"}, timeout=180, stream=True)
        if r.status_code != 200:
            return {"ok": False, "error": f"Download failed (HTTP {r.status_code})."}
        total = 0
        with tmp.open("wb") as f:
            for chunk in r.iter_content(chunk_size=262144):
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_UPDATE_BYTES:
                    tmp.unlink(missing_ok=True)
                    return {"ok": False, "error": "Update exceeded 250 MB safety limit."}
                f.write(chunk)
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        return {"ok": False, "error": f"Download error: {exc}"}

    exp = str(expected_sha256 or "").strip().lower()
    if exp and _sha256_file(tmp) != exp:
        tmp.unlink(missing_ok=True)
        return {"ok": False, "error": "SHA-256 verification failed — update aborted."}

    os.replace(str(tmp), str(dest))
    return apply_local_update_package(storage, str(dest))
