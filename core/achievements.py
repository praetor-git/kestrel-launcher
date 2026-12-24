"""PlayStation-style Trophy System powered by Steam's keyless IPlayerService API, deep DRM-free emulator detection (inspired by Vespera v6.2), and manual tracking."""

from __future__ import annotations

import configparser
import html
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from .genres import _steam_search_appid
from .storage import ACHIEVEMENTS_DIR

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 Kestrel/3.0",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
}
STEAM_ACH_CDN = "https://shared.fastly.steamstatic.com/community_assets/images/apps"

TROPHY_POINTS: dict[str, int] = {
    "platinum": 300,
    "gold": 90,
    "silver": 30,
    "bronze": 15,
}

EMULATOR_PUB_SUBDIRS = [
    ("Steam/CODEX", "CODEX"),
    ("Steam/RUNE", "RUNE"),
    ("Steam/EMPRESS", "EMPRESS"),
    ("Steam/FLT", "FLT"),
    ("Steam/TENOKE", "TENOKE"),
    ("Steam/SKIDROW", "SKIDROW"),
    ("Steam/PLAZA", "PLAZA"),
    ("EMPRESS", "EMPRESS"),
    ("OnlineFix", "OnlineFix"),
]


def _norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text or "").lower())


def _build_steam_icon_url(appid: str, raw_icon: str) -> str:
    ic = str(raw_icon or "").strip()
    if not ic:
        return ""
    if ic.startswith("//"):
        ic = "https:" + ic
    if ic.startswith("http://"):
        ic = "https://" + ic[len("http://"):]
    if ic.startswith("https://"):
        m = re.search(r"/images/apps/(\d+)/([^/?#]+)$", ic)
        if m:
            return f"{STEAM_ACH_CDN}/{m.group(1)}/{m.group(2)}"
        return ic
    fname = Path(ic).name
    if appid and str(appid).isdigit() and fname:
        return f"{STEAM_ACH_CDN}/{appid}/{fname}"
    return ""


def _epoch_from_any(val: Any) -> int:
    try:
        n = int(float(val))
        return n if n > 0 else 0
    except (TypeError, ValueError):
        return 0


def _safe_read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig", errors="ignore"))
    except Exception:
        return None


def _safe_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _schema_cache_path(game_id: str, appid: str = "") -> Path:
    ACHIEVEMENTS_DIR.mkdir(parents=True, exist_ok=True)
    if appid and str(appid).isdigit():
        return ACHIEVEMENTS_DIR / f"steam_{appid}.json"
    return ACHIEVEMENTS_DIR / f"game_{game_id}.json"


def _manual_path(game_id: str) -> Path:
    ACHIEVEMENTS_DIR.mkdir(parents=True, exist_ok=True)
    return ACHIEVEMENTS_DIR / f"manual_{game_id}.json"


def _load_manual(game_id: str) -> dict[str, Any]:
    data = _safe_read_json(_manual_path(game_id))
    if isinstance(data, dict):
        return {
            "unlocked": dict(data.get("unlocked") or {}),
            "custom": list(data.get("custom") or []),
            "linked_files": list(data.get("linked_files") or []),
        }
    return {"unlocked": {}, "custom": [], "linked_files": []}


def _save_manual(game_id: str, data: dict[str, Any]) -> None:
    _safe_write_json(_manual_path(game_id), data)


def rarity_label(global_percent: float | None) -> str:
    if global_percent is None:
        return "Standard"
    if global_percent < 5.0:
        return "Ultra Rare"
    if global_percent < 15.0:
        return "Very Rare"
    if global_percent < 50.0:
        return "Rare"
    return "Common"


def assign_trophy_grade(global_percent: float | None, index: int = 0, total: int = 1) -> str:
    """Map global unlock percentage to PlayStation Trophy grade (Gold / Silver / Bronze)."""
    if global_percent is not None:
        if global_percent < 10.0:
            return "gold"
        if global_percent < 35.0:
            return "silver"
        return "bronze"
    if total >= 5:
        pos = index / max(1, total)
        if pos >= 0.85:
            return "gold"
        if pos >= 0.55:
            return "silver"
    return "bronze"


def compute_trophy_level(total_points: int) -> dict[str, Any]:
    """PS5-inspired Trophy Level progression (Bronze 1-99, Silver 100-199, Gold 200-299, Platinum 300+)."""
    pts = max(0, int(total_points))
    level = 1
    remaining = pts
    while level < 999:
        need = 60 if level < 100 else 90 if level < 200 else 450 if level < 300 else 900
        if remaining < need:
            tier = "platinum" if level >= 300 else "gold" if level >= 200 else "silver" if level >= 100 else "bronze"
            return {
                "level": level,
                "points": pts,
                "current_xp": remaining,
                "next_xp": need,
                "progress_pct": round((remaining / need) * 100),
                "tier": tier,
            }
        remaining -= need
        level += 1
    return {"level": 999, "points": pts, "current_xp": 0, "next_xp": 1, "progress_pct": 100, "tier": "platinum"}


# ======================================================================
# 1. DEEP EMULATOR & APPID DETECTION (adapted from Vespera v6.2)
# ======================================================================
def _read_appid_from_ini(fp: Path) -> str:
    try:
        txt = fp.read_text(encoding="utf-8-sig", errors="ignore")
    except OSError:
        return ""
    for pat in (
        r'(?im)^\s*(?:RealAppId|AppId|AppID|id)\s*=\s*"?(\d{3,10})"?',
        r"(?im)^\s*steam_appid\s*=\s*(\d{3,10})",
    ):
        m = re.search(pat, txt)
        if m:
            return m.group(1)
    return ""


