"""Thread-safe atomic JSON storage, app paths, and default configuration."""

from __future__ import annotations

import copy
import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

APP_VERSION = "1.2.0"
APP_NAME = "Kestrel"
APP_REPO_SLUG = "praetor-git/kestrel-launcher"
APP_REPO_URL = f"https://github.com/{APP_REPO_SLUG}"

APP_ROOT = Path(__file__).resolve().parent.parent


def _resolve_data_dir() -> Path:
    """Keep user data separate from installed binaries so updates never overwrite personal files."""
    if (APP_ROOT / "portable.flag").is_file():
        return APP_ROOT / "data"
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    is_installed = (APP_ROOT / "installed.flag").is_file()
    legacy_data = APP_ROOT / "data"
    # Existing dev/portable workspaces with data/library.json keep using it seamlessly
    if not is_installed and (legacy_data / "library.json").is_file():
        return legacy_data
    if local_app:
        target = Path(local_app) / "Kestrel Launcher" / "data"
    else:
        target = Path.home() / ".kestrel-launcher" / "data"
    # One-time non-destructive migration if an installed folder still contains legacy data/
    if is_installed and (legacy_data / "library.json").is_file() and not (target / "library.json").is_file():
        try:
            target.mkdir(parents=True, exist_ok=True)
            for dp, _dns, fns in os.walk(legacy_data):
                rel = Path(dp).relative_to(legacy_data)
                dest_dir = target / rel
                dest_dir.mkdir(parents=True, exist_ok=True)
                for fn in fns:
                    src = Path(dp) / fn
                    dst = dest_dir / fn
                    if not dst.exists():
                        shutil.copy2(src, dst)
        except OSError:
            pass
    return target


DATA_DIR = _resolve_data_dir()
BACKUPS_DIR = DATA_DIR / "backups"
COVERS_DIR = DATA_DIR / "covers"
VAULT_DIR = DATA_DIR / "vault"
DLSS_VAULT_DIR = VAULT_DIR / "dlss"
OPTISCALER_VAULT_DIR = VAULT_DIR / "optiscaler"
RANKING_ASSETS_DIR = DATA_DIR / "ranking_assets"
ACHIEVEMENTS_DIR = DATA_DIR / "achievements"
LOGS_DIR = DATA_DIR / "logs"
SYNC_SNAPSHOTS_DIR = DATA_DIR / "sync_snapshots"

LIBRARY_FILE = DATA_DIR / "library.json"
HISTORY_FILE = DATA_DIR / "history.json"
CLOUD_OAUTH_FILE = DATA_DIR / "cloud_oauth.json"


def ensure_dirs() -> None:
    for d in (
        DATA_DIR, BACKUPS_DIR, COVERS_DIR, VAULT_DIR, DLSS_VAULT_DIR,
        OPTISCALER_VAULT_DIR, RANKING_ASSETS_DIR, ACHIEVEMENTS_DIR,
        LOGS_DIR, SYNC_SNAPSHOTS_DIR,
    ):
        d.mkdir(parents=True, exist_ok=True)


