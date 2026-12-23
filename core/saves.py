"""Save path discovery (including Users/Public/Documents!) and SHA-256 deduplicated zip backup/restore."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any

from .storage import BACKUPS_DIR

SAVE_EXTENSIONS = {
    ".sav", ".save", ".sga", ".sg", ".dat", ".bin", ".slot", ".sl2", ".sl2.bak",
    ".ess", ".fos", ".sfs", ".xml", ".json", ".ini", ".cfg", ".db", ".sqlite",
    ".state", ".bak", ".profile", ".userdata", ".savegame", ".gsav", ".dsv",
    ".vdf", ".progress", ".meta", ".world", ".plr", ".wld", ".lsv", ".fch", ".fwl",
}

NOISE_DIR_NAMES = {
    "temp", "cache", "caches", "shadercache", "shaders", "pipelinecache",
    "logs", "log", "crashes", "crashreport", "crashreports", "crashdumps",
    "webcache", "gpucache", "code cache", "blob_storage", "metrics",
    "microsoft", "google", "mozilla", "nvidia", "nvidia corporation", "amd",
    "intel", "adobe", "packages", "discord", "spotify", "slack", "vscode",
    "antigravity", "kestrel", "edge", "chrome", "brave", "opera", "firefox", "pip", "npm",
    "python", "jetbrains", "windows", "internet explorer", "downloads",
}

EMU_CONTAINER_NAMES = {
    "steam", "codex", "rune", "empress", "flt", "tenoke", "fairlight", "skidrow",
    "plaza", "goldberg steamemu saves", "gse saves", "cpy_saves", "rld!", "orbit",
    "uplay", "ubisoft", "socialclub", "rockstar games", "epic", "gog", "onlinefix",
    "smartsteamemu", "ali213", "3dmgame", "razor1911", "hoodlum", "reloaded",
}

TOKEN_STOPWORDS = {
    "the", "and", "for", "of", "in", "to", "a", "an", "with", "edition", "game",
    "goty", "definitive", "enhanced", "remastered", "remake", "director", "cut",
    "complete", "deluxe", "ultimate", "hd", "vr", "win64", "x64", "shipping",
}


def _tokenize(text: str) -> list[str]:
    clean = re.sub(r"[^a-zA-Z0-9]+", " ", text.lower())
    toks = [t for t in clean.split() if len(t) >= 2 and t not in TOKEN_STOPWORDS]
    return toks


def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _dir_save_stats(path: Path, max_files: int = 300) -> dict[str, Any]:
    count = 0
    save_like = 0
    total_bytes = 0
    newest = 0.0
    try:
        for dirpath, dirnames, filenames in os.walk(path):
            dirnames[:] = [d for d in dirnames if d.lower() not in {"cache", "shadercache", "logs", "crashes", "webcache"}]
            for fn in filenames:
                fp = Path(dirpath) / fn
                count += 1
                if count > max_files:
                    break
                ext = fp.suffix.lower()
                if ext in SAVE_EXTENSIONS or "save" in fn.lower() or "slot" in fn.lower():
                    save_like += 1
                try:
                    st = fp.stat()
                    total_bytes += st.st_size
                    if st.st_mtime > newest:
                        newest = st.st_mtime
                except OSError:
                    pass
            if count > max_files:
                break
    except OSError:
        pass
    return {"files": count, "save_like": save_like, "bytes": total_bytes, "newest_mtime": newest}


def get_search_roots(install_dir: str = "") -> list[tuple[str, Path, int]]:
    """Return prioritized (source_label, Path, max_depth) roots to scan, ALWAYS including Public Documents."""
    roots: list[tuple[str, Path, int]] = []
    seen: set[str] = set()

    def add(label: str, p: str | Path | None, depth: int) -> None:
        if not p:
            return
        pp = Path(os.path.expandvars(str(p)))
        key = os.path.normcase(os.path.normpath(str(pp)))
        if key in seen or not pp.is_dir():
            return
        seen.add(key)
        roots.append((label, pp, depth))

    public_dir = os.environ.get("PUBLIC", r"C:\Users\Public")
    user_profile = os.environ.get("USERPROFILE", str(Path.home()))
    appdata = os.environ.get("APPDATA", "")
    local_appdata = os.environ.get("LOCALAPPDATA", "")
    program_data = os.environ.get("PROGRAMDATA", r"C:\ProgramData")

    # Explicitly check Users/Public/Documents (and Steam/EMU subfolders deeply!)
    add("Public Documents", Path(public_dir) / "Documents", 4)
    add("Public Documents (Fallback)", r"C:\Users\Public\Documents", 4)
    add("Saved Games", Path(user_profile) / "Saved Games", 3)
    add("Documents / My Games", Path(user_profile) / "Documents" / "My Games", 3)
    add("Documents", Path(user_profile) / "Documents", 3)
    add("AppData Roaming", appdata, 3)
    add("AppData Local", local_appdata, 4)
    if local_appdata:
        add("AppData LocalLow", Path(local_appdata).parent / "LocalLow", 3)
    add("ProgramData (Saves)", Path(program_data) / "Steam", 3)
    add("ProgramData (Orbit)", Path(program_data) / "Orbit", 3)
    add("ProgramData (RLD!)", Path(program_data) / "RLD!", 3)
    if install_dir:
        add("Game Folder", install_dir, 4)

    return roots


def _match_score(candidate: Path, source_label: str, title: str, exe_stem: str, appid: str, is_game_dir: bool) -> tuple[int, str]:
    name = candidate.name
    name_low = name.lower()
    if name_low in NOISE_DIR_NAMES:
        return (0, "")

    rel_parts = [p.lower() for p in candidate.parts[-3:]]
    joined_compact = _compact(" ".join(rel_parts))
    name_compact = _compact(name)
    title_compact = _compact(title)
    exe_compact = _compact(exe_stem)
    title_tokens = _tokenize(title)

    score = 0
    reason = ""

    # 1. Exact Steam AppID match (huge win for Public/Documents/Steam/CODEX/<AppID> etc.)
    if appid and name == appid:
        score += 130
        reason = f"Steam AppID {appid}"
    elif appid and appid in rel_parts:
        # Don't double-score deeper children equally unless save-like
        score += 75
        reason = f"Inside AppID {appid}"

    # 2. SaveGames / UE Saved folder match
    if is_game_dir:
        if name_low in {"savegames", "saves", "save", "savedata", "save_data", "userdata", "profile", "profiles"}:
            score += 95
            reason = "In-game save folder"
        return (score, reason)

    # 3. Title/Exe matching
    if title_compact and len(title_compact) >= 3:
        if name_compact == title_compact:
            score += 110
            reason = "Exact title match"
        elif title_compact in name_compact or (len(name_compact) >= 5 and name_compact in title_compact):
            score += 75
            reason = "Title match"
        elif title_tokens:
            overlap = sum(1 for t in title_tokens if t in name_low or (len(t) >= 4 and t in joined_compact))
            ratio = overlap / len(title_tokens)
            if ratio >= 0.75 and overlap >= 1:
                score += int(60 + 25 * ratio)
                reason = "Strong keyword match"
            elif overlap >= 2 or (len(title_tokens) == 1 and overlap == 1 and len(title_tokens[0]) >= 4):
                score += 48
                reason = "Keyword match"

    if exe_compact and len(exe_compact) >= 4 and score < 80:
        clean_exe = re.sub(r"(win64|shipping|x64|dx12|dx11)", "", exe_compact)
        if clean_exe and len(clean_exe) >= 4 and (clean_exe == name_compact or clean_exe in name_compact):
            score += 72
            reason = "Executable name match"

    # Boost recognized save directory layouts
    if score > 0:
        if (candidate / "Saved" / "SaveGames").is_dir():
            score += 20
        elif name_low in {"savegames", "saves", "save"}:
            score += 18
        if "Public Documents" in source_label and any(e in joined_compact for e in ("steam", "codex", "rune", "empress", "tenoke", "flt", "gog", "uplay", "socialclub", "cpy")):
            score += 22
            if not reason:
                reason = "Public Documents emulator save"

    # Also detect exact parent match for UE SaveGames (e.g., LocalAppData\<Project>\Saved\SaveGames)
    if name_low == "savegames" and candidate.parent.name.lower() == "saved":
        proj_compact = _compact(candidate.parent.parent.name)
        if proj_compact and title_compact and (proj_compact in title_compact or title_compact in proj_compact):
            score = max(score, 118)
            reason = "Unreal Engine SaveGames"

    return (score, reason)


def discover_save_paths(game: dict[str, Any], max_results: int = 16) -> list[dict[str, Any]]:
    """Scan standard Windows save directories including C:\\Users\\Public\\Documents."""
    title = game.get("title", "")
    exe_path = game.get("exe_path", "")
    exe_stem = Path(exe_path).stem if exe_path else ""
    install_dir = game.get("install_dir", "")
    appid = str(game.get("steam_appid", "") or "").strip()

    # Also include generic Public Documents emulator folders even if AppID isn't matched (marked low confidence)
    candidates: dict[str, dict[str, Any]] = {}
    roots = get_search_roots(install_dir)

    for source_label, root, max_depth in roots:
        is_game_dir = source_label == "Game Folder"
        try:
            for dirpath, dirnames, _filenames in os.walk(root):
                cur = Path(dirpath)
                depth = len(cur.relative_to(root).parts)
                if depth > max_depth:
                    dirnames[:] = []
                    continue
                # Prune noisy system/browser folders early
                dirnames[:] = [
                    d for d in dirnames
                    if d.lower() not in NOISE_DIR_NAMES and not d.startswith(".")
                ]
                if depth == 0:
                    continue

                sc, reason = _match_score(cur, source_label, title, exe_stem, appid, is_game_dir)

                # Special handling: if we hit an emulator dir in Public Documents without AppID,
                # descend into its children and list exact named game folders
                if sc == 0 and "Public Documents" in source_label and cur.name.lower() in EMU_CONTAINER_NAMES:
                    continue

                if sc >= 45:
                    # Prefer nested Saved/SaveGames if it exists
                    target = cur
                    if (cur / "Saved" / "SaveGames").is_dir():
                        target = cur / "Saved" / "SaveGames"
                        reason = "Unreal Engine SaveGames"
                        sc += 15
                    elif (cur / "SaveGames").is_dir() and target.name.lower() != "savegames":
                        target = cur / "SaveGames"
                        sc += 10
                    elif (cur / "Saves").is_dir() and target.name.lower() != "saves":
                        target = cur / "Saves"
                        sc += 8

                    stats = _dir_save_stats(target, max_files=250)
                    if stats["files"] == 0 and not reason.startswith(("Unreal Engine", "In-game")):
                        continue
                    if stats["save_like"] > 0:
                        sc += 15
                    if stats["newest_mtime"] and (time.time() - stats["newest_mtime"]) < 86400 * 30:
                        sc += 8

                    norm = os.path.normcase(os.path.normpath(str(target)))
                    prev = candidates.get(norm)
                    entry = {
                        "path": str(target),
                        "source": source_label,
                        "reason": reason or source_label,
                        "score": min(100, sc),
                        "file_count": stats["files"],
                        "size_bytes": stats["bytes"],
                        "newest_mtime": stats["newest_mtime"],
                    }
                    if not prev or entry["score"] > prev["score"]:
                        candidates[norm] = entry
        except OSError:
            continue

    results = sorted(candidates.values(), key=lambda c: (c["score"], c["newest_mtime"]), reverse=True)
    return results[:max_results]


def browse_public_documents_saves() -> list[dict[str, Any]]:
    """List top-level game/emulator save folders inside C:\\Users\\Public\\Documents for quick inspection."""
    pub = Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Documents"
    if not pub.is_dir():
        return []
    found: list[dict[str, Any]] = []
    for dirpath, dirnames, filenames in os.walk(pub):
        cur = Path(dirpath)
        depth = len(cur.relative_to(pub).parts)
        if depth > 4:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d.lower() not in NOISE_DIR_NAMES]
        if depth == 0:
            continue
        if filenames and depth >= 1:
            stats = _dir_save_stats(cur, max_files=120)
            if stats["save_like"] > 0 or cur.name.isdigit() or any(p.lower() in EMU_CONTAINER_NAMES for p in cur.parts):
                found.append({
                    "path": str(cur),
                    "rel_path": str(cur.relative_to(pub)),
                    "file_count": stats["files"],
                    "size_bytes": stats["bytes"],
                    "newest_mtime": stats["newest_mtime"],
                })
    found.sort(key=lambda x: x["newest_mtime"], reverse=True)
    return found[:80]


def _game_backup_dir(game_id: str) -> Path:
    d = BACKUPS_DIR / game_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _manifest_path(game_id: str) -> Path:
    return _game_backup_dir(game_id) / "manifest.json"


def _load_manifest(game_id: str) -> list[dict[str, Any]]:
    mp = _manifest_path(game_id)
    if not mp.exists():
        return []
    try:
        data = json.loads(mp.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_manifest(game_id: str, entries: list[dict[str, Any]]) -> None:
    mp = _manifest_path(game_id)
    mp.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")


def _compute_save_fingerprint(paths: list[dict[str, Any]]) -> tuple[str, int, int]:
    """Compute SHA-256 fingerprint across all files in enabled save paths."""
    h = hashlib.sha256()
    file_count = 0
    total_bytes = 0
    for item in paths:
        if not item.get("enabled", True):
            continue
        base = Path(item["path"])
        if not base.exists():
            continue
        if base.is_file():
            files = [base]
            root = base.parent
        else:
            files = []
            for dp, dns, fns in os.walk(base):
                dns.sort()
                for fn in sorted(fns):
                    files.append(Path(dp) / fn)
            root = base
        h.update(f"ROOT:{os.path.normcase(str(base))}\n".encode("utf-8"))
        for fp in files:
            try:
                rel = str(fp.relative_to(root))
                fh = hashlib.sha256()
                with fp.open("rb") as f:
                    for chunk in iter(lambda: f.read(512 * 1024), b""):
                        fh.update(chunk)
                st = fp.stat()
                h.update(f"{rel}|{st.st_size}|{fh.hexdigest()}\n".encode("utf-8"))
                file_count += 1
                total_bytes += st.st_size
            except OSError:
                continue
    return h.hexdigest(), file_count, total_bytes


def list_backups(game_id: str) -> list[dict[str, Any]]:
    entries = _load_manifest(game_id)
    bdir = _game_backup_dir(game_id)
    valid: list[dict[str, Any]] = []
    for e in entries:
        zf = bdir / e.get("filename", "")
        if zf.is_file():
            e["exists"] = True
            e["zip_path"] = str(zf)
            e["zip_size"] = zf.stat().st_size
            valid.append(e)
    valid.sort(key=lambda x: x.get("created_at", 0), reverse=True)
    return valid


def create_backup(
    game: dict[str, Any],
    trigger: str = "manual",
    note: str = "",
    force: bool = False,
    retention: int = 15,
) -> dict[str, Any]:
    """Create a compressed zip backup of all enabled save paths with SHA-256 deduplication."""
    game_id = game["id"]
    save_paths = [p for p in game.get("save_paths", []) if p.get("enabled", True) and Path(p.get("path", "")).exists()]
    if not save_paths:
        return {"ok": False, "skipped": True, "reason": "No active save paths configured."}

    fingerprint, file_count, total_bytes = _compute_save_fingerprint(save_paths)
    if file_count == 0:
        return {"ok": False, "skipped": True, "reason": "Save directories are currently empty."}

    entries = _load_manifest(game_id)
    if not force and entries:
        latest = max(entries, key=lambda x: x.get("created_at", 0))
        if latest.get("fingerprint") == fingerprint:
            return {
                "ok": True,
                "skipped": True,
                "reason": "Saves unchanged since last backup.",
                "backup": latest,
            }

    bdir = _game_backup_dir(game_id)
    now = time.time()
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(now))
    bid = uuid.uuid4().hex[:8]
    filename = f"save_{stamp}_{trigger}_{bid}.zip"
    zip_path = bdir / filename

    meta_roots: list[dict[str, Any]] = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for idx, item in enumerate(save_paths):
            base = Path(item["path"])
            arc_root = f"slot_{idx}"
            meta_roots.append({
                "slot": arc_root,
                "original_path": str(base),
                "is_file": base.is_file(),
                "label": item.get("label") or item.get("source") or base.name,
            })
            if base.is_file():
                zf.write(base, f"{arc_root}/{base.name}")
            else:
                for dp, _dns, fns in os.walk(base):
                    for fn in fns:
                        fp = Path(dp) / fn
                        try:
                            rel = fp.relative_to(base)
                            zf.write(fp, f"{arc_root}/{rel.as_posix()}")
                        except OSError:
                            continue
        zf.writestr(
            "_antigravity_meta.json",
            json.dumps({"game_id": game_id, "game_title": game.get("title", ""), "roots": meta_roots, "created_at": now}, indent=2),
        )

    entry = {
        "id": bid,
        "filename": filename,
        "created_at": now,
        "trigger": trigger,
        "note": note.strip(),
        "pinned": False,
        "fingerprint": fingerprint,
        "file_count": file_count,
        "raw_bytes": total_bytes,
        "zip_size": zip_path.stat().st_size,
        "roots": meta_roots,
    }
    entries.append(entry)

    # Apply retention policy (never delete pinned backups!)
    if retention > 0:
        unpinned = sorted([e for e in entries if not e.get("pinned")], key=lambda x: x.get("created_at", 0), reverse=True)
        to_remove = unpinned[retention:]
        remove_ids = {e["id"] for e in to_remove}
        for e in to_remove:
            try:
                (bdir / e["filename"]).unlink(missing_ok=True)
            except OSError:
                pass
        entries = [e for e in entries if e["id"] not in remove_ids]

    _save_manifest(game_id, entries)
    invalidate_backup_stats_cache()
    return {"ok": True, "skipped": False, "backup": {**entry, "zip_path": str(zip_path)}}


def restore_backup(game: dict[str, Any], backup_id: str) -> dict[str, Any]:
    """Safely restore a backup zip after creating a pre-restore safety snapshot."""
    game_id = game["id"]
    entries = _load_manifest(game_id)
    target = next((e for e in entries if e.get("id") == backup_id), None)
    if not target:
        return {"ok": False, "error": "Backup entry not found."}
    bdir = _game_backup_dir(game_id)
    zip_path = bdir / target["filename"]
    if not zip_path.is_file():
        return {"ok": False, "error": "Backup archive file is missing on disk."}

    # Safety snapshot of current saves first
    safety = create_backup(game, trigger="pre_restore", note="Auto safety snapshot before restore", force=True, retention=0)

    restored_files = 0
    with zipfile.ZipFile(zip_path, "r") as zf:
        meta = json.loads(zf.read("_antigravity_meta.json").decode("utf-8"))
        for root_info in meta.get("roots", []):
            slot = root_info["slot"]
            dest = Path(root_info["original_path"])
            is_file = root_info.get("is_file", False)
            prefix = f"{slot}/"
            members = [m for m in zf.namelist() if m.startswith(prefix) and not m.endswith("/")]
            if is_file and members:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(members[0]) as src, dest.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                restored_files += 1
            else:
                dest.mkdir(parents=True, exist_ok=True)
                for member in members:
                    rel = member[len(prefix):]
                    # Path traversal guard
                    out_path = (dest / rel).resolve()
                    if not str(out_path).startswith(str(dest.resolve())):
                        continue
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member) as src, out_path.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                    restored_files += 1

    return {
        "ok": True,
        "restored_files": restored_files,
        "safety_backup": safety.get("backup", {}).get("filename", "") if safety.get("ok") else "",
    }


def toggle_pin_backup(game_id: str, backup_id: str) -> dict[str, Any]:
    entries = _load_manifest(game_id)
    for e in entries:
        if e.get("id") == backup_id:
            e["pinned"] = not bool(e.get("pinned"))
            _save_manifest(game_id, entries)
            return {"ok": True, "pinned": e["pinned"]}
    return {"ok": False, "error": "Backup not found."}


def update_backup_note(game_id: str, backup_id: str, note: str) -> dict[str, Any]:
    entries = _load_manifest(game_id)
    for e in entries:
        if e.get("id") == backup_id:
            e["note"] = note.strip()
            _save_manifest(game_id, entries)
            return {"ok": True, "note": e["note"]}
    return {"ok": False, "error": "Backup not found."}


def delete_backup(game_id: str, backup_id: str) -> dict[str, Any]:
    entries = _load_manifest(game_id)
    bdir = _game_backup_dir(game_id)
    target = next((e for e in entries if e.get("id") == backup_id), None)
    if not target:
        return {"ok": False, "error": "Backup not found."}
    if target.get("pinned"):
        return {"ok": False, "error": "Unpin this backup before deleting it."}
    try:
        (bdir / target["filename"]).unlink(missing_ok=True)
    except OSError:
        pass
    entries = [e for e in entries if e.get("id") != backup_id]
    _save_manifest(game_id, entries)
    invalidate_backup_stats_cache()
    return {"ok": True}


_BACKUP_STATS_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}


def invalidate_backup_stats_cache() -> None:
    _BACKUP_STATS_CACHE["ts"] = 0.0
    _BACKUP_STATS_CACHE["data"] = None


def get_total_backup_stats(force: bool = False) -> dict[str, Any]:
    now = time.monotonic()
    if not force and _BACKUP_STATS_CACHE["data"] is not None and (now - _BACKUP_STATS_CACHE["ts"]) < 10.0:
        return _BACKUP_STATS_CACHE["data"]
    total_bytes = 0
    total_count = 0
    by_game: dict[str, dict[str, Any]] = {}
    if not BACKUPS_DIR.is_dir():
        res = {"total_bytes": 0, "total_count": 0, "by_game": {}}
        _BACKUP_STATS_CACHE["ts"] = now
        _BACKUP_STATS_CACHE["data"] = res
        return res
    for sub in BACKUPS_DIR.iterdir():
        if not sub.is_dir():
            continue
        zips = list(sub.glob("*.zip"))
        sz = 0
        valid_count = 0
        for z in zips:
            try:
                sz += z.stat().st_size
                valid_count += 1
            except OSError:
                continue
        total_bytes += sz
        total_count += valid_count
        by_game[sub.name] = {"count": valid_count, "bytes": sz}
    res = {"total_bytes": total_bytes, "total_count": total_count, "by_game": by_game}
    _BACKUP_STATS_CACHE["ts"] = now
    _BACKUP_STATS_CACHE["data"] = res
    return res
