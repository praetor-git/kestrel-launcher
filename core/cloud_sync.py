"""Cloud Sync engine — Google Drive for Desktop / OneDrive / Dropbox / Custom Folder + Direct Google Drive OAuth 2.0 (PKCE)."""

from __future__ import annotations

import base64
import hashlib
import html
import http.server
import io
import json
import os
import secrets
import shutil
import socket
import threading
import time
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any

from .storage import (
    ACHIEVEMENTS_DIR,
    APP_VERSION,
    BACKUPS_DIR,
    CLOUD_OAUTH_FILE,
    COVERS_DIR,
    DATA_DIR,
    DLSS_VAULT_DIR,
    HISTORY_FILE,
    LIBRARY_FILE,
    RANKING_ASSETS_DIR,
    SYNC_SNAPSHOTS_DIR,
    Storage,
)

SYNC_FOLDER_NAME = "Kestrel Launcher Sync"
SYNC_BUNDLE_NAME = "Kestrel_CloudSync_v1.zip"
SYNC_MANIFEST_NAME = "Kestrel_CloudSync_manifest.json"
GDRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
GDRIVE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GDRIVE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GDRIVE_API_BASE = "https://www.googleapis.com/drive/v3"
GDRIVE_UPLOAD_BASE = "https://www.googleapis.com/upload/drive/v3"

MAX_SNAPSHOTS = 8
MAX_BUNDLE_BYTES = 1024 * 1024 * 1024  # 1 GB safety cap


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_rel(base: Path, fp: Path) -> str:
    return str(fp.relative_to(base)).replace("\\", "/")


def _get_device_name() -> str:
    return os.environ.get("COMPUTERNAME") or socket.gethostname() or "Windows PC"


def detect_cloud_folders() -> list[dict[str, str]]:
    """Auto-detect installed Google Drive, OneDrive, Dropbox, and iCloud folders on Windows."""
    home = Path(os.environ.get("USERPROFILE", str(Path.home())))
    candidates: list[tuple[str, Path]] = []

    # Google Drive for Desktop often mounts as G:\My Drive (or any drive letter)
    if os.name == "nt":
        for code in range(ord("D"), ord("Z") + 1):
            drv = Path(f"{chr(code)}:\\My Drive")
            if drv.is_dir():
                candidates.append(("Google Drive", drv))
    candidates.extend([
        ("Google Drive", home / "Google Drive"),
        ("Google Drive", home / "My Drive"),
    ])

    # OneDrive
    for env_key in ("OneDriveCommercial", "OneDriveConsumer", "OneDrive"):
        val = os.environ.get(env_key, "").strip()
        if val:
            candidates.append(("OneDrive", Path(val)))
    candidates.append(("OneDrive", home / "OneDrive"))

    # Dropbox / iCloud Drive
    candidates.extend([
        ("Dropbox", home / "Dropbox"),
        ("iCloud Drive", home / "iCloudDrive"),
    ])

    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for label, p in candidates:
        try:
            if p.is_dir():
                key = str(p.resolve()).lower()
                if key not in seen:
                    seen.add(key)
                    found.append({"label": label, "path": str(p)})
        except OSError:
            continue
    return found


def _collect_sync_entries(cfg: dict[str, Any]) -> list[tuple[str, Path]]:
    """Gather all personal data files selected for cloud sync (excludes OAuth secrets & snapshots)."""
    entries: list[tuple[str, Path]] = []
    if LIBRARY_FILE.is_file():
        entries.append(("library.json", LIBRARY_FILE))
    if HISTORY_FILE.is_file():
        entries.append(("history.json", HISTORY_FILE))

    def _add_dir(arc_prefix: str, root: Path, skip_names: set[str] | None = None) -> None:
        if not root.is_dir():
            return
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if not d.startswith("_tmp")]
            for fn in fns:
                if skip_names and fn in skip_names:
                    continue
                if fn.endswith((".tmp", ".kestrel_tmp")):
                    continue
                fp = Path(dp) / fn
                if fp.is_file():
                    entries.append((f"{arc_prefix}/{_safe_rel(root, fp)}", fp))

    if cfg.get("include_saves", True):
        _add_dir("backups", BACKUPS_DIR)
    if cfg.get("include_achievements", True):
        _add_dir("achievements", ACHIEVEMENTS_DIR)
    if cfg.get("include_covers", True):
        _add_dir("covers", COVERS_DIR)
    if cfg.get("include_rankings", True):
        _add_dir("ranking_assets", RANKING_ASSETS_DIR)
    if cfg.get("include_dlss_vault", False):
        _add_dir("vault/dlss", DLSS_VAULT_DIR, skip_names={"manifest_cache.json"})
    return entries