DEFAULT_SETTINGS: dict[str, Any] = {
    "language": "en",  # en | fa
    "ui_mode": "detailed",  # simple | detailed
    "onboarding_completed": False,
    "theme": "obsidian",
    "custom_accent": "",
    "adaptive_accent": True,
    "motion": "full",  # full | reduced | instant
    "smooth_scroll": True,
    "ui_scale": 100,  # 90 | 100 | 110 | 120
    "roundness": "balanced",  # sharp | balanced | rounded
    "show_hero": True,
    "show_card_badges": True,
    "show_card_playtime": True,
    "keep_sidebar_in_detail": True,
    "startup_view": "library",  # library | favorites | rankings | stats
    "view_mode": "grid",  # grid | list
    "card_size": "medium",  # compact | medium | large
    "auto_backup_on_launch": True,
    "auto_backup_on_exit": True,
    "backup_retention": 15,
    "minimize_on_launch": False,
    "restore_on_exit": True,
    "close_action": "ask",  # ask | tray | exit
    "break_reminder_minutes": 0,
    "auto_fetch_covers": True,
    "auto_fetch_genres": True,
    "steamgriddb_api_key": "",
    "steam_api_key": "",
    "trophy_popups": True,
    "trophy_sound": True,
    "scan_folders": [],
    "media_folders": [],
    "optiscaler_source_path": "",
    "dlss_nr_source_path": "",
    "default_proxy_dll": "dxgi.dll",
    "opti_default_upscaler": "auto",  # auto | dlss | xess | fsr31 | fsr4 | fsr22
    "opti_default_enable_nr": True,
    "opti_default_include_fakenvapi": True,
    "opti_default_safe_dlaa": True,
    "opti_default_spoof_gpu": False,
    "opti_default_fsr4_nvidia": False,
    "opti_default_overlay_key": "Insert",  # Insert | Home | End | PageUp | F9 | F10 | F11
    "opti_auto_backup_before_install": True,
    "dlss_default_preset": 11,  # 0 Default, 10 J, 11 K, 12 L, 13 M, 1-6 A-F
    "dlss_default_backend": "auto",  # auto | optiscaler | dlsstweaks
    "dlss_auto_backup_dll": True,
    "dlss_prefer_latest_vault": True,
    "dlss_auto_rescan_after_swap": True,
    "auto_check_updates": True,
    "update_channel": "stable",  # stable | beta
    "update_manifest_url": "",
    "update_github_repo": APP_REPO_SLUG,
    "cloud_sync": {
        "provider": "folder",  # folder | gdrive
        "folder_path": "",
        "auto_sync": False,
        "include_saves": True,
        "include_achievements": True,
        "include_covers": True,
        "include_rankings": True,
        "include_dlss_vault": False,
        "last_sync_at": 0,
        "last_sync_dir": "",  # push | pull | noop
        "last_sync_sha": "",
        "gdrive_client_id": "",
        "gdrive_client_secret": "",
        "gdrive_folder_id": "",
    },
    "window": {
        "width": 1340,
        "height": 840,
        "x": None,
        "y": None,
        "maximized": False,
    },
    "sort_by": "last_played",  # title | last_played | playtime | added
    "sidebar_collapsed": False,
}

DEFAULT_RANKINGS: dict[str, Any] = {
    "tier_lists": [
        {
            "id": "default_tier",
            "title": "My Games Tier List",
            "rows": [
                {"id": "s", "label": "S", "color": "#e05a65", "items": []},
                {"id": "a", "label": "A", "color": "#e68a4c", "items": []},
                {"id": "b", "label": "B", "color": "#d9b44a", "items": []},
                {"id": "c", "label": "C", "color": "#5aa87c", "items": []},
                {"id": "d", "label": "D", "color": "#4f8ec9", "items": []},
                {"id": "f", "label": "F", "color": "#7b6ea8", "items": []},
            ],
            "updated_at": 0,
        }
    ],
    "top_lists": [
        {
            "id": "default_top10",
            "title": "All-Time Top 10",
            "limit": 10,
            "items": [],  # [{type:"game"|"custom", id, title?, image_url?, note?}]
            "updated_at": 0,
        }
    ],
}

DEFAULT_LIBRARY: dict[str, Any] = {
    "version": 3,
    "settings": DEFAULT_SETTINGS,
    "games": [],
    "collections": ["Favorites", "Action", "RPG", "Adventure", "Indie"],
    "collection_colors": {},
    "dlss_vault": [],
    "optiscaler_packages": [],
    "rankings": DEFAULT_RANKINGS,
}