def _read_goldberg_custom_save_dir(steam_settings_dir: Path, appid: str, appdata: Path) -> Path | None:
    local_save = steam_settings_dir / "local_save.txt"
    if local_save.is_file():
        try:
            lines = local_save.read_text(encoding="utf-8-sig", errors="ignore").strip().splitlines()
            if lines and lines[0].strip():
                rel = lines[0].strip()
                return (steam_settings_dir.parent / rel / appid) if appid else (steam_settings_dir.parent / rel)
        except OSError:
            pass
    cfg_user = steam_settings_dir / "configs.user.ini"
    if cfg_user.is_file():
        try:
            txt = cfg_user.read_text(encoding="utf-8-sig", errors="ignore")
            m = re.search(r"(?im)^\s*saves_folder_name\s*=\s*([^\r\n;#]+)", txt)
            if m:
                folder_nm = m.group(1).strip().strip('"')
                if folder_nm:
                    base = Path(folder_nm)
                    if not base.is_absolute():
                        base = appdata / folder_nm
                    return (base / appid) if appid else base
        except OSError:
            pass
    return None


def detect_game_emulator(game: dict[str, Any]) -> dict[str, Any]:
    """Detect Steam emulator, real Steam AppID on disk, steam_settings, and all progress/schema files."""
    install_dir = str(game.get("install_dir", "") or "")
    exe_path = str(game.get("exe_path", "") or "")
    save_paths = [sp.get("path", "") if isinstance(sp, dict) else str(sp) for sp in (game.get("save_paths") or [])]
    detected_appid = str(game.get("steam_appid", "") or "").strip()
    emulator = "standalone"
    emulator_label = "Standalone DRM-Free"
    steam_settings_dir = ""
    extra_dirs: list[Path] = []
    progress_files: list[tuple[str, Path]] = []
    schema_files: list[Path] = []
    seen_p: set[str] = set()
    seen_s: set[str] = set()

    def push_prog(label: str, fp: Path, allow_dir: bool = False) -> None:
        try:
            if not fp.exists():
                return
            if allow_dir and not fp.is_dir():
                return
            if not allow_dir and not fp.is_file():
                return
            key = str(fp.resolve()).lower()
        except OSError:
            return
        if key not in seen_p:
            seen_p.add(key)
            progress_files.append((label, fp))

    def push_schema(fp: Path) -> None:
        try:
            if not fp.is_file():
                return
            key = str(fp.resolve()).lower()
        except OSError:
            return
        if key not in seen_s:
            seen_s.add(key)
            schema_files.append(fp)

    pub_docs = Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Documents"
    appdata = Path(os.environ.get("APPDATA", ""))
    docs = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents"

    scan_roots: list[Path] = []
    for raw in (install_dir, str(Path(exe_path).parent) if exe_path else ""):
        if raw:
            p = Path(raw)
            if p.is_dir() and not any(str(p).lower() == str(r).lower() for r in scan_roots):
                scan_roots.append(p)

    for sroot in scan_roots:
        base_depth = len(sroot.parts)
        try:
            for dp, dirnames, fns in os.walk(sroot):
                cur = Path(dp)
                if len(cur.parts) - base_depth >= 5:
                    dirnames[:] = []
                low_name = cur.name.lower()
                if low_name == "steam_settings":
                    if not steam_settings_dir:
                        steam_settings_dir = str(cur)
                    sa = cur / "steam_appid.txt"
                    if sa.is_file() and not detected_appid:
                        m = re.search(r"(\d{3,10})", sa.read_text(encoding="utf-8-sig", errors="ignore"))
                        if m:
                            detected_appid = m.group(1)
                    if (cur / "configs.user.ini").is_file() or (cur / "configs.main.ini").is_file():
                        emulator, emulator_label = "gbe_fork", "Goldberg / GBE Fork"
                    elif emulator == "standalone":
                        emulator, emulator_label = "goldberg", "Goldberg SteamEmu"
                    if (cur / "achievements.json").is_file():
                        push_schema(cur / "achievements.json")
                    cdir = _read_goldberg_custom_save_dir(cur, detected_appid, appdata)
                    if cdir:
                        extra_dirs.append(cdir)
                elif low_name == "steamdata":
                    if (cur / "user_stats.ini").is_file():
                        emulator, emulator_label = "tenoke", "TENOKE"
                        push_prog("TENOKE", cur / "user_stats.ini")
                elif low_name == "stats":
                    for fn in ("achievements.ini", "achievements.json"):
                        if (cur / fn).is_file():
                            push_prog("Stats", cur / fn)

                for fn in fns:
                    low = fn.lower()
                    fp = cur / fn
                    if low == "steam_appid.txt" and not detected_appid:
                        try:
                            m = re.search(r"(\d{3,10})", fp.read_text(encoding="utf-8-sig", errors="ignore"))
                            if m:
                                detected_appid = m.group(1)
                        except OSError:
                            pass
                    elif low == "tenoke.ini":
                        emulator, emulator_label = "tenoke", "TENOKE"
                        detected_appid = detected_appid or _read_appid_from_ini(fp)
                    elif low == "rune.ini":
                        if emulator == "standalone":
                            emulator, emulator_label = "rune", "RUNE"
                        detected_appid = detected_appid or _read_appid_from_ini(fp)
                    elif low in {"codex.ini", "steam_emu.ini"}:
                        if emulator == "standalone":
                            emulator = "codex" if low == "codex.ini" else "scene_emu"
                            emulator_label = "CODEX" if low == "codex.ini" else "Scene SteamEmu"
                        detected_appid = detected_appid or _read_appid_from_ini(fp)
                    elif low == "onlinefix.ini":
                        if emulator == "standalone":
                            emulator, emulator_label = "onlinefix", "OnlineFix"
                        detected_appid = detected_appid or _read_appid_from_ini(fp)
                    elif low == "flt.ini":
                        if emulator == "standalone":
                            emulator, emulator_label = "flt", "FLT"
                    elif low == "smartsteamemu.ini":
                        if emulator == "standalone":
                            emulator, emulator_label = "smartsteamemu", "SmartSteamEmu"
                        detected_appid = detected_appid or _read_appid_from_ini(fp)
                    elif low in {"steamconfig.ini", "valve.ini"}:
                        if emulator == "standalone":
                            emulator, emulator_label = "ali213", "ALI213"
                        detected_appid = detected_appid or _read_appid_from_ini(fp)
                    elif cur == sroot and low in {"achievements.ini", "achievements.json"}:
                        push_prog("Game Folder", fp)
        except OSError:
            continue

    # Infer AppID/emulator from save_paths too
    for sp in save_paths:
        if not sp:
            continue
        low_sp = sp.lower().replace("\\", "/")
        if not detected_appid:
            m_aid = re.search(r"/(\d{4,9})(?:/|$)", low_sp)
            if m_aid:
                detected_appid = m_aid.group(1)
        if emulator == "standalone":
            if "/gse saves/" in low_sp:
                emulator, emulator_label = "gbe_fork", "Goldberg / GBE Fork"
            elif "/goldberg steamemu saves/" in low_sp:
                emulator, emulator_label = "goldberg", "Goldberg SteamEmu"
            elif "/steam/rune/" in low_sp:
                emulator, emulator_label = "rune", "RUNE"
            elif "/steam/codex/" in low_sp:
                emulator, emulator_label = "codex", "CODEX"
            elif "/empress/" in low_sp:
                emulator, emulator_label = "empress", "EMPRESS"
            elif "/onlinefix/" in low_sp:
                emulator, emulator_label = "onlinefix", "OnlineFix"
            elif "/tenoke/" in low_sp:
                emulator, emulator_label = "tenoke", "TENOKE"
            elif "/flt/" in low_sp:
                emulator, emulator_label = "flt", "FLT"
        p = Path(sp)
        if p.is_file() and p.name.lower() in {"achievements.json", "achievements.ini", "user_stats.ini", "achievements.txt"}:
            push_prog(emulator_label, p)
        elif p.is_dir():
            for cand in (
                "achievements.json", "achievements.ini", "user_stats.ini",
                "SteamData/user_stats.ini", "Stats/Achievements.ini", "Stats/achievements.ini",
                "remote/achievements.ini",
            ):
                push_prog(emulator_label, p / cand)
            push_schema(p / "steam_settings" / "achievements.json")

    for cd in extra_dirs:
        push_prog("Goldberg", cd / "achievements.json")

    # Scan known emulator locations by AppID
    if detected_appid.isdigit():
        for sub, lbl in EMULATOR_PUB_SUBDIRS:
            base = pub_docs / sub / detected_appid
            for fn in ("achievements.ini", "achievements.json", "Stats/Achievements.ini", "Stats/achievements.ini", "remote/achievements.ini"):
                push_prog(lbl, base / fn)
        appdata_roots = [
            ("GSE Saves", appdata / "GSE Saves" / detected_appid),
            ("Goldberg", appdata / "Goldberg SteamEmu Saves" / detected_appid),
            ("CODEX", appdata / "Steam" / "CODEX" / detected_appid),
            ("RUNE", appdata / "Steam" / "RUNE" / detected_appid),
            ("EMPRESS", appdata / "Empress" / detected_appid),
            ("TENOKE", appdata / "TENOKE" / detected_appid),
            ("SmartSteamEmu", appdata / "SmartSteamEmu" / detected_appid),
            ("ALI213", appdata / "ALI213" / detected_appid),
            ("CODEX", docs / "CODEX" / detected_appid),
            ("RUNE", docs / "RUNE" / detected_appid),
        ]
        for lbl, base in appdata_roots:
            for fn in ("achievements.json", "achievements.ini", "user_stats.ini", "Stats/Achievements.ini", "remote/achievements.ini"):
                push_prog(lbl, base / fn)
        # FairLight (FLT) per-file stats directory
        flt_stats = appdata / "FLT" / detected_appid / "stats"
        push_prog("FLT", flt_stats, allow_dir=True)
        for fn in ("achievements.ini", "achievements.txt"):
            push_prog("FLT", appdata / "FLT" / detected_appid / fn)

    # Also check user-linked custom achievement files
    manual = _load_manual(game["id"])
    for lf in manual.get("linked_files", []):
        push_prog("Linked", Path(lf))

    if emulator == "standalone" and progress_files:
        emulator_label = progress_files[0][0]

    return {
        "emulator": emulator,
        "emulator_label": emulator_label,
        "steam_appid": detected_appid,
        "steam_settings_dir": steam_settings_dir,
        "progress_files": progress_files,
        "schema_files": schema_files,
    }


