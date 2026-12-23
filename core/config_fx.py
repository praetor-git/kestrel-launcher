"""Universal multi-engine config scanner and post-processing setting editor (Chromatic Aberration focus!)."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import time
from pathlib import Path
from typing import Any

from .saves import _compact, _tokenize
from .storage import Storage
from .ue_tweaker import find_ue_config_info, apply_ue_tweaks

CONFIG_EXTS = {".ini", ".cfg", ".settings", ".json", ".xml"}
SKIP_CFG_DIRS = {
    ".antigravity_backup", "logs", "log", "crashes", "cache", "shadercache",
    "locales", "localization", "movies", "videos", "textures", "audio", "sound",
    "webcache", "gpucache", "packages", "redist", "_commonredist", "mono",
}
SKIP_CFG_NAMES = {
    "manifest.json", "package.json", "steam_emu.ini", "rune.ini", "tenoke.ini",
    "flt.ini", "codex.cfg", "desktop.ini", "imgui.ini", "version.json",
}

# Post-processing effect rules across Unreal, RE Engine, REDengine, Creation Engine, generic INI/JSON/CFG
POST_FX_RULES: list[dict[str, Any]] = [
    {
        "id": "chromatic_aberration",
        "title": "Chromatic Aberration",
        "highlight": True,
        "desc": "Eliminates red/blue color fringing & edge blur that many games hide from menus.",
        "ue_cvars": {"r.SceneColorFringeQuality": "0", "r.SceneColorFringe.Max": "0"},
        "patterns": [
            r"r\.SceneColorFringeQuality",
            r"r\.SceneColorFringe\.Max",
            r"b?Chromatic[_\s]?Aberration(?:Enabled|Quality)?",
            r"CAEnabled",
            r"ColorFringe",
            r"LensChromaticAberration",
        ],
        "off_value": "0",
        "on_value": "1",
    },
    {
        "id": "film_grain",
        "title": "Film Grain",
        "highlight": False,
        "desc": "Removes artificial analog static/noise overlay for a clean sharp picture.",
        "ue_cvars": {"r.Tonemapper.GrainQuantization": "0", "r.FilmGrain": "0"},
        "patterns": [
            r"r\.Tonemapper\.GrainQuantization",
            r"r\.FilmGrain",
            r"b?Film[_\s]?Grain(?:Enabled|Intensity|Quality)?",
            r"NoiseGrain",
            r"GrainEffect",
        ],
        "off_value": "0",
        "on_value": "1",
    },
    {
        "id": "motion_blur",
        "title": "Motion Blur",
        "highlight": False,
        "desc": "Stops camera & object smearing during fast pans.",
        "ue_cvars": {"r.MotionBlurQuality": "0", "r.MotionBlur.Max": "0"},
        "patterns": [
            r"r\.MotionBlurQuality",
            r"r\.MotionBlur\.Max",
            r"b?Motion[_\s]?Blur(?:Enabled|Quality|Amount)?",
            r"bDoMotionBlur",
            r"PerObjectMotionBlur",
        ],
        "off_value": "0",
        "on_value": "1",
    },
    {
        "id": "depth_of_field",
        "title": "Depth of Field (DOF)",
        "highlight": False,
        "desc": "Removes blurry background / cutscene camera blur.",
        "ue_cvars": {"r.DepthOfFieldQuality": "0"},
        "patterns": [
            r"r\.DepthOfFieldQuality",
            r"b?Depth[_\s]?Of[_\s]?Field(?:Enabled|Quality)?",
            r"bDoDepthOfField",
            r"DOFEnabled",
        ],
        "off_value": "0",
        "on_value": "1",
    },
    {
        "id": "vignette",
        "title": "Vignette",
        "highlight": False,
        "desc": "Removes artificial dark shading around screen edges.",
        "ue_cvars": {"r.Tonemapper.Quality": "1"},
        "patterns": [
            r"b?Vignette(?:Enabled|Intensity|Quality|Effect)?",
            r"Vignetting",
            r"r\.Vignette",
        ],
        "off_value": "0",
        "on_value": "1",
    },
    {
        "id": "lens_flare",
        "title": "Lens Flare & Distortion",
        "highlight": False,
        "desc": "Removes camera glare spots and barrel/fisheye distortion.",
        "ue_cvars": {"r.LensFlareQuality": "0", "r.DefaultFeature.LensFlare": "False"},
        "patterns": [
            r"r\.LensFlareQuality",
            r"r\.DefaultFeature\.LensFlare",
            r"b?Lens[_\s]?Flare(?:Enabled|Quality)?",
            r"b?Lens[_\s]?Distortion(?:Enabled)?",
            r"bLensFlares",
        ],
        "off_value": "0",
        "on_value": "1",
    },
    {
        "id": "bloom",
        "title": "Bloom",
        "highlight": False,
        "desc": "Controls soft light bleed around bright highlights.",
        "ue_cvars": {"r.BloomQuality": "0"},
        "patterns": [
            r"r\.BloomQuality",
            r"r\.DefaultFeature\.Bloom",
            r"b?Bloom(?:Enabled|Quality)?",
        ],
        "off_value": "0",
        "on_value": "1",
    },
    {
        "id": "auto_exposure",
        "title": "Auto-Exposure / Eye Adaptation",
        "highlight": False,
        "desc": "Stops blinding brightness flashes when moving between dark/bright zones.",
        "ue_cvars": {"r.EyeAdaptationQuality": "0"},
        "patterns": [
            r"r\.EyeAdaptationQuality",
            r"r\.DefaultFeature\.AutoExposure",
            r"Auto[_\s]?Exposure",
            r"Eye[_\s]?Adaptation",
        ],
        "off_value": "0",
        "on_value": "1",
    },
]


def _fx_backup_dir(install_dir: str) -> Path:
    return Path(install_dir) / ".antigravity_backup" / "configs"


def _format_off_value(existing_val: str) -> str:
    low = existing_val.strip().lower()
    if low in ("true", "false"):
        return "false" if existing_val[0].islower() else "False"
    if low in ("on", "off"):
        return "off" if existing_val[0].islower() else "Off"
    if low in ("enabled", "disabled"):
        return "disabled" if existing_val[0].islower() else "Disabled"
    if "." in low:
        return "0.0"
    return "0"


def _format_on_value(existing_val: str) -> str:
    low = existing_val.strip().lower()
    if low in ("true", "false"):
        return "true" if existing_val[0].islower() else "True"
    if low in ("on", "off"):
        return "on" if existing_val[0].islower() else "On"
    if low in ("enabled", "disabled"):
        return "enabled" if existing_val[0].is_lower() else "Enabled"
    if "." in low:
        return "1.0"
    return "1"


def _is_off_value(val: str) -> bool:
    s = val.strip().strip('"').lower()
    if s in ("0", "0.0", "0.00", "false", "off", "disabled", "none"):
        return True
    try:
        return float(s) == 0.0
    except ValueError:
        return False


def discover_config_files(game: dict[str, Any], max_files: int = 45) -> list[dict[str, Any]]:
    """Find readable config files across install dir, AppData, Documents/My Games, and Saved Games."""
    install_dir = Path(game.get("install_dir", ""))
    title_c = _compact(game.get("title", ""))
    exe_stem = _compact(Path(game.get("exe_path", "")).stem)
    tokens = _tokenize(game.get("title", ""))

    roots: list[tuple[str, Path, int]] = []
    if install_dir.is_dir():
        roots.append(("Game Folder", install_dir, 4))

    user_prof = Path(os.environ.get("USERPROFILE", str(Path.home())))
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    appdata = Path(os.environ.get("APPDATA", ""))
    locallow = local.parent / "LocalLow" if local.is_dir() else Path()

    # Check save path parents (often config sits right beside SaveGames!)
    for sp in game.get("save_paths", []):
        p = Path(sp.get("path", ""))
        if p.is_dir():
            roots.append(("Near Saves", p, 2))
            if p.parent.is_dir() and p.parent.name.lower() in {"saved", "config", "settings", "profiles"}:
                roots.append(("Near Saves", p.parent, 3))

    for label, base in [
        ("AppData Local", local),
        ("AppData Roaming", appdata),
        ("AppData LocalLow", locallow),
        ("Documents / My Games", user_prof / "Documents" / "My Games"),
        ("Documents", user_prof / "Documents"),
        ("Saved Games", user_prof / "Saved Games"),
    ]:
        if not base or not base.is_dir():
            continue
        try:
            for child in base.iterdir():
                if not child.is_dir():
                    continue
                cc = _compact(child.name)
                if not cc or cc in SKIP_CFG_DIRS:
                    continue
                hit = (title_c and (cc == title_c or (len(cc) >= 4 and cc in title_c) or (len(title_c) >= 4 and title_c in cc)))
                if not hit and exe_stem and len(exe_stem) >= 5 and (cc in exe_stem or exe_stem in cc):
                    hit = True
                if not hit and tokens and sum(1 for t in tokens if t in child.name.lower()) >= max(1, len(tokens) - 1) and len(child.name) >= 4:
                    hit = True
                if hit:
                    roots.append((label, child, 4))
        except OSError:
            continue

    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    bak_dir = _fx_backup_dir(str(install_dir))

    for label, root, max_depth in roots:
        try:
            for dp, dns, fns in os.walk(root):
                cur = Path(dp)
                if len(cur.relative_to(root).parts) > max_depth:
                    dns[:] = []
                    continue
                dns[:] = [d for d in dns if d.lower() not in SKIP_CFG_DIRS]
                for fn in fns:
                    lfn = fn.lower()
                    if lfn in SKIP_CFG_NAMES:
                        continue
                    fp = cur / fn
                    if fp.suffix.lower() not in CONFIG_EXTS:
                        continue
                    norm = os.path.normcase(os.path.normpath(str(fp)))
                    if norm in seen:
                        continue
                    seen.add(norm)
                    try:
                        st = fp.stat()
                    except OSError:
                        continue
                    if st.st_size == 0 or st.st_size > 1024 * 1024:
                        continue
                    # Prioritize true settings/config files
                    prio = 0
                    if lfn in {"engine.ini", "gameusersettings.ini", "scalability.ini", "usersettings.json", "user.settings", "config.ini", "input.ini"}:
                        prio = 100
                    elif any(w in lfn for w in ("pref", "setting", "config", "graphics", "video", "display", "option", "input", "bind")):
                        prio = 70
                    elif label != "Game Folder":
                        prio = 40
                    else:
                        prio = 10
                    if prio < 30 and lfn not in {"config.cfg", "autoexec.cfg"}:
                        continue

                    bak_name = _compact(str(fp))[-20:] + "_" + fp.name + ".orig"
                    results.append({
                        "path": str(fp),
                        "name": fn,
                        "source": label,
                        "ext": fp.suffix.lower(),
                        "size_kb": round(st.st_size / 1024, 1),
                        "mtime": st.st_mtime,
                        "priority": prio,
                        "read_only": not bool(st.st_mode & stat.S_IWUSR),
                        "has_backup": (bak_dir / bak_name).is_file(),
                    })
        except OSError:
            continue

    results.sort(key=lambda x: (x["priority"], x["mtime"]), reverse=True)
    return results[:max_files]


def scan_post_processing(game: dict[str, Any]) -> dict[str, Any]:
    """Scan all discovered config files for post-processing keys (especially Chromatic Aberration)."""
    files = discover_config_files(game)
    is_ue = "unreal" in (game.get("engine", "") or "").lower()
    ue_info = find_ue_config_info(game) if is_ue else {"found": False, "engine_ini": ""}

    effects: list[dict[str, Any]] = []
    for rule in POST_FX_RULES:
        compiled = [re.compile(rf"^(?:{p})$", re.I) for p in rule["patterns"]]
        matches: list[dict[str, Any]] = []
        for fobj in files:
            fp = Path(fobj["path"])
            try:
                text = fp.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            ext = fp.suffix.lower()
            if ext == ".json":
                for ln_idx, line in enumerate(text.splitlines(), 1):
                    # Match "name": "ChromaticAberration" ... OR "ChromaticAberration": true/0
                    m_kv = re.search(r'"([^"]+)"\s*:\s*(true|false|-?\d+(?:\.\d+)?|"[^"]*")', line, re.I)
                    if m_kv:
                        key, val = m_kv.group(1), m_kv.group(2)
                        if any(rx.match(key) for rx in compiled):
                            matches.append({
                                "file": str(fp),
                                "file_name": fp.name,
                                "line": ln_idx,
                                "key": key,
                                "value": val,
                                "is_off": _is_off_value(val),
                                "format": "json",
                            })
                    # Cyberpunk 2077 REDengine style: {"name": "ChromaticAberration", "value": true}
                    m_red = re.search(r'"name"\s*:\s*"([^"]+)"', line)
                    if m_red and any(rx.match(m_red.group(1)) for rx in compiled):
                        # look next few lines for "value"
                        all_lines = text.splitlines()
                        for j in range(ln_idx - 1, min(len(all_lines), ln_idx + 5)):
                            mv = re.search(r'"value"\s*:\s*(true|false|-?\d+(?:\.\d+)?|"[^"]*")', all_lines[j], re.I)
                            if mv:
                                matches.append({
                                    "file": str(fp),
                                    "file_name": fp.name,
                                    "line": j + 1,
                                    "key": m_red.group(1),
                                    "value": mv.group(1),
                                    "is_off": _is_off_value(mv.group(1)),
                                    "format": "red_json",
                                })
                                break
            elif ext == ".xml":
                for ln_idx, line in enumerate(text.splitlines(), 1):
                    m = re.search(r'([A-Za-z0-9_.\-]+)\s*=\s*"([^"]+)"', line)
                    if m and any(rx.match(m.group(1)) for rx in compiled):
                        matches.append({
                            "file": str(fp),
                            "file_name": fp.name,
                            "line": ln_idx,
                            "key": m.group(1),
                            "value": m.group(2),
                            "is_off": _is_off_value(m.group(2)),
                            "format": "xml",
                        })
            else:
                for ln_idx, line in enumerate(text.splitlines(), 1):
                    s = line.strip()
                    if not s or s.startswith((";", "#", "//", "[")):
                        continue
                    if "=" in s:
                        k, v = s.split("=", 1)
                        k, v = k.strip(), v.strip()
                        if any(rx.match(k) for rx in compiled):
                            matches.append({
                                "file": str(fp),
                                "file_name": fp.name,
                                "line": ln_idx,
                                "key": k,
                                "value": v,
                                "is_off": _is_off_value(v),
                                "format": "ini",
                            })

        state = "not_found"
        if matches:
            state = "off" if all(m["is_off"] for m in matches) else "on"
        effects.append({
            "id": rule["id"],
            "title": rule["title"],
            "desc": rule["desc"],
            "highlight": rule["highlight"],
            "state": state,
            "matches": matches,
            "can_inject_ue": bool(is_ue and ue_info.get("found")),
            "ue_cvars": rule["ue_cvars"],
        })

    return {
        "files": files,
        "effects": effects,
        "is_ue": is_ue,
        "ue_engine_ini": ue_info.get("engine_ini", ""),
    }


def _backup_config_once(install_dir: str, fp: Path) -> Path:
    bdir = _fx_backup_dir(install_dir)
    bdir.mkdir(parents=True, exist_ok=True)
    bak_name = _compact(str(fp))[-20:] + "_" + fp.name + ".orig"
    bak = bdir / bak_name
    if not bak.is_file() and fp.is_file():
        shutil.copy2(fp, bak)
    return bak


def apply_post_fx_changes(
    storage: Storage,
    game: dict[str, Any],
    effect_ids: list[str],
    disable: bool = True,
    inject_ue_if_missing: bool = True,
) -> dict[str, Any]:
    """Toggle one or more post-processing effects across all matched config files (plus UE Engine.ini injection!)."""
    scan = scan_post_processing(game)
    install_dir = game["install_dir"]
    by_file: dict[str, list[dict[str, Any]]] = {}
    ue_inject: dict[str, str] = {}
    changed_summary: list[dict[str, str]] = []

    target_effects = [e for e in scan["effects"] if e["id"] in effect_ids]
    for eff in target_effects:
        if eff["matches"]:
            for m in eff["matches"]:
                by_file.setdefault(m["file"], []).append({**m, "disable": disable, "effect": eff["title"]})
        elif inject_ue_if_missing and scan["is_ue"] and scan["ue_engine_ini"] and disable:
            for k, v in eff["ue_cvars"].items():
                ue_inject[k] = v
                changed_summary.append({"file": Path(scan["ue_engine_ini"]).name, "change": f"Inject {k}={v}"})

    for file_path, edits in by_file.items():
        fp = Path(file_path)
        if not fp.is_file():
            continue
        _backup_config_once(install_dir, fp)
        was_ro = not bool(os.stat(fp).st_mode & stat.S_IWUSR)
        if was_ro:
            os.chmod(fp, os.stat(fp).st_mode | stat.S_IWUSR)
        lines = fp.read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True)
        for ed in edits:
            idx = ed["line"] - 1
            if not (0 <= idx < len(lines)):
                continue
            orig_line = lines[idx]
            eol = "\r\n" if orig_line.endswith("\r\n") else ("\n" if orig_line.endswith("\n") else "")
            if ed["format"] == "ini":
                k, old_v = orig_line.split("=", 1)
                new_v = _format_off_value(old_v.strip()) if ed["disable"] else _format_on_value(old_v.strip())
                lines[idx] = f"{k}={new_v}{eol}"
                changed_summary.append({"file": fp.name, "change": f"{ed['key']}: {old_v.strip()} -> {new_v}"})
            elif ed["format"] in ("json", "red_json"):
                raw_old = ed["value"].strip('"')
                new_v = _format_off_value(raw_old) if ed["disable"] else _format_on_value(raw_old)
                if ed["value"].startswith('"'):
                    new_v = f'"{new_v}"'
                # Replace value cleanly on that line
                if ed["format"] == "red_json":
                    lines[idx] = re.sub(r'("value"\s*:\s*)' + re.escape(ed["value"]), r"\g<1>" + new_v, orig_line, count=1)
                else:
                    lines[idx] = re.sub(r'("' + re.escape(ed["key"]) + r'"\s*:\s*)' + re.escape(ed["value"]), r"\g<1>" + new_v, orig_line, count=1)
                changed_summary.append({"file": fp.name, "change": f"{ed['key']}: {ed['value']} -> {new_v}"})
            elif ed["format"] == "xml":
                new_v = _format_off_value(ed["value"]) if ed["disable"] else _format_on_value(ed["value"])
                lines[idx] = orig_line.replace(f'{ed["key"]}="{ed["value"]}"', f'{ed["key"]}="{new_v}"', 1)
                changed_summary.append({"file": fp.name, "change": f"{ed['key']}: {ed['value']} -> {new_v}"})
        fp.write_text("".join(lines), encoding="utf-8")

    # Apply UE Engine.ini injections cleanly if needed
    if ue_inject and scan["ue_engine_ini"]:
        ue_info = find_ue_config_info(game)
        merged_cvars = {**ue_info.get("current_values", {}), **ue_inject}
        apply_ue_tweaks(storage, game, merged_cvars, engine_ini_path=scan["ue_engine_ini"])

    if "chromatic_aberration" in effect_ids:
        storage.update_game(game["id"], {"flags": {"ca_disabled": disable}})

    return {"ok": True, "changes": changed_summary, "count": len(changed_summary)}


def read_raw_config(file_path: str) -> dict[str, Any]:
    fp = Path(file_path)
    if not fp.is_file():
        return {"ok": False, "error": "File not found."}
    if fp.stat().st_size > 2 * 1024 * 1024:
        return {"ok": False, "error": "File too large to edit directly (>2 MB)."}
    return {
        "ok": True,
        "path": str(fp),
        "name": fp.name,
        "content": fp.read_text(encoding="utf-8", errors="ignore"),
        "read_only": not bool(os.stat(fp).st_mode & stat.S_IWUSR),
    }


def save_raw_config(game: dict[str, Any], file_path: str, content: str) -> dict[str, Any]:
    fp = Path(file_path)
    if not fp.exists():
        return {"ok": False, "error": "Target file does not exist."}
    _backup_config_once(game["install_dir"], fp)
    if not bool(os.stat(fp).st_mode & stat.S_IWUSR):
        os.chmod(fp, os.stat(fp).st_mode | stat.S_IWUSR)
    fp.write_text(content, encoding="utf-8")
    return {"ok": True, "path": str(fp)}


def restore_config_backup(game: dict[str, Any], file_path: str) -> dict[str, Any]:
    fp = Path(file_path)
    bdir = _fx_backup_dir(game["install_dir"])
    bak_name = _compact(str(fp))[-20:] + "_" + fp.name + ".orig"
    bak = bdir / bak_name
    if not bak.is_file():
        return {"ok": False, "error": "No original backup found for this config file."}
    if fp.is_file() and not bool(os.stat(fp).st_mode & stat.S_IWUSR):
        os.chmod(fp, os.stat(fp).st_mode | stat.S_IWUSR)
    shutil.copy2(bak, fp)
    return {"ok": True, "path": str(fp)}