DEFAULT_HISTORY: dict[str, Any] = {
    "version": 1,
    "sessions": [],  # [{id, game_id, game_title, started_at, ended_at, duration_sec, exit_code, backup_pre, backup_post, note}]
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = copy.deepcopy(v)
    return result


class Storage:
    """Thread-safe JSON persistence with atomic writes and automatic backups."""

    def __init__(self) -> None:
        ensure_dirs()
        self._lock = threading.RLock()
        self._library: dict[str, Any] = self._load_json(LIBRARY_FILE, DEFAULT_LIBRARY)
        self._history: dict[str, Any] = self._load_json(HISTORY_FILE, DEFAULT_HISTORY)
        # Ensure all newly introduced default keys exist
        self._library = _deep_merge(DEFAULT_LIBRARY, self._library)
        self._history = _deep_merge(DEFAULT_HISTORY, self._history)

    def _load_json(self, path: Path, default: dict[str, Any]) -> dict[str, Any]:
        if not path.exists():
            return copy.deepcopy(default)
        try:
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            # Backup corrupted file instead of silently overwriting
            corrupt = path.with_suffix(f".corrupt.{int(time.time())}.json")
            try:
                shutil.copy2(path, corrupt)
            except Exception:
                pass
        return copy.deepcopy(default)

    def _save_json(self, path: Path, data: dict[str, Any]) -> None:
        ensure_dirs()
        tmp = path.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    # --- Settings ---
    def get_settings(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._library["settings"])

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._library["settings"] = _deep_merge(self._library["settings"], patch)
            self._save_json(LIBRARY_FILE, self._library)
            return copy.deepcopy(self._library["settings"])

    # --- Library / Games ---
    def get_library(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._library)

    def get_games(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._library["games"])

    def get_game(self, game_id: str) -> dict[str, Any] | None:
        with self._lock:
            for g in self._library["games"]:
                if g["id"] == game_id:
                    return copy.deepcopy(g)
        return None

    def find_game_by_exe(self, exe_path: str) -> dict[str, Any] | None:
        norm = os.path.normcase(os.path.normpath(exe_path))
        with self._lock:
            for g in self._library["games"]:
                if os.path.normcase(os.path.normpath(g.get("exe_path", ""))) == norm:
                    return copy.deepcopy(g)
        return None

    def make_game_record(
        self,
        title: str,
        exe_path: str,
        install_dir: str,
        engine: str = "Unknown",
        engine_version: str = "",
        steam_appid: str = "",
        nexus_slug: str = "",
        binary_dir: str = "",
    ) -> dict[str, Any]:
        now = time.time()
        return {
            "id": uuid.uuid4().hex[:12],
            "title": title.strip(),
            "exe_path": exe_path,
            "install_dir": install_dir,
            "binary_dir": binary_dir or str(Path(exe_path).parent),
            "working_dir": str(Path(exe_path).parent),
            "launch_args": "",
            "run_as_admin": False,
            "engine": engine,
            "engine_version": engine_version,
            "steam_appid": steam_appid,
            "nexus_slug": nexus_slug,
            "nexus_url": f"https://www.nexusmods.com/{nexus_slug}/mods/" if nexus_slug else "",
            "favorite": False,
            "hidden": False,
            "collections": [],
            "genres": [],
            "developer": "",
            "release_year": "",
            "description": "",
            "tags": [],
            "notes": "",
            "rating": 0,
            "added_at": now,
            "last_played": 0,
            "playtime_sec": 0,
            "play_count": 0,
            "status": "Backlog",  # Playing | Completed | Backlog | On Hold
            "save_paths": [],  # [{path, label, source, enabled}]
            "auto_backup": True,
            "cover_path": "",
            "hero_path": "",
            "logo_path": "",
            "accent_color": "#58a6ff",
            "optiscaler": {
                "installed": False,
                "proxy_dll": "",
                "dlss_nr": False,
                "package_name": "",
                "installed_at": 0,
            },
            "dlss_info": {
                "version": "",
                "product_version": "",
                "preset": "",
            },
            "flags": {
                "ca_disabled": False,
                "ue_tweaked": False,
            },
        }

    def add_game(self, game: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._library["games"].append(copy.deepcopy(game))
            self._save_json(LIBRARY_FILE, self._library)
            return copy.deepcopy(game)

    def update_game(self, game_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            for i, g in enumerate(self._library["games"]):
                if g["id"] == game_id:
                    merged = _deep_merge(g, patch)
                    self._library["games"][i] = merged
                    self._save_json(LIBRARY_FILE, self._library)
                    return copy.deepcopy(merged)
        return None

    def delete_game(self, game_id: str) -> bool:
        with self._lock:
            before = len(self._library["games"])
            self._library["games"] = [g for g in self._library["games"] if g["id"] != game_id]
            if len(self._library["games"]) != before:
                self._save_json(LIBRARY_FILE, self._library)
                return True
        return False

    # --- Collections (Editable Sidebar Folders) ---
    def reload_from_disk(self) -> None:
        """Reload library.json & history.json into memory (used after Cloud Sync pull)."""
        with self._lock:
            lib = self._load_json(LIBRARY_FILE, DEFAULT_LIBRARY)
            hist = self._load_json(HISTORY_FILE, DEFAULT_HISTORY)
            self._library = _deep_merge(DEFAULT_LIBRARY, lib)
            self._history = _deep_merge(DEFAULT_HISTORY, hist)

    def add_collection(self, name: str, color: str = "") -> list[str]:
        clean = name.strip()
        with self._lock:
            if not clean:
                return list(self._library["collections"])
            changed = False
            if clean not in self._library["collections"]:
                self._library["collections"].append(clean)
                changed = True
            if color:
                colors = self._library.setdefault("collection_colors", {})
                if colors.get(clean) != color:
                    colors[clean] = color
                    changed = True
            if changed:
                self._save_json(LIBRARY_FILE, self._library)
            return list(self._library["collections"])

    def get_collection_colors(self) -> dict[str, str]:
        with self._lock:
            return dict(self._library.get("collection_colors", {}))

    def rename_collection(self, old_name: str, new_name: str, color: str | None = None) -> dict[str, Any]:
        old_c = old_name.strip()
        new_c = new_name.strip()
        if not old_c or not new_c:
            return {"ok": False, "error": "Folder name cannot be empty."}
        with self._lock:
            cols = self._library["collections"]
            if old_c not in cols:
                return {"ok": False, "error": "Folder not found."}
            if new_c != old_c and new_c in cols:
                return {"ok": False, "error": f'A folder named "{new_c}" already exists.'}
            idx = cols.index(old_c)
            cols[idx] = new_c
            colors = self._library.setdefault("collection_colors", {})
            if new_c != old_c and old_c in colors:
                colors[new_c] = colors.pop(old_c)
            if color is not None:
                if color:
                    colors[new_c] = color
                else:
                    colors.pop(new_c, None)
            if new_c != old_c:
                for g in self._library["games"]:
                    gcols = g.get("collections") or []
                    if old_c in gcols:
                        g["collections"] = list(dict.fromkeys([new_c if x == old_c else x for x in gcols]))
            self._save_json(LIBRARY_FILE, self._library)
            return {"ok": True, "collections": list(cols), "collection_colors": dict(colors)}

    def delete_collection(self, name: str) -> dict[str, Any]:
        clean = name.strip()
        with self._lock:
            cols = self._library["collections"]
            if clean not in cols:
                return {"ok": False, "error": "Folder not found."}
            self._library["collections"] = [c for c in cols if c != clean]
            self._library.setdefault("collection_colors", {}).pop(clean, None)
            for g in self._library["games"]:
                if clean in (g.get("collections") or []):
                    g["collections"] = [x for x in g["collections"] if x != clean]
            self._save_json(LIBRARY_FILE, self._library)
            return {"ok": True, "collections": list(self._library["collections"]), "collection_colors": dict(self._library.get("collection_colors", {}))}

    def set_collection_games(self, name: str, game_ids: list[str]) -> dict[str, Any]:
        clean = name.strip()
        wanted = set(game_ids or [])
        with self._lock:
            if clean not in self._library["collections"]:
                return {"ok": False, "error": "Folder not found."}
            for g in self._library["games"]:
                gcols = list(g.get("collections") or [])
                has = clean in gcols
                should = g["id"] in wanted
                if should and not has:
                    gcols.append(clean)
                    g["collections"] = gcols
                elif has and not should:
                    g["collections"] = [x for x in gcols if x != clean]
            self._save_json(LIBRARY_FILE, self._library)
            return {"ok": True}

    # --- Vaults ---
    def get_dlss_vault(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._library["dlss_vault"])

    def set_dlss_vault(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self._lock:
            self._library["dlss_vault"] = copy.deepcopy(items)
            self._save_json(LIBRARY_FILE, self._library)
            return copy.deepcopy(self._library["dlss_vault"])

    def get_optiscaler_packages(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._library["optiscaler_packages"])

    def set_optiscaler_packages(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self._lock:
            self._library["optiscaler_packages"] = copy.deepcopy(items)
            self._save_json(LIBRARY_FILE, self._library)
            return copy.deepcopy(self._library["optiscaler_packages"])

    # --- History ---
    def get_history(self, game_id: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
        with self._lock:
            sessions = self._history["sessions"]
            if game_id:
                sessions = [s for s in sessions if s.get("game_id") == game_id]
            return copy.deepcopy(list(reversed(sessions))[:limit])

    def add_session(self, session: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._history["sessions"].append(copy.deepcopy(session))
            # Update game totals
            gid = session.get("game_id")
            dur = int(session.get("duration_sec", 0))
            for i, g in enumerate(self._library["games"]):
                if g["id"] == gid:
                    g["playtime_sec"] = int(g.get("playtime_sec", 0)) + max(0, dur)
                    g["play_count"] = int(g.get("play_count", 0)) + 1
                    g["last_played"] = session.get("ended_at") or session.get("started_at") or time.time()
                    if g.get("status") == "Backlog":
                        g["status"] = "Playing"
                    self._library["games"][i] = g
                    break
            self._save_json(HISTORY_FILE, self._history)
            self._save_json(LIBRARY_FILE, self._library)
            return copy.deepcopy(session)

    # --- Rankings (Tier Lists & Top 10) ---
    def get_rankings(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._library.get("rankings", DEFAULT_RANKINGS))

    def set_rankings(self, rankings: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._library["rankings"] = copy.deepcopy(rankings)
            self._save_json(LIBRARY_FILE, self._library)
            return copy.deepcopy(self._library["rankings"])

    # --- Export / Import ---
    def export_bundle(self, target_path: str) -> dict[str, Any]:
        with self._lock:
            payload = {
                "app": "Kestrel Launcher",
                "exported_at": time.time(),
                "library": self._library,
                "history": self._history,
            }
            with open(target_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            return {"ok": True, "path": target_path, "games": len(self._library["games"])}

    def import_bundle(self, source_path: str) -> dict[str, Any]:
        with open(source_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        if not isinstance(payload, dict) or "library" not in payload:
            return {"ok": False, "error": "Invalid Kestrel export file."}
        if payload.get("app") and payload.get("app") not in ("Kestrel Launcher", "Antigravity Launcher"):
            return {"ok": False, "error": "Unrecognized backup export format."}
        with self._lock:
            # Backup existing first
            stamp = time.strftime("%Y%m%d_%H%M%S")
            if LIBRARY_FILE.exists():
                shutil.copy2(LIBRARY_FILE, DATA_DIR / f"library.pre_import_{stamp}.json")
            self._library = _deep_merge(DEFAULT_LIBRARY, payload["library"])
            if isinstance(payload.get("history"), dict):
                self._history = _deep_merge(DEFAULT_HISTORY, payload["history"])
            self._save_json(LIBRARY_FILE, self._library)
            self._save_json(HISTORY_FILE, self._history)
            return {"ok": True, "games": len(self._library["games"])}