# ======================================================================
# 2. MULTI-FORMAT PROGRESS PARSERS (Goldberg/GBE, CODEX/RUNE, TENOKE, FLT)
# ======================================================================
def _parse_goldberg_json(fp: Path, label: str) -> list[dict[str, Any]]:
    raw = _safe_read_json(fp)
    out: list[dict[str, Any]] = []
    if isinstance(raw, dict):
        for k, v in raw.items():
            if not isinstance(v, dict):
                continue
            if v.get("earned") or v.get("achieved") or v.get("unlocked"):
                out.append({
                    "api_name": str(k),
                    "name": str(v.get("displayName") or v.get("name") or k),
                    "description": str(v.get("description") or ""),
                    "unlocked": True,
                    "unlocked_at": _epoch_from_any(v.get("earned_time") or v.get("unlock_time") or 0),
                    "source": label,
                })
    elif isinstance(raw, list):
        for row in raw:
            if not isinstance(row, dict):
                continue
            k = str(row.get("name") or row.get("api_name") or row.get("id") or "").strip()
            if not k:
                continue
            if row.get("earned") or row.get("achieved") or row.get("unlocked"):
                disp = row.get("displayName")
                if isinstance(disp, dict):
                    disp = disp.get("english") or next(iter(disp.values()), k)
                out.append({
                    "api_name": k,
                    "name": str(disp or row.get("title") or k),
                    "description": str(row.get("description") or ""),
                    "unlocked": True,
                    "unlocked_at": _epoch_from_any(row.get("earned_time") or row.get("unlock_time") or 0),
                    "source": label,
                })
    return out


