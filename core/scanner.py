"""Smart DRM-free game folder scanner, executable ranker, and engine detector."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from .pe_info import get_pe_version

SKIP_EXE_PATTERNS = (
    "unins",
    "uninstall",
    "setup",
    "install",
    "redist",
    "vcredist",
    "vc_redist",
    "dxsetup",
    "directx",
    "crash",
    "bugreport",
    "reporter",
    "unitycrashhandler",
    "easyanticheat",
    "battleye",
    "beclient",
    "beservice",
    "dotnet",
    "ue4prereq",
    "ueprereq",
    "prereq",
    "activation",
    "updater",
    "patcher",
    "benchmark",
    "config",
    "settings",
    "helper",
    "cefprocess",
    "webhelper",
    "zfgamebrowser",
    "subproc",
    "python",
    "7z",
    "rar",
    "quicksfv",
    "md5",
    "checksum",
    "modmanager",
    "vortex",
    "steamclient",
)

SKIP_DIR_NAMES = {
    "_commonredist",
    "redist",
    "redistributables",
    "directx",
    "vcredist",
    "bonus",
    "soundtrack",
    "ost",
    "artbook",
    "wallpapers",
    "extras",
    "__installer",
    "support",
    "prerequisites",
    ".antigravity_backup",
    "crashreportclient",
    "mono",
    "dotnet",
}

RELEASE_NOISE_RE = re.compile(
    r"(?i)\b(repack|fitgirl|dodi|elamigos|codex|rune|tenoke|flt|fairlight|empress|skidrow|plaza|gog|drm[\s\-]?free|"
    r"v\d+(?:\.\d+)*|build\s*\d+|update\s*\d+|hotfix|win64|win32|x64|x86|shipping|binaries|"
    r"multi\d+|eng|rus|goty|definitive\s+edition|enhanced\s+edition|complete\s+edition|directors?\s+cut)\b"
)


def clean_game_title(raw: str) -> str:
    """Turn a folder/exe name like 'Cyberpunk.2077.v2.2.GOG' into 'Cyberpunk 2077'."""
    name = raw
    # Remove bracketed tags like [FitGirl], (GOG), etc.
    name = re.sub(r"\[[^\]]*\]", " ", name)
    name = re.sub(r"\([^)]*(?:repack|gog|v\d|build|x64|win64|multi|dlc)[^)]*\)", " ", name, flags=re.I)
    # Strip dotted version numbers BEFORE converting dots to spaces (so v2.2.1 doesn't leave stray "2 1")
    name = re.sub(r"(?i)(?:^|[\s._\-])v\d+(?:\.\d+)+[a-z]?(?=$|[\s._\-])", " ", name)
    name = re.sub(r"[\._]+", " ", name)
    name = RELEASE_NOISE_RE.sub(" ", name)
    # Split camelCase gently if single long token
    if " " not in name.strip() and re.search(r"[a-z][A-Z]", name):
        name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
        name = re.sub(r"(?<=[A-Za-z])(?=\d)", " ", name)
    name = re.sub(r"\s*[-:]\s*$", "", name)
    name = re.sub(r"\s+", " ", name).strip(" -_.")
    return name or raw.strip()


def extract_steam_appid(install_dir: str | Path) -> str:
    """Look for a Steam AppID inside DRM-free emulator metadata files (read-only)."""
    root = Path(install_dir)
    if not root.is_dir():
        return ""
    candidates = ("steam_appid.txt", "steam_emu.ini", "codex.cfg", "rune.ini", "tenoke.ini", "flt.ini", "SmartSteamEmu.ini", "cream_api.ini")
    checked = 0
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        if depth > 4 or checked > 200:
            dirnames[:] = []
            continue
        checked += 1
        lower_map = {fn.lower(): fn for fn in filenames}
        for target in candidates:
            actual = lower_map.get(target.lower())
            if not actual:
                continue
            fpath = Path(dirpath) / actual
            try:
                txt = fpath.read_text(encoding="utf-8", errors="ignore")[:8192]
            except OSError:
                continue
            if target == "steam_appid.txt":
                m = re.search(r"\b(\d{3,9})\b", txt)
                if m:
                    return m.group(1)
            else:
                m = re.search(r"(?im)^\s*(?:AppId|AppID|app_id|SteamAppId)\s*=\s*(\d{3,9})\b", txt)
                if m:
                    return m.group(1)
    return ""


def detect_engine(install_dir: str | Path, exe_path: str | Path | None = None) -> tuple[str, str, str]:
    """Return (engine_name, engine_version, preferred_binary_dir)."""
    root = Path(install_dir)
    exe = Path(exe_path) if exe_path else None
    binary_dir = str(exe.parent) if exe else str(root)

    if not root.is_dir():
        return ("Unknown", "", binary_dir)

    # Unreal Engine check
    shipping_exes: list[Path] = []
    has_ue_paks = False
    has_iostore = False
    has_engine_binaries = (root / "Engine" / "Binaries").is_dir()

    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        if depth > 5:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIR_NAMES]
        low_dir = dirpath.lower()
        for fn in filenames:
            lfn = fn.lower()
            if lfn.endswith("-shipping.exe") or lfn.endswith("win64-shipping.exe"):
                shipping_exes.append(Path(dirpath) / fn)
            elif lfn.endswith(".pak") and "paks" in low_dir:
                has_ue_paks = True
            elif lfn.endswith((".utoc", ".ucas")) and "paks" in low_dir:
                has_iostore = True
                has_ue_paks = True

    if shipping_exes or (has_engine_binaries and has_ue_paks):
        ue_ver = ""
        if shipping_exes:
            # Prefer largest shipping exe
            shipping_exes.sort(key=lambda p: p.stat().st_size if p.exists() else 0, reverse=True)
            best_ship = shipping_exes[0]
            binary_dir = str(best_ship.parent)
            pe = get_pe_version(best_ship)
            ver = pe.get("product_version") or pe.get("file_version") or ""
            if ver.startswith(("5.", "UE5")):
                return ("Unreal Engine 5", ver, binary_dir)
            elif ver.startswith(("4.", "UE4")):
                return ("Unreal Engine 4", ver, binary_dir)
            ue_ver = ver
        # Check IoStore (.utoc/.ucas) + Engine/Binaries/ThirdParty heuristics
        if has_iostore:
            # Check for UE5 indicators (Streamline / Nanite / Lumen / Win64 folder vs WindowsNoEditor)
            has_d3d12 = any((Path(binary_dir) / "D3D12").is_dir() for _ in [0])
            if has_d3d12 or (root / "Engine" / "Binaries" / "Win64").is_dir():
                return ("Unreal Engine 5", ue_ver, binary_dir)
            return ("Unreal Engine 4/5", ue_ver, binary_dir)
        return ("Unreal Engine 4", ue_ver, binary_dir)

    # Unity check
    if (root / "UnityPlayer.dll").is_file() or any(d.name.endswith("_Data") for d in root.iterdir() if d.is_dir()):
        pe = get_pe_version(root / "UnityPlayer.dll")
        return ("Unity", pe.get("file_version", ""), binary_dir)

    # REDengine (Cyberpunk 2077 / Witcher 3)
    if (root / "bin" / "x64" / "Cyberpunk2077.exe").is_file() or (root / "r6" / "config").is_dir():
        return ("REDengine 4", "", str(root / "bin" / "x64") if (root / "bin" / "x64").is_dir() else binary_dir)
    if (root / "bin" / "x64_dx12" / "witcher3.exe").is_file():
        return ("REDengine 3", "", str(root / "bin" / "x64_dx12"))
    if (root / "bin" / "x64" / "witcher3.exe").is_file():
        return ("REDengine 3", "", str(root / "bin" / "x64"))

    # RE Engine (Capcom)
    if any(p.name.lower().startswith("re_chunk_000.pak") for p in root.glob("*.pak")):
        return ("RE Engine", "", binary_dir)

    # Creation Engine (Bethesda)
    if any((root / f).is_file() for f in ("SkyrimSE.exe", "Fallout4.exe", "Starfield.exe", "OblivionRemastered.exe")):
        return ("Creation Engine", "", binary_dir)

    # Godot
    if any(root.glob("*.pck")):
        return ("Godot", "", binary_dir)

    # Source / Source 2
    if (root / "game" / "bin" / "win64").is_dir() or any(root.glob("*/gameinfo.gi")):
        return ("Source 2", "", binary_dir)
    if any(root.glob("*/gameinfo.txt")):
        return ("Source", "", binary_dir)

    # DirectX / generic
    return ("Custom / Native", "", binary_dir)


def _score_exe(exe: Path, install_dir: Path, folder_title_low: str) -> int:
    name_low = exe.stem.lower()
    full_low = str(exe).lower()
    if any(pat in name_low for pat in SKIP_EXE_PATTERNS):
        return -1000
    score = 0
    try:
        size_mb = exe.stat().st_size / (1024 * 1024)
    except OSError:
        return -1000
    if size_mb < 0.08:
        return -500

    # Shipping exe for UE and \Ship\ folders (e.g. Hades II) are strongly preferred!
    if "shipping" in name_low and "win64" in name_low:
        score += 180
    elif "shipping" in name_low:
        score += 120
    if "\\ship\\" in full_low or "/ship/" in full_low:
        score += 80
    elif "\\release\\" in full_low or "/release/" in full_low:
        score -= 30
    # Size bonus (real game exes are usually larger than tiny stubs)
    score += min(60, int(size_mb * 1.2))
    # Shallow depth bonus
    depth = len(exe.relative_to(install_dir).parts)
    score += max(0, 25 - depth * 6)
    # Match folder name tokens
    tokens = [t for t in re.split(r"[\s_\-\.]+", folder_title_low) if len(t) >= 3]
    matches = sum(1 for t in tokens if t in name_low)
    score += matches * 30
    # Prefer x64 / dx12 binaries
    if "x64_dx12" in full_low:
        score += 35
    elif "win64" in full_low or "x64" in full_low:
        score += 20
    elif "win32" in full_low or "x86" in full_low:
        score -= 10
    if "launcher" in name_low:
        score -= 25
    return score


def find_game_executables(install_dir: str | Path, max_depth: int = 5) -> list[dict[str, Any]]:
    """Find and rank candidate game executables inside a single game folder."""
    root = Path(install_dir)
    if not root.is_dir():
        return []
    title_low = clean_game_title(root.name).lower()
    candidates: list[dict[str, Any]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        if depth > max_depth:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIR_NAMES]
        for fn in filenames:
            if not fn.lower().endswith(".exe"):
                continue
            p = Path(dirpath) / fn
            sc = _score_exe(p, root, title_low)
            if sc <= -100:
                continue
            candidates.append({
                "path": str(p),
                "name": fn,
                "rel_path": str(p.relative_to(root)),
                "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
                "score": sc,
            })
    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates


def analyze_game_folder(folder_path: str | Path) -> dict[str, Any] | None:
    """Analyze a single game directory and return metadata for adding to library."""
    root = Path(folder_path)
    if not root.is_dir():
        return None
    exes = find_game_executables(root)
    if not exes:
        return None
    best = exes[0]
    engine, engine_ver, binary_dir = detect_engine(root, best["path"])
    pe = get_pe_version(best["path"])
    raw_title = root.name
    # If ProductName is clean and readable, consider it as a hint
    title = clean_game_title(raw_title)
    prod = pe.get("product_name", "")
    if prod and len(prod) >= 3 and "unreal" not in prod.lower() and "unity" not in prod.lower() and "bootstrap" not in prod.lower():
        if len(title) < 3:
            title = prod
    appid = extract_steam_appid(root)
    return {
        "title": title,
        "install_dir": str(root),
        "exe_path": best["path"],
        "binary_dir": binary_dir,
        "engine": engine,
        "engine_version": engine_ver,
        "steam_appid": appid,
        "candidates": exes[:12],
    }


def scan_library_root(root_folder: str | Path) -> list[dict[str, Any]]:
    """Scan a root folder like D:\\Games where each immediate child folder is a game."""
    root = Path(root_folder)
    if not root.is_dir():
        return []
    discovered: list[dict[str, Any]] = []
    # Also check if root itself is a single game folder
    direct_exes = [p for p in root.glob("*.exe") if _score_exe(p, root, root.name.lower()) > 0]
    child_dirs = [d for d in sorted(root.iterdir()) if d.is_dir() and d.name.lower() not in SKIP_DIR_NAMES]
    if direct_exes and not any((d / "Engine").is_dir() for d in child_dirs) and len(child_dirs) <= 6:
        single = analyze_game_folder(root)
        if single:
            return [single]

    for child in child_dirs:
        if child.name.startswith("."):
            continue
        info = analyze_game_folder(child)
        if info:
            discovered.append(info)
    return discovered
