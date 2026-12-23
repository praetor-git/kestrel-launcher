"""Fast game media scanner for C:\\Users\\Videos\\NVIDIA and Captures (supported image & video formats only)."""

from __future__ import annotations

import hashlib
import os
import re
import threading
from pathlib import Path
from typing import Any

from PIL import Image

from .storage import DATA_DIR

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v"}
SUPPORTED_EXTS = IMAGE_EXTS | VIDEO_EXTS

MEDIA_THUMB_DIR = DATA_DIR / "media_thumbs"

# Token registry so the local HTTP server only ever serves verified media files discovered by this module
_token_lock = threading.Lock()
_token_to_path: dict[str, str] = {}

NOISE_FOLDERS = {
    "desktop", "base profile", "compressed", "geforce now", "potplayer",
    "telegram desktop", "brave", "zen browser", "file explorer", "steam",
    "xbox", "msi afterburner", "kryptex", "screenshot", "screenshots",
}

STRIP_SUFFIX_RE = re.compile(
    r"(?i)(?:\(c\)\s*\d{4}.*|-\s*\d+\.\d+.*|(?:x64vk|win64|win32|x64|dx12|dx11)|\b(?:shipping|steam|gog)\b|[\u2122\u00ae])"
)


def _norm_words(text: str) -> str:
    clean = STRIP_SUFFIX_RE.sub(" ", text)
    clean = re.sub(r"[^a-zA-Z0-9]+", " ", clean.lower())
    return re.sub(r"\s+", " ", clean).strip()


def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _norm_words(text))


def get_media_roots(custom_roots: list[str] | None = None) -> list[tuple[str, Path]]:
    roots: list[tuple[str, Path]] = []
    seen: set[str] = set()

    def add(label: str, p: str | Path) -> None:
        pp = Path(os.path.expandvars(str(p)))
        if not pp.is_dir():
            return
        k = os.path.normcase(str(pp.resolve()))
        if k in seen:
            return
        seen.add(k)
        roots.append((label, pp))

    videos = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Videos"
    add("NVIDIA", videos / "NVIDIA")
    add("Captures", videos / "Captures")
    for cr in custom_roots or []:
        if cr:
            add("Custom", cr)
    return roots


def _register_token(file_path: Path) -> str:
    norm = os.path.normpath(str(file_path))
    tok = hashlib.sha1(norm.encode("utf-8", errors="ignore")).hexdigest()[:16]
    with _token_lock:
        _token_to_path[tok] = norm
    return tok


def resolve_media_token(token: str) -> Path | None:
    with _token_lock:
        p = _token_to_path.get(token)
    if not p:
        return None
    pp = Path(p)
    return pp if pp.is_file() and pp.suffix.lower() in SUPPORTED_EXTS else None


def _match_folder_to_game(folder_name: str, game: dict[str, Any], all_titles_norm: list[str]) -> bool:
    """Strictly match a NVIDIA/Captures subfolder to a game without confusing sequels."""
    f_low = folder_name.strip().lower()
    if f_low in NOISE_FOLDERS or f_low.startswith("fps_"):
        return False

    f_norm = _norm_words(folder_name)
    f_comp = _compact(folder_name)
    if not f_norm:
        return False

    title = game.get("title", "")
    t_norm = _norm_words(title)
    t_comp = _compact(title)
    exe_stem = Path(game.get("exe_path", "")).stem
    exe_comp = _compact(exe_stem)
    raw_exe_comp = re.sub(r"[^a-z0-9]", "", exe_stem.lower())
    raw_f_comp = re.sub(r"[^a-z0-9]", "", folder_name.lower())

    if f_norm == t_norm or (f_comp and f_comp == t_comp):
        return True
    if raw_exe_comp and len(raw_exe_comp) >= 5 and raw_f_comp == raw_exe_comp:
        return True
    if exe_comp and len(exe_comp) >= 5 and f_comp == exe_comp:
        return True

    f_tokens = f_norm.split()
    t_tokens = t_norm.split()
    if len(t_tokens) >= 2 and f_tokens == t_tokens:
        return True
    if len(t_tokens) >= 1 and f_tokens[: len(t_tokens)] == t_tokens and len(f_tokens) > len(t_tokens):
        return False
    if len(f_tokens) >= 2 and t_tokens[: len(f_tokens)] == f_tokens:
        if any(other != t_norm and other == f_norm for other in all_titles_norm):
            return False
        return False
    return False