def build_sync_bundle(storage: Storage, out_zip: Path, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Create a SHA-256 verified ZIP containing library, history, saves, achievements, covers & rankings."""
    cfg = cfg or storage.get_settings().get("cloud_sync", {})
    entries = _collect_sync_entries(cfg)
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = out_zip.with_suffix(".zip.kestrel_tmp")

    games = storage.get_games()
    backup_count = sum(1 for arc, _ in entries if arc.startswith("backups/") and arc.lower().endswith(".zip"))
    ach_count = sum(1 for arc, _ in entries if arc.startswith("achievements/"))
    file_hashes: dict[str, str] = {}
    now = time.time()

    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=5) as zf:
        for arc, fp in entries:
            try:
                zf.write(fp, arcname=arc)
                file_hashes[arc] = _sha256_file(fp)[:16]
            except OSError:
                continue
        meta = {
            "format": "kestrel_cloud_sync",
            "format_version": 1,
            "app_version": APP_VERSION,
            "updated_at": now,
            "device_name": _get_device_name(),
            "game_count": len(games),
            "backup_count": backup_count,
            "achievement_files": ach_count,
            "file_count": len(file_hashes),
            "file_hashes": file_hashes,
        }
        zf.writestr("_kestrel_sync_manifest.json", json.dumps(meta, indent=2))

    os.replace(str(tmp_zip), str(out_zip))
    bundle_sha = _sha256_file(out_zip)
    bundle_size = out_zip.stat().st_size

    manifest = {
        "format": "kestrel_cloud_sync",
        "format_version": 1,
        "app_version": APP_VERSION,
        "updated_at": now,
        "device_name": _get_device_name(),
        "game_count": len(games),
        "backup_count": backup_count,
        "achievement_files": ach_count,
        "file_count": len(file_hashes),
        "bundle_size": bundle_size,
        "bundle_sha256": bundle_sha,
    }
    return manifest


def create_local_safety_snapshot(storage: Storage) -> str:
    """Snapshot current local personal data before applying a cloud pull."""
    SYNC_SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    dest = SYNC_SNAPSHOTS_DIR / f"pre_pull_{stamp}.zip"
    cfg = {
        "include_saves": True,
        "include_achievements": True,
        "include_covers": True,
        "include_rankings": True,
        "include_dlss_vault": False,
    }
    build_sync_bundle(storage, dest, cfg=cfg)
    # Trim older snapshots
    snaps = sorted(SYNC_SNAPSHOTS_DIR.glob("pre_pull_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in snaps[MAX_SNAPSHOTS:]:
        old.unlink(missing_ok=True)
    return str(dest)


def list_sync_snapshots() -> list[dict[str, Any]]:
    if not SYNC_SNAPSHOTS_DIR.is_dir():
        return []
    out = []
    for p in sorted(SYNC_SNAPSHOTS_DIR.glob("pre_pull_*.zip"), key=lambda f: f.stat().st_mtime, reverse=True):
        try:
            st = p.stat()
            out.append({"name": p.name, "path": str(p), "size_bytes": st.st_size, "created_at": st.st_mtime})
        except OSError:
            continue
    return out


def apply_sync_bundle(storage: Storage, bundle_zip: Path, expected_sha: str = "") -> dict[str, Any]:
    """Validate, safety-snapshot local data, extract cloud bundle safely, and reload Storage."""
    if not bundle_zip.is_file():
        return {"ok": False, "error": "Sync archive not found."}
    size = bundle_zip.stat().st_size
    if size > MAX_BUNDLE_BYTES:
        return {"ok": False, "error": "Sync archive exceeded safety limit (1 GB)."}

    got_sha = _sha256_file(bundle_zip)
    if expected_sha and got_sha.lower() != expected_sha.lower():
        return {"ok": False, "error": "Cloud sync archive SHA-256 mismatch — aborted to protect local data."}

    snap_path = create_local_safety_snapshot(storage)

    # Preserve current machine's cloud_sync connection settings so pulling from another PC never breaks auth
    cur_cloud_cfg = dict(storage.get_settings().get("cloud_sync", {}))
    allowed_prefixes = ("backups/", "achievements/", "covers/", "ranking_assets/", "vault/dlss/")
    restored = 0
    resolved_data = str(DATA_DIR.resolve())

    with zipfile.ZipFile(bundle_zip, "r") as zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        if "_kestrel_sync_manifest.json" not in names and "library.json" not in names:
            return {"ok": False, "error": "Archive is not a valid Kestrel Cloud Sync bundle."}
        for name in names:
            norm = name.replace("\\", "/")
            if norm == "_kestrel_sync_manifest.json" or norm == "cloud_oauth.json":
                continue
            if ".." in Path(norm).parts or norm.startswith(("/", "\\")):
                continue
            if norm not in ("library.json", "history.json") and not norm.startswith(allowed_prefixes):
                continue
            dest = (DATA_DIR / norm).resolve()
            if not str(dest).startswith(resolved_data):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(dest.suffix + ".kestrel_tmp")
            with zf.open(name) as src, tmp.open("wb") as out:
                shutil.copyfileobj(src, out)
            os.replace(str(tmp), str(dest))
            restored += 1

    storage.reload_from_disk()
    from .saves import invalidate_backup_stats_cache
    invalidate_backup_stats_cache()
    # Keep local provider/folder/OAuth config intact and record latest pull SHA
    cur_cloud_cfg["last_sync_at"] = time.time()
    cur_cloud_cfg["last_sync_dir"] = "pull"
    cur_cloud_cfg["last_sync_sha"] = got_sha
    storage.update_settings({"cloud_sync": cur_cloud_cfg})

    return {
        "ok": True,
        "restored_files": restored,
        "safety_snapshot": snap_path,
        "sha256": got_sha,
        "games": len(storage.get_games()),
    }


def _target_sync_dir(folder_path: str) -> Path:
    base = Path(folder_path)
    if base.name.lower() == SYNC_FOLDER_NAME.lower():
        return base
    return base / SYNC_FOLDER_NAME


# ==========================================================
# Direct Google Drive API (OAuth 2.0 PKCE Loopback)
# ==========================================================
def _load_oauth_token() -> dict[str, Any]:
    if not CLOUD_OAUTH_FILE.is_file():
        return {}
    try:
        data = json.loads(CLOUD_OAUTH_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_oauth_token(data: dict[str, Any]) -> None:
    CLOUD_OAUTH_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CLOUD_OAUTH_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(CLOUD_OAUTH_FILE))


def gdrive_sign_out(storage: Storage) -> dict[str, Any]:
    CLOUD_OAUTH_FILE.unlink(missing_ok=True)
    storage.update_settings({"cloud_sync": {"gdrive_folder_id": ""}})
    return {"ok": True}


def gdrive_status(storage: Storage) -> dict[str, Any]:
    tok = _load_oauth_token()
    cfg = storage.get_settings().get("cloud_sync", {})
    return {
        "connected": bool(tok.get("refresh_token") or tok.get("access_token")),
        "email": str(tok.get("email") or ""),
        "has_client_id": bool(str(cfg.get("gdrive_client_id") or "").strip()),
        "expires_at": float(tok.get("expires_at") or 0),
    }


def gdrive_sign_in(storage: Storage, client_id: str, client_secret: str = "", timeout: int = 180) -> dict[str, Any]:
    """Run OAuth 2.0 PKCE authorization-code flow with local loopback server."""
    import requests
    import webbrowser

    cid = str(client_id or "").strip()
    csec = str(client_secret or "").strip()
    if not cid:
        return {"ok": False, "error": "Enter your Google Cloud OAuth Desktop Client ID first."}

    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    state = secrets.token_urlsafe(20)
    result: dict[str, str] = {}
    done = threading.Event()

    class _CbHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            got_state = (qs.get("state") or [""])[0]
            if got_state != state:
                result["error"] = "OAuth state mismatch."
            elif "error" in qs:
                result["error"] = qs["error"][0]
            elif "code" in qs:
                result["code"] = qs["code"][0]
            else:
                result["error"] = "No authorization code returned."
            ok_msg = "Kestrel Launcher is now connected to Google Drive. You may close this tab."
            err_msg = f"Connection failed: {html.escape(result.get('error', 'unknown'))}"
            body = f"<html><body style='font-family:sans-serif;background:#0c0e13;color:#f1f4f9;padding:48px;text-align:center'><h2>{'Connected!' if 'code' in result else 'Sign-In Error'}</h2><p>{ok_msg if 'code' in result else err_msg}</p></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))
            done.set()

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    redirect_uri = f"http://127.0.0.1:{port}/callback"
    srv = http.server.HTTPServer(("127.0.0.1", port), _CbHandler)
    th = threading.Thread(target=srv.handle_request, daemon=True)
    th.start()

    params = {
        "client_id": cid,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": f"{GDRIVE_SCOPE} email",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    auth_url = f"{GDRIVE_AUTH_URL}?{urllib.parse.urlencode(params)}"
    webbrowser.open(auth_url)

    finished = done.wait(timeout=timeout)
    try:
        srv.server_close()
    except Exception:
        pass
    if not finished:
        return {"ok": False, "error": "Timed out waiting for Google sign-in."}
    if result.get("error"):
        return {"ok": False, "error": f"Google sign-in failed: {result['error']}"}

    token_data = {
        "client_id": cid,
        "code": result["code"],
        "code_verifier": verifier,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }
    if csec:
        token_data["client_secret"] = csec

    try:
        r = requests.post(GDRIVE_TOKEN_URL, data=token_data, timeout=20)
        js = r.json()
    except Exception as exc:
        return {"ok": False, "error": f"Token exchange failed: {exc}"}

    if r.status_code != 200 or not js.get("access_token"):
        return {"ok": False, "error": js.get("error_description") or js.get("error") or f"HTTP {r.status_code}"}

    email = ""
    id_tok = js.get("id_token", "")
    if id_tok and "." in id_tok:
        try:
            payload_b64 = id_tok.split(".")[1]
            payload_b64 += "=" * (-len(payload_b64) % 4)
            email = str(json.loads(base64.urlsafe_b64decode(payload_b64)).get("email") or "")
        except Exception:
            pass

    _save_oauth_token({
        "access_token": js["access_token"],
        "refresh_token": js.get("refresh_token", ""),
        "expires_at": time.time() + int(js.get("expires_in", 3600)) - 60,
        "email": email,
    })
    storage.update_settings({
        "cloud_sync": {
            "provider": "gdrive",
            "gdrive_client_id": cid,
            "gdrive_client_secret": csec,
        }
    })
    return {"ok": True, "email": email}


def _gdrive_access_token(storage: Storage) -> tuple[str, str]:
    import requests
    tok = _load_oauth_token()
    if not tok:
        return ("", "Not signed in to Google Drive.")
    if tok.get("access_token") and float(tok.get("expires_at") or 0) > time.time():
        return (str(tok["access_token"]), "")
    rt = str(tok.get("refresh_token") or "")
    cfg = storage.get_settings().get("cloud_sync", {})
    cid = str(cfg.get("gdrive_client_id") or "").strip()
    csec = str(cfg.get("gdrive_client_secret") or "").strip()
    if not rt or not cid:
        return ("", "Session expired. Please sign in to Google Drive again.")
    payload = {"client_id": cid, "refresh_token": rt, "grant_type": "refresh_token"}
    if csec:
        payload["client_secret"] = csec
    try:
        r = requests.post(GDRIVE_TOKEN_URL, data=payload, timeout=20)
        js = r.json()
        if r.status_code != 200 or not js.get("access_token"):
            return ("", js.get("error_description") or "Could not refresh Google token.")
        tok["access_token"] = js["access_token"]
        tok["expires_at"] = time.time() + int(js.get("expires_in", 3600)) - 60
        _save_oauth_token(tok)
        return (str(tok["access_token"]), "")
    except Exception as exc:
        return ("", f"Google token refresh failed: {exc}")


def _gdrive_ensure_folder(storage: Storage, token: str) -> tuple[str, str]:
    import requests
    headers = {"Authorization": f"Bearer {token}"}
    saved_id = str(storage.get_settings().get("cloud_sync", {}).get("gdrive_folder_id") or "").strip()
    if saved_id:
        try:
            chk = requests.get(f"{GDRIVE_API_BASE}/files/{saved_id}", params={"fields": "id,trashed"}, headers=headers, timeout=15)
            if chk.status_code == 200 and not chk.json().get("trashed"):
                return (saved_id, "")
        except Exception:
            pass
    q = f"name = '{SYNC_FOLDER_NAME}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    r = requests.get(f"{GDRIVE_API_BASE}/files", params={"q": q, "fields": "files(id,name)", "pageSize": 5}, headers=headers, timeout=15)
    if r.status_code == 200:
        files = r.json().get("files") or []
        if files:
            fid = str(files[0]["id"])
            storage.update_settings({"cloud_sync": {"gdrive_folder_id": fid}})
            return (fid, "")
    cr = requests.post(
        f"{GDRIVE_API_BASE}/files",
        headers={**headers, "Content-Type": "application/json"},
        json={"name": SYNC_FOLDER_NAME, "mimeType": "application/vnd.google-apps.folder"},
        timeout=15,
    )
    if cr.status_code not in (200, 201):
        return ("", f"Could not create Drive folder (HTTP {cr.status_code}).")
    fid = str(cr.json()["id"])
    storage.update_settings({"cloud_sync": {"gdrive_folder_id": fid}})
    return (fid, "")


def _gdrive_find_file(token: str, folder_id: str, name: str) -> str:
    import requests
    q = f"name = '{name}' and '{folder_id}' in parents and trashed = false"
    r = requests.get(
        f"{GDRIVE_API_BASE}/files",
        params={"q": q, "fields": "files(id,name,modifiedTime,size)", "pageSize": 5},
        headers={"Authorization": f"Bearer {token}"},
        timeout=15,
    )
    if r.status_code == 200:
        files = r.json().get("files") or []
        if files:
            return str(files[0]["id"])
    return ""


def _gdrive_upload_file(token: str, folder_id: str, name: str, file_path: Path, mime_type: str) -> tuple[bool, str]:
    import requests
    existing_id = _gdrive_find_file(token, folder_id, name)
    headers = {"Authorization": f"Bearer {token}"}
    meta = {"name": name} if existing_id else {"name": name, "parents": [folder_id]}
    url = f"{GDRIVE_UPLOAD_BASE}/files/{existing_id}?uploadType=multipart" if existing_id else f"{GDRIVE_UPLOAD_BASE}/files?uploadType=multipart"
    method = requests.patch if existing_id else requests.post
    with file_path.open("rb") as f:
        files = {
            "metadata": ("metadata", json.dumps(meta), "application/json; charset=UTF-8"),
            "file": (name, f, mime_type),
        }
        r = method(url, headers=headers, files=files, timeout=180)
    if r.status_code in (200, 201):
        return (True, "")
    return (False, f"Google Drive upload failed (HTTP {r.status_code}).")


def _gdrive_download_file(token: str, file_id: str, dest: Path) -> tuple[bool, str]:
    import requests
    r = requests.get(
        f"{GDRIVE_API_BASE}/files/{file_id}",
        params={"alt": "media"},
        headers={"Authorization": f"Bearer {token}"},
        stream=True,
        timeout=180,
    )
    if r.status_code != 200:
        return (False, f"Google Drive download failed (HTTP {r.status_code}).")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as f:
        for chunk in r.iter_content(chunk_size=262144):
            f.write(chunk)
    return (True, "")


# ==========================================================
# Unified High-Level Cloud Sync API
# ==========================================================
def get_cloud_status(storage: Storage) -> dict[str, Any]:
    cfg = storage.get_settings().get("cloud_sync", {})
    provider = str(cfg.get("provider") or "folder")
    folder_path = str(cfg.get("folder_path") or "").strip()
    remote_manifest: dict[str, Any] | None = None

    if provider == "folder" and folder_path and Path(folder_path).is_dir():
        mp = _target_sync_dir(folder_path) / SYNC_MANIFEST_NAME
        if mp.is_file():
            try:
                remote_manifest = json.loads(mp.read_text(encoding="utf-8"))
            except Exception:
                remote_manifest = None

    return {
        "ok": True,
        "provider": provider,
        "config": cfg,
        "detected_folders": detect_cloud_folders(),
        "gdrive": gdrive_status(storage),
        "remote_manifest": remote_manifest,
        "snapshots": list_sync_snapshots(),
    }


def cloud_push(storage: Storage) -> dict[str, Any]:
    cfg = storage.get_settings().get("cloud_sync", {})
    provider = str(cfg.get("provider") or "folder")
    tmp_dir = DATA_DIR / "_sync_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_zip = tmp_dir / SYNC_BUNDLE_NAME
    tmp_manifest = tmp_dir / SYNC_MANIFEST_NAME

    try:
        manifest = build_sync_bundle(storage, tmp_zip, cfg=cfg)
        tmp_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        if provider == "gdrive":
            token, err = _gdrive_access_token(storage)
            if not token:
                return {"ok": False, "error": err}
            fid, err = _gdrive_ensure_folder(storage, token)
            if not fid:
                return {"ok": False, "error": err}
            ok1, err1 = _gdrive_upload_file(token, fid, SYNC_BUNDLE_NAME, tmp_zip, "application/zip")
            if not ok1:
                return {"ok": False, "error": err1}
            ok2, err2 = _gdrive_upload_file(token, fid, SYNC_MANIFEST_NAME, tmp_manifest, "application/json")
            if not ok2:
                return {"ok": False, "error": err2}
        else:
            fp = str(cfg.get("folder_path") or "").strip()
            if not fp or not Path(fp).is_dir():
                return {"ok": False, "error": "Select a valid Google Drive, OneDrive, Dropbox, or Cloud Sync folder first."}
            target = _target_sync_dir(fp)
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(tmp_zip, target / SYNC_BUNDLE_NAME)
            shutil.copy2(tmp_manifest, target / SYNC_MANIFEST_NAME)

        storage.update_settings({
            "cloud_sync": {
                "last_sync_at": manifest["updated_at"],
                "last_sync_dir": "push",
                "last_sync_sha": manifest["bundle_sha256"],
            }
        })
        return {"ok": True, "action": "push", "manifest": manifest}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def cloud_pull(storage: Storage) -> dict[str, Any]:
    cfg = storage.get_settings().get("cloud_sync", {})
    provider = str(cfg.get("provider") or "folder")
    tmp_dir = DATA_DIR / "_sync_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_zip = tmp_dir / SYNC_BUNDLE_NAME
    remote_manifest: dict[str, Any] = {}

    try:
        if provider == "gdrive":
            token, err = _gdrive_access_token(storage)
            if not token:
                return {"ok": False, "error": err}
            fid, err = _gdrive_ensure_folder(storage, token)
            if not fid:
                return {"ok": False, "error": err}
            man_id = _gdrive_find_file(token, fid, SYNC_MANIFEST_NAME)
            zip_id = _gdrive_find_file(token, fid, SYNC_BUNDLE_NAME)
            if not zip_id:
                return {"ok": False, "error": "No Kestrel sync bundle found in Google Drive yet. Push first!"}
            if man_id:
                mp = tmp_dir / SYNC_MANIFEST_NAME
                okm, _ = _gdrive_download_file(token, man_id, mp)
                if okm and mp.is_file():
                    try:
                        remote_manifest = json.loads(mp.read_text(encoding="utf-8"))
                    except Exception:
                        pass
            okz, errz = _gdrive_download_file(token, zip_id, tmp_zip)
            if not okz:
                return {"ok": False, "error": errz}
        else:
            fp = str(cfg.get("folder_path") or "").strip()
            if not fp or not Path(fp).is_dir():
                return {"ok": False, "error": "Select a valid Cloud Sync folder first."}
            target = _target_sync_dir(fp)
            src_zip = target / SYNC_BUNDLE_NAME
            src_man = target / SYNC_MANIFEST_NAME
            if not src_zip.is_file():
                return {"ok": False, "error": f"No sync bundle found in {target}. Push first!"}
            if src_man.is_file():
                try:
                    remote_manifest = json.loads(src_man.read_text(encoding="utf-8"))
                except Exception:
                    pass
            shutil.copy2(src_zip, tmp_zip)

        res = apply_sync_bundle(storage, tmp_zip, expected_sha=str(remote_manifest.get("bundle_sha256") or ""))
        res["action"] = "pull"
        res["manifest"] = remote_manifest
        return res
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def cloud_smart_sync(storage: Storage) -> dict[str, Any]:
    """Compare remote vs local timestamps/SHA and push or pull safely."""
    cfg = storage.get_settings().get("cloud_sync", {})
    provider = str(cfg.get("provider") or "folder")
    last_local_sync = float(cfg.get("last_sync_at") or 0)
    last_sha = str(cfg.get("last_sync_sha") or "")
    remote_manifest: dict[str, Any] | None = None

    if provider == "gdrive":
        token, err = _gdrive_access_token(storage)
        if not token:
            return {"ok": False, "error": err}
        fid, err = _gdrive_ensure_folder(storage, token)
        if not fid:
            return {"ok": False, "error": err}
        man_id = _gdrive_find_file(token, fid, SYNC_MANIFEST_NAME)
        if man_id:
            import requests
            r = requests.get(f"{GDRIVE_API_BASE}/files/{man_id}", params={"alt": "media"}, headers={"Authorization": f"Bearer {token}"}, timeout=15)
            if r.status_code == 200:
                try:
                    remote_manifest = r.json()
                except Exception:
                    remote_manifest = None
    else:
        fp = str(cfg.get("folder_path") or "").strip()
        if not fp or not Path(fp).is_dir():
            return {"ok": False, "error": "Select a valid Cloud Sync folder first."}
        mp = _target_sync_dir(fp) / SYNC_MANIFEST_NAME
        if mp.is_file():
            try:
                remote_manifest = json.loads(mp.read_text(encoding="utf-8"))
            except Exception:
                remote_manifest = None

    if not remote_manifest:
        return cloud_push(storage)

    rem_ts = float(remote_manifest.get("updated_at") or 0)
    rem_sha = str(remote_manifest.get("bundle_sha256") or "")
    if rem_sha and rem_sha == last_sha and last_local_sync > 0:
        # Check whether local library/history changed since last sync
        local_mtime = max(
            LIBRARY_FILE.stat().st_mtime if LIBRARY_FILE.is_file() else 0,
            HISTORY_FILE.stat().st_mtime if HISTORY_FILE.is_file() else 0,
        )
        if local_mtime <= last_local_sync + 2:
            return {"ok": True, "action": "noop", "message": "Already up to date with cloud.", "manifest": remote_manifest}
        return cloud_push(storage)

    if rem_ts > last_local_sync + 2:
        return cloud_pull(storage)
    return cloud_push(storage)


def restore_local_snapshot(storage: Storage, snapshot_path: str) -> dict[str, Any]:
    p = Path(snapshot_path).resolve()
    if not str(p).startswith(str(SYNC_SNAPSHOTS_DIR.resolve())) or not p.is_file():
        return {"ok": False, "error": "Snapshot file not found."}
    return apply_sync_bundle(storage, p)