def _parse_goldberg_schema(fp: Path) -> list[dict[str, Any]]:
    raw = _safe_read_json(fp)
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        api_name = str(row.get("name") or row.get("api_name") or "").strip()
        disp = row.get("displayName")
        if isinstance(disp, dict):
            disp = disp.get("english") or next(iter(disp.values()), api_name)
        desc = row.get("description")
        if isinstance(desc, dict):
            desc = desc.get("english") or next(iter(desc.values()), "")
        name = str(disp or api_name).strip()
        if not name:
            continue
        out.append({
            "id": _norm_key(api_name or name) or uuid.uuid4().hex[:8],
            "api_name": api_name,
            "name": name,
            "description": str(desc or "").strip(),
            "hidden": bool(row.get("hidden", False)),
            "icon": "",
            "global_percent": None,
        })
    return out


def _parse_tenoke_ini(fp: Path, label: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        text = fp.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return out
    in_ach = False
    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith(("#", ";")):
            continue
        msec = re.match(r"^\[([^\]]+)\]$", ln)
        if msec:
            in_ach = msec.group(1).strip().lower() in {"achievements", "steamachievements"}
            continue
        if not in_ach or "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        api_name = k.strip().strip('"')
        val_s = v.strip()
        if not api_name or api_name.lower() == "count":
            continue
        if "{" in val_s:
            if not re.search(r"(?:unlocked|achieved|earned)\s*=\s*(true|1|yes)", val_s, re.I):
                continue
            mt = re.search(r"(?:time|unlock_time|timestamp)\s*=\s*(\d+)", val_s, re.I)
            ts = _epoch_from_any(mt.group(1)) if mt else 0
        else:
            if val_s.lower() not in {"1", "true", "yes"}:
                continue
            ts = 0
        out.append({"api_name": api_name, "name": api_name.replace("_", " ").title(), "description": "", "unlocked": True, "unlocked_at": ts, "source": label})
    return out


def _parse_scene_ini(fp: Path, label: str) -> list[dict[str, Any]]:
    if fp.name.lower() == "user_stats.ini":
        return _parse_tenoke_ini(fp, label)
    out: list[dict[str, Any]] = []
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    cfg.optionxform = str
    try:
        cfg.read_string(fp.read_text(encoding="utf-8-sig", errors="replace"))
    except (OSError, configparser.Error):
        return out
    for sec in cfg.sections():
        sl = sec.lower()
        if sl in {"steamachievements", "achievements", "stats", "config"}:
            if sl in {"steamachievements", "achievements"}:
                for k, v in cfg.items(sec):
                    if k.lower() == "count" or re.fullmatch(r"\d+", k.strip()):
                        continue
                    if str(v).strip().lower() in {"1", "true", "yes"}:
                        out.append({"api_name": k.strip(), "name": k.strip().replace("_", " ").title(), "description": "", "unlocked": True, "unlocked_at": 0, "source": label})
            continue
        ach_v = None
        ts_v = 0
        for ok, ov in cfg.items(sec):
            ol = ok.lower()
            if ol in {"achieved", "unlocked", "earned", "state"}:
                ach_v = ov
            elif ol in {"unlocktime", "unlock_time", "time", "timestamp"}:
                ts_v = _epoch_from_any(ov)
        if ach_v is not None and str(ach_v).strip().lower() in {"1", "true", "yes"}:
            out.append({"api_name": sec.strip(), "name": sec.strip().replace("_", " ").title(), "description": "", "unlocked": True, "unlocked_at": ts_v, "source": label})
    return out


def _parse_flt_dir(stats_dir: Path, label: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        for child in sorted(stats_dir.iterdir()):
            if not child.is_file():
                continue
            low = child.name.lower()
            if low.endswith((".ini", ".json", ".txt", ".bin", ".bak")) or low.startswith("."):
                continue
            ts = _epoch_from_any(child.stat().st_mtime)
            out.append({"api_name": child.name, "name": child.name.replace("_", " ").title(), "description": "", "unlocked": True, "unlocked_at": ts, "source": label})
    except OSError:
        pass
    return out


def _parse_progress(fp: Path, label: str) -> list[dict[str, Any]]:
    if fp.is_dir():
        return _parse_flt_dir(fp, label)
    low = fp.name.lower()
    if low == "user_stats.ini":
        return _parse_tenoke_ini(fp, label)
    if fp.suffix.lower() == ".json":
        return _parse_goldberg_json(fp, label)
    if fp.suffix.lower() in {".ini", ".cfg"}:
        return _parse_scene_ini(fp, label)
    if fp.suffix.lower() == ".txt":
        out: list[dict[str, Any]] = []
        try:
            for ln in fp.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
                s = ln.strip()
                if s and not s.startswith(("#", ";")) and "=" not in s and len(s) <= 128:
                    out.append({"api_name": s, "name": s.replace("_", " ").title(), "description": "", "unlocked": True, "unlocked_at": 0, "source": label})
        except OSError:
            pass
        return out
    return []


# ======================================================================
# 3. KEYLESS OFFICIAL STEAM SCHEMA (IPlayerService/GetGameAchievements/v1!)
# ======================================================================
def fetch_keyless_steam_achievements(appid: str, language: str = "english") -> list[dict[str, Any]]:
    """Keyless official Steam API returning exact internal_name, full descriptions (even hidden!), icons, and rarity %."""
    if not str(appid).isdigit():
        return []
    try:
        url = f"https://api.steampowered.com/IPlayerService/GetGameAchievements/v1/?appid={appid}&language={quote(language)}"
        r = requests.get(url, headers=HEADERS, timeout=10)
        if r.status_code != 200:
            return []
        rows = ((r.json() or {}).get("response") or {}).get("achievements") or []
        out: list[dict[str, Any]] = []
        for a in rows:
            if not isinstance(a, dict):
                continue
            api_name = str(a.get("internal_name") or "").strip()
            if not api_name:
                continue
            disp = str(a.get("localized_name") or api_name).strip()
            desc = str(a.get("localized_desc") or "").strip()
            pct_val = None
            raw_pct = a.get("player_percent_unlocked")
            if raw_pct is not None and str(raw_pct).strip() != "":
                try:
                    pct_val = round(float(raw_pct), 1)
                except (TypeError, ValueError):
                    pct_val = None
            out.append({
                "id": _norm_key(api_name or disp) or uuid.uuid4().hex[:8],
                "api_name": api_name,
                "name": disp,
                "description": desc,
                "hidden": bool(a.get("hidden")),
                "icon": _build_steam_icon_url(str(appid), str(a.get("icon") or "")),
                "global_percent": pct_val,
            })
        return out
    except Exception:
        return []


def _fetch_global_percentages(appid: str) -> dict[str, float]:
    pct_map: dict[str, float] = {}
    try:
        r = requests.get(
            f"https://api.steampowered.com/ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2/?gameid={appid}",
            headers=HEADERS,
            timeout=8,
        )
        if r.status_code == 200:
            for row in ((r.json() or {}).get("achievementpercentages") or {}).get("achievements") or []:
                nm = str(row.get("name") or "").strip().lower()
                if nm:
                    pct_map[nm] = round(float(row.get("percent", 0)), 1)
    except Exception:
        pass
    return pct_map


def _fetch_steam_web_api(appid: str, api_key: str) -> list[dict[str, Any]]:
    if not api_key.strip() or not str(appid).isdigit():
        return []
    try:
        url = f"https://api.steampowered.com/ISteamUserStats/GetSchemaForGame/v2/?key={quote(api_key.strip())}&appid={appid}&l=english"
        r = requests.get(url, headers=HEADERS, timeout=10)
        if r.status_code != 200:
            return []
        raw_achs = (((r.json() or {}).get("game") or {}).get("availableGameStats") or {}).get("achievements") or []
        if not raw_achs:
            return []
        pct_map = _fetch_global_percentages(appid)
        out: list[dict[str, Any]] = []
        for a in raw_achs:
            api_name = str(a.get("name") or "").strip()
            disp = str(a.get("displayName") or api_name).strip()
            if not disp:
                continue
            out.append({
                "id": _norm_key(api_name or disp) or uuid.uuid4().hex[:8],
                "api_name": api_name,
                "name": disp,
                "description": str(a.get("description") or "").strip(),
                "hidden": bool(a.get("hidden", 0)),
                "icon": _build_steam_icon_url(appid, str(a.get("icon") or "")),
                "global_percent": pct_map.get(api_name.lower()),
            })
        return out
    except Exception:
        return []


def parse_steam_stats_html(page_html: str, appid: str = "") -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    rows = re.split(r"""<div[^>]+class\s*=\s*["'][^"']*\bachieveRow\b[^"']*["'][^>]*>""", page_html, flags=re.I)
    for chunk in rows[1:]:
        chunk = chunk[:4500]
        icon_m = re.search(r"""<img[^>]+src\s*=\s*["']([^"']+)["']""", chunk, re.I)
        title_m = re.search(r"<h3[^>]*>(.*?)</h3>", chunk, re.I | re.S)
        name = html.unescape(re.sub(r"<[^>]+>", "", title_m.group(1))).strip() if title_m else ""
        if not name:
            continue
        desc_m = re.search(r"<h5[^>]*>(.*?)</h5>", chunk, re.I | re.S)
        desc = html.unescape(re.sub(r"<[^>]+>", "", desc_m.group(1))).strip() if desc_m else ""
        pct_m = re.search(r"""achievePercent[^>]*>\s*([0-9]+(?:\.[0-9]+)?)\s*%""", chunk, re.I)
        global_pct = round(float(pct_m.group(1)), 1) if pct_m else None
        items.append({
            "id": _norm_key(name) or uuid.uuid4().hex[:8],
            "api_name": "",
            "name": name,
            "description": desc,
            "hidden": not bool(desc) or "details will be revealed" in desc.lower(),
            "icon": _build_steam_icon_url(appid, html.unescape(icon_m.group(1)).strip() if icon_m else ""),
            "global_percent": global_pct,
        })
    return items


def _fetch_steam_community_page(appid: str) -> list[dict[str, Any]]:
    try:
        r = requests.get(
            f"https://steamcommunity.com/stats/{appid}/achievements/?l=english",
            headers=HEADERS,
            cookies={"birthtime": "568022401", "wants_mature_content": "1", "mature_content": "1"},
            timeout=12,
        )
        if r.status_code == 200:
            return parse_steam_stats_html(r.text, appid)
    except Exception:
        pass
    return []


def _apply_grades(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    total = len(items)
    for idx, it in enumerate(items):
        pct = it.get("global_percent")
        pct_val = float(pct) if isinstance(pct, (int, float)) else None
        grade = str(it.get("grade") or "").lower()
        if grade not in ("bronze", "silver", "gold"):
            grade = assign_trophy_grade(pct_val, idx, total)
        it["grade"] = grade
        it["points"] = TROPHY_POINTS[grade]
        it["rarity_label"] = rarity_label(pct_val)
    return items


def sync_achievements_for_game(game: dict[str, Any], api_key: str = "", appid_override: str = "") -> dict[str, Any]:
    """Fetch trophy titles, FULL descriptions (incl. hidden!), icons & rarity using Steam's keyless IPlayerService API."""
    emu = detect_game_emulator(game)
    appid = str(appid_override or game.get("steam_appid", "") or emu.get("steam_appid", "") or "").strip()
    title = str(game.get("title", "") or "").strip()
    if not appid.isdigit() and title:
        appid = _steam_search_appid(title)

    items: list[dict[str, Any]] = []
    source = ""

    if appid.isdigit():
        # 1. Keyless official Steam IPlayerService API (exact api_name + full descriptions even for hidden!)
        items = fetch_keyless_steam_achievements(appid)
        if items:
            source = "Steam (Keyless API)"
        # 2. Optional Steam Web API key
        if not items and api_key.strip():
            items = _fetch_steam_web_api(appid, api_key.strip())
            if items:
                source = "Steam Web API"
        # 3. Public Steam Community HTML fallback
        if not items:
            items = _fetch_steam_community_page(appid)
            if items:
                source = "Steam Community"

    # 4. Local Goldberg/GSE steam_settings/achievements.json enrichment / offline fallback
    for sf in emu.get("schema_files", []):
        local_items = _parse_goldberg_schema(sf)
        if not local_items:
            continue
        if not items:
            items = local_items
            source = "Local steam_settings"
            if appid.isdigit():
                pct_map = _fetch_global_percentages(appid)
                for it in items:
                    if it.get("api_name", "").lower() in pct_map:
                        it["global_percent"] = pct_map[it["api_name"].lower()]
        else:
            by_norm = {_norm_key(x["name"]): x for x in local_items}
            for it in items:
                match = by_norm.get(_norm_key(it["name"]))
                if match:
                    if not it.get("api_name"):
                        it["api_name"] = match.get("api_name", "")
                    if not it.get("description") and match.get("description"):
                        it["description"] = match["description"]

    if not items:
        return {
            "ok": False,
            "appid": appid,
            "error": "Could not fetch trophies from Steam. Check your internet connection, enter the exact Steam AppID, or import a JSON file.",
        }

    items = _apply_grades(items)
    cache = {
        "appid": appid,
        "game_id": game["id"],
        "game_title": title,
        "source": source,
        "synced_at": time.time(),
        "items": items,
    }
    _safe_write_json(_schema_cache_path(game["id"], appid), cache)
    if not appid.isdigit():
        _safe_write_json(_schema_cache_path(game["id"]), cache)
    return {"ok": True, "appid": appid, "source": source, "count": len(items), "synced_at": cache["synced_at"]}


def import_trophy_list_json(game: dict[str, Any], file_path: str) -> dict[str, Any]:
    raw = _safe_read_json(Path(file_path))
    if not raw:
        return {"ok": False, "error": "Could not read JSON file."}
    src_list: list[Any] = []
    if isinstance(raw, list):
        src_list = raw
    elif isinstance(raw, dict):
        if isinstance(raw.get("items"), list):
            src_list = raw["items"]
        elif isinstance(raw.get("achievements"), list):
            src_list = raw["achievements"]
        else:
            src_list = raw.get("game", {}).get("availableGameStats", {}).get("achievements", [])
    if not isinstance(src_list, list) or not src_list:
        return {"ok": False, "error": "JSON did not contain a recognized trophy/achievement list."}

    items: list[dict[str, Any]] = []
    for row in src_list:
        if not isinstance(row, dict):
            continue
        disp = row.get("displayName") or row.get("title") or row.get("localized_name") or row.get("name") or ""
        if isinstance(disp, dict):
            disp = disp.get("english") or next(iter(disp.values()), "")
        disp = str(disp).strip()
        api_name = str(row.get("api_name") or row.get("internal_name") or row.get("name") or "").strip()
        if not disp:
            continue
        desc = row.get("description") or row.get("localized_desc") or ""
        if isinstance(desc, dict):
            desc = desc.get("english") or next(iter(desc.values()), "")
        pct = row.get("global_percent", row.get("player_percent_unlocked", row.get("rarity")))
        try:
            pct_val = float(pct) if pct is not None and str(pct).strip() != "" else None
        except (TypeError, ValueError):
            pct_val = None
        grade = str(row.get("grade") or "").lower()
        items.append({
            "id": _norm_key(api_name or disp) or uuid.uuid4().hex[:8],
            "api_name": api_name,
            "name": disp,
            "description": str(desc).strip(),
            "hidden": bool(row.get("hidden", False)),
            "icon": str(row.get("icon") or row.get("icon_url") or ""),
            "global_percent": pct_val,
            "grade": grade if grade in ("bronze", "silver", "gold") else "",
        })
    if not items:
        return {"ok": False, "error": "No valid trophies found in JSON file."}

    items = _apply_grades(items)
    appid = str(game.get("steam_appid", "") or "").strip()
    cache = {
        "appid": appid,
        "game_id": game["id"],
        "game_title": game.get("title", ""),
        "source": f"Imported JSON ({Path(file_path).name})",
        "synced_at": time.time(),
        "items": items,
    }
    _safe_write_json(_schema_cache_path(game["id"], appid), cache)
    return {"ok": True, "count": len(items), "source": cache["source"]}


def link_progress_file(game_id: str, file_path: str) -> dict[str, Any]:
    fp = Path(file_path)
    if not fp.exists():
        return {"ok": False, "error": "Selected file not found."}
    data = _load_manual(game_id)
    if str(fp) not in data["linked_files"]:
        data["linked_files"].append(str(fp))
        _save_manual(game_id, data)
    return {"ok": True, "linked_files": data["linked_files"]}


def get_game_achievements(game: dict[str, Any]) -> dict[str, Any]:
    """Return full PlayStation-style Trophy breakdown merged with Vespera-grade emulator detection."""
    emu = detect_game_emulator(game)
    appid = str(game.get("steam_appid", "") or emu.get("steam_appid", "") or "").strip()

    cache = None
    for p in (_schema_cache_path(game["id"], appid), _schema_cache_path(game["id"])):
        if p.is_file():
            loaded = _safe_read_json(p)
            if isinstance(loaded, dict) and loaded.get("items"):
                cache = loaded
                break

    manual = _load_manual(game["id"])
    manual_unlocked: dict[str, Any] = manual["unlocked"]
    custom_goals: list[dict[str, Any]] = []
    for cg in manual["custom"]:
        g = str(cg.get("grade") or "bronze").lower()
        if g not in ("bronze", "silver", "gold"):
            g = "bronze"
        custom_goals.append({**cg, "grade": g, "points": TROPHY_POINTS[g], "rarity_label": "Custom", "is_custom": True})

    # Merge all local emulator unlocks
    local_unlocked: dict[str, dict[str, Any]] = {}
    local_sources: list[str] = []
    for label, fp in emu["progress_files"]:
        rows = _parse_progress(fp, label)
        if rows:
            local_sources.append(f"{label}: {fp}")
            for row in rows:
                k = _norm_key(row["api_name"])
                if k and k not in local_unlocked:
                    local_unlocked[k] = row

    items_out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    raw_items = list((cache or {}).get("items", []))
    total_raw = len(raw_items)

    for idx, raw in enumerate(raw_items):
        k_id = str(raw.get("id") or _norm_key(raw.get("name", "")))
        k_api = _norm_key(raw.get("api_name", ""))
        k_name = _norm_key(raw.get("name", ""))
        seen_keys.update(x for x in (k_id, k_api, k_name) if x)

        loc = local_unlocked.get(k_api) or local_unlocked.get(k_name) or local_unlocked.get(k_id)
        man = manual_unlocked.get(k_id)

        if man is not None:
            is_un = bool(man.get("unlocked"))
            un_at = int(man.get("unlocked_at") or 0)
            un_src = "Manual" if is_un else ""
        elif loc:
            is_un = True
            un_at = int(loc.get("unlocked_at") or 0)
            un_src = str(loc.get("source") or "Local")
        else:
            is_un = False
            un_at = 0
            un_src = ""

        pct = raw.get("global_percent")
        pct_val = float(pct) if isinstance(pct, (int, float)) else None
        grade = str(raw.get("grade") or "").lower()
        if grade not in ("bronze", "silver", "gold"):
            grade = assign_trophy_grade(pct_val, idx, total_raw)

        items_out.append({
            "id": k_id,
            "api_name": raw.get("api_name", ""),
            "name": raw.get("name", ""),
            "description": raw.get("description", ""),
            "hidden": bool(raw.get("hidden", False)),
            "icon": raw.get("icon", ""),
            "global_percent": pct_val,
            "rarity_label": rarity_label(pct_val),
            "grade": grade,
            "points": TROPHY_POINTS[grade],
            "unlocked": is_un,
            "unlocked_at": un_at,
            "unlock_source": un_src,
            "is_manual": bool(is_un and un_src == "Manual"),
        })

    if not cache and local_unlocked:
        for idx, (k, v) in enumerate(local_unlocked.items()):
            if k in seen_keys:
                continue
            grade = assign_trophy_grade(None, idx, len(local_unlocked))
            items_out.append({
                "id": k,
                "api_name": v.get("api_name", k),
                "name": v.get("name", k),
                "description": v.get("description") or "Click Sync from Steam to pull full descriptions, icons & rarity.",
                "hidden": False,
                "icon": "",
                "global_percent": None,
                "rarity_label": "Standard",
                "grade": grade,
                "points": TROPHY_POINTS[grade],
                "unlocked": True,
                "unlocked_at": int(v.get("unlocked_at") or 0),
                "unlock_source": v.get("source", "Local"),
            })

    all_regular = [*items_out, *custom_goals]
    earned_counts = {"platinum": 0, "gold": 0, "silver": 0, "bronze": 0}
    total_counts = {"platinum": 0, "gold": 0, "silver": 0, "bronze": 0}
    earned_points = 0
    total_points = 0
    latest_unlock_ts = 0

    for t in all_regular:
        gr = t["grade"]
        total_counts[gr] += 1
        total_points += TROPHY_POINTS[gr]
        if t.get("unlocked"):
            earned_counts[gr] += 1
            earned_points += TROPHY_POINTS[gr]
            latest_unlock_ts = max(latest_unlock_ts, int(t.get("unlocked_at") or 0))

    regular_total = len(all_regular)
    regular_earned = sum(1 for t in all_regular if t.get("unlocked"))

    platinum: dict[str, Any] | None = None
    if regular_total > 0:
        plat_earned = regular_earned == regular_total
        total_counts["platinum"] = 1
        total_points += TROPHY_POINTS["platinum"]
        if plat_earned:
            earned_counts["platinum"] = 1
            earned_points += TROPHY_POINTS["platinum"]
        platinum = {
            "id": "__platinum__",
            "name": f"Platinum — {game.get('title', 'Master')}",
            "description": f"Earned every single trophy in {game.get('title', 'this game')}.",
            "grade": "platinum",
            "points": TROPHY_POINTS["platinum"],
            "rarity_label": "Ultra Rare",
            "unlocked": plat_earned,
            "unlocked_at": latest_unlock_ts if plat_earned else 0,
            "unlock_source": "Auto" if plat_earned else "",
        }

    pct = round((regular_earned / regular_total) * 100) if regular_total else 0
    return {
        "ok": True,
        "synced": bool(cache),
        "appid": (cache or {}).get("appid") or appid,
        "source": (cache or {}).get("source", ""),
        "synced_at": (cache or {}).get("synced_at", 0),
        "emulator_label": emu.get("emulator_label", "Standalone DRM-Free"),
        "local_sources": local_sources,
        "total": regular_total + (1 if platinum else 0),
        "unlocked": regular_earned + (1 if (platinum and platinum["unlocked"]) else 0),
        "regular_total": regular_total,
        "regular_unlocked": regular_earned,
        "percent": pct,
        "earned_points": earned_points,
        "total_points": total_points,
        "earned_counts": earned_counts,
        "total_counts": total_counts,
        "platinum": platinum,
        "items": items_out,
        "custom": custom_goals,
    }


def toggle_manual_achievement(game: dict[str, Any], ach_id: str, currently_unlocked: bool) -> dict[str, Any]:
    game_id = game["id"]
    before = get_game_achievements(game)
    was_plat = bool(before.get("platinum") and before["platinum"]["unlocked"])

    data = _load_manual(game_id)
    next_state = not bool(currently_unlocked)
    data["unlocked"][ach_id] = {"unlocked": next_state, "unlocked_at": int(time.time()) if next_state else 0}
    _save_manual(game_id, data)

    after = get_game_achievements(game)
    is_plat = bool(after.get("platinum") and after["platinum"]["unlocked"])
    target_trophy = next((t for t in after["items"] if t["id"] == ach_id), None)
    return {
        "ok": True,
        "id": ach_id,
        "unlocked": next_state,
        "trophy": target_trophy,
        "platinum_unlocked": (not was_plat) and is_plat,
        "platinum_revoked": was_plat and (not is_plat),
        "platinum": after.get("platinum"),
    }


def add_custom_goal(game_id: str, name: str, description: str = "", grade: str = "bronze") -> dict[str, Any]:
    g = str(grade or "bronze").lower()
    if g not in ("bronze", "silver", "gold"):
        g = "bronze"
    data = _load_manual(game_id)
    item = {
        "id": uuid.uuid4().hex[:10],
        "name": name.strip(),
        "description": description.strip(),
        "grade": g,
        "unlocked": False,
        "unlocked_at": 0,
        "created_at": int(time.time()),
    }
    data["custom"].append(item)
    _save_manual(game_id, data)
    return {"ok": True, "item": item}


def toggle_custom_goal(game: dict[str, Any], goal_id: str) -> dict[str, Any]:
    game_id = game["id"]
    before = get_game_achievements(game)
    was_plat = bool(before.get("platinum") and before["platinum"]["unlocked"])

    data = _load_manual(game_id)
    target = None
    for item in data["custom"]:
        if item.get("id") == goal_id:
            item["unlocked"] = not bool(item.get("unlocked"))
            item["unlocked_at"] = int(time.time()) if item["unlocked"] else 0
            target = dict(item)
            break
    if not target:
        return {"ok": False, "error": "Trophy not found."}
    _save_manual(game_id, data)

    after = get_game_achievements(game)
    is_plat = bool(after.get("platinum") and after["platinum"]["unlocked"])
    target["grade"] = target.get("grade") if target.get("grade") in ("bronze", "silver", "gold") else "bronze"
    target["points"] = TROPHY_POINTS[target["grade"]]
    return {"ok": True, "item": target, "platinum_unlocked": (not was_plat) and is_plat, "platinum": after.get("platinum")}


def delete_custom_goal(game_id: str, goal_id: str) -> dict[str, Any]:
    data = _load_manual(game_id)
    before = len(data["custom"])
    data["custom"] = [x for x in data["custom"] if x.get("id") != goal_id]
    _save_manual(game_id, data)
    return {"ok": len(data["custom"]) < before}


def get_trophy_profile(games: list[dict[str, Any]], media_url_fn=None) -> dict[str, Any]:
    earned_totals = {"platinum": 0, "gold": 0, "silver": 0, "bronze": 0}
    possible_totals = {"platinum": 0, "gold": 0, "silver": 0, "bronze": 0}
    total_points = 0
    total_earned = 0
    total_possible = 0
    game_cards: list[dict[str, Any]] = []
    recent: list[dict[str, Any]] = []

    for g in games:
        t = get_game_achievements(g)
        for k in ("platinum", "gold", "silver", "bronze"):
            earned_totals[k] += t["earned_counts"][k]
            possible_totals[k] += t["total_counts"][k]
        total_points += t["earned_points"]
        total_earned += t["unlocked"]
        total_possible += t["total"]

        cover_url = media_url_fn(g.get("cover_path", "")) if media_url_fn else ""
        if t["total"] > 0:
            game_cards.append({
                "id": g["id"],
                "title": g["title"],
                "cover_url": cover_url,
                "synced": t["synced"],
                "appid": t["appid"],
                "emulator_label": t.get("emulator_label", ""),
                "percent": t["percent"],
                "unlocked": t["unlocked"],
                "total": t["total"],
                "earned_counts": t["earned_counts"],
                "total_counts": t["total_counts"],
                "platinum_earned": bool(t["platinum"] and t["platinum"]["unlocked"]),
                "earned_points": t["earned_points"],
            })
            if t["platinum"] and t["platinum"]["unlocked"] and t["platinum"]["unlocked_at"]:
                recent.append({"game_id": g["id"], "game_title": g["title"], "name": t["platinum"]["name"], "grade": "platinum", "points": 300, "unlocked_at": t["platinum"]["unlocked_at"], "icon": ""})
            for it in (*t["items"], *t["custom"]):
                if it.get("unlocked") and it.get("unlocked_at"):
                    recent.append({"game_id": g["id"], "game_title": g["title"], "name": it["name"], "grade": it["grade"], "points": it["points"], "unlocked_at": it["unlocked_at"], "icon": it.get("icon", "")})

    game_cards.sort(key=lambda x: (x["platinum_earned"], x["percent"], x["unlocked"]), reverse=True)
    recent.sort(key=lambda x: x["unlocked_at"], reverse=True)
    return {
        "level": compute_trophy_level(total_points),
        "earned_counts": earned_totals,
        "total_counts": possible_totals,
        "total_earned": total_earned,
        "total_possible": total_possible,
        "total_games_with_trophies": len(game_cards),
        "completion_pct": round((total_earned / total_possible) * 100) if total_possible else 0,
        "games": game_cards,
        "recent": recent[:24],
    }