def _match_loose_filename(filename: str, game: dict[str, Any]) -> bool:
    """Match loose files directly inside Captures\\ (e.g. 'DOOMEternal 12_19_2026 9_31_28 PM.png')."""
    stem = Path(filename).stem
    prefix = re.sub(r"\s+\d{1,4}[_\-\.]\d{1,2}[_\-\.]\d{1,4}.*$", "", stem).strip()
    if not prefix:
        return False
    p_comp = re.sub(r"[^a-z0-9]", "", prefix.lower())
    t_comp = re.sub(r"[^a-z0-9]", "", game.get("title", "").lower())
    exe_comp = re.sub(r"[^a-z0-9]", "", Path(game.get("exe_path", "")).stem.lower())
    return (t_comp and len(t_comp) >= 4 and p_comp == t_comp) or (exe_comp and len(exe_comp) >= 4 and p_comp == exe_comp)


def scan_game_media(
    game: dict[str, Any],
    all_games: list[dict[str, Any]],
    port: int,
    custom_roots: list[str] | None = None,
) -> dict[str, Any]:
    """Return supported screenshots and video clips for a game (skips unsupported .jxr files)."""
    roots = get_media_roots(custom_roots)
    all_titles_norm = [_norm_words(g.get("title", "")) for g in all_games]

    raw_items: list[tuple[str, Path]] = []
    matched_folders: list[str] = []

    for label, root in roots:
        try:
            for child in root.iterdir():
                if child.is_dir():
                    if _match_folder_to_game(child.name, game, all_titles_norm):
                        matched_folders.append(str(child))
                        for fp in child.iterdir():
                            if fp.is_file() and fp.suffix.lower() in SUPPORTED_EXTS:
                                raw_items.append((label, fp))
                elif child.is_file():
                    if child.suffix.lower() in SUPPORTED_EXTS and _match_loose_filename(child.name, game):
                        raw_items.append((label, child))
        except OSError:
            continue

    screenshots: list[dict[str, Any]] = []
    videos: list[dict[str, Any]] = []
    seen: set[str] = set()

    for label, fp in raw_items:
        norm = os.path.normcase(str(fp))
        if norm in seen:
            continue
        seen.add(norm)
        ext = fp.suffix.lower()
        try:
            st = fp.stat()
        except OSError:
            continue

        tok = _register_token(fp)
        if ext in VIDEO_EXTS:
            videos.append({
                "id": tok,
                "kind": "video",
                "name": fp.name,
                "source": label,
                "path": str(fp),
                "size_bytes": st.st_size,
                "mtime": st.st_mtime,
                "url": f"http://127.0.0.1:{port}/media/{tok}",
                "ext": ext.lstrip(".").upper(),
            })
        elif ext in IMAGE_EXTS:
            screenshots.append({
                "id": tok,
                "kind": "image",
                "name": fp.name,
                "source": label,
                "path": str(fp),
                "can_preview": True,
                "size_bytes": st.st_size,
                "mtime": st.st_mtime,
                "url": f"http://127.0.0.1:{port}/media/{tok}",
                "thumb_url": f"http://127.0.0.1:{port}/media_thumb/{tok}",
                "ext": ext.lstrip(".").upper(),
            })

    screenshots.sort(key=lambda x: x["mtime"], reverse=True)
    videos.sort(key=lambda x: x["mtime"], reverse=True)
    combined = sorted([*screenshots, *videos], key=lambda x: x["mtime"], reverse=True)

    return {
        "items": combined,
        "screenshots": screenshots,
        "videos": videos,
        "counts": {
            "total": len(combined),
            "screenshots": len(screenshots),
            "videos": len(videos),
        },
        "matched_folders": sorted(set(matched_folders)),
    }


def get_or_build_thumbnail(token: str, max_w: int = 560) -> Path | None:
    """Create and cache a lightweight JPEG thumbnail so large screenshots scroll at 240Hz."""
    src = resolve_media_token(token)
    if not src or src.suffix.lower() not in IMAGE_EXTS:
        return None
    MEDIA_THUMB_DIR.mkdir(parents=True, exist_ok=True)
    thumb = MEDIA_THUMB_DIR / f"{token}.jpg"
    try:
        if thumb.is_file() and thumb.stat().st_mtime >= src.stat().st_mtime:
            return thumb
        with Image.open(src) as img:
            img = img.convert("RGB")
            if img.width > max_w:
                h = max(1, int(img.height * (max_w / img.width)))
                img = img.resize((max_w, h), Image.Resampling.LANCZOS)
            img.save(thumb, "JPEG", quality=82, optimize=True)
        return thumb
    except Exception:
        return src
