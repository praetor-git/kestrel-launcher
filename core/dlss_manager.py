"""DLSS / NGX / Streamline version scanner, user DLL vault, safe swap/revert, and preset override manager."""

from __future__ import annotations

import json
import os
import re
import shutil
import time
import uuid
import winreg
import zipfile
from pathlib import Path
from typing import Any

from .pe_info import get_pe_version, short_sha256
from .storage import DLSS_VAULT_DIR, Storage

TARGET_DLL_ROLES: dict[str, dict[str, str]] = {
    "nvngx_dlss.dll": {"kind": "sr", "label": "DLSS Super Resolution"},
    "nvngx_dlssg.dll": {"kind": "fg", "label": "DLSS Frame Generation"},
    "nvngx_dlssd.dll": {"kind": "rr", "label": "DLSS Ray Reconstruction"},
    "nvngx_dlssnr.dll": {"kind": "nr", "label": "DLSS 5 Neural Rendering"},
    "sl.dlss.dll": {"kind": "sl_sr", "label": "Streamline DLSS-SR"},
    "sl.dlss_g.dll": {"kind": "sl_fg", "label": "Streamline DLSS-FG"},
    "sl.dlss_d.dll": {"kind": "sl_rr", "label": "Streamline DLSS-RR"},
    "sl.dlss_nr.dll": {"kind": "sl_nr", "label": "Streamline DLSS-NR"},
    "sl.interposer.dll": {"kind": "sl_core", "label": "Streamline Interposer"},
    "sl.reflex.dll": {"kind": "sl_reflex", "label": "Streamline Reflex"},
}

DLSS_PRESET_OPTIONS = [
    {"value": 0, "letter": "Default", "name": "Game / Driver Default", "note": "Let the game or NVIDIA driver decide."},
    {"value": 1, "letter": "A", "name": "Preset A (Legacy CNN)", "note": "Older DLSS 2/3 profile, minimal smearing on static scenes."},
    {"value": 2, "letter": "B", "name": "Preset B (Legacy CNN)", "note": "Similar to A, tuned for lower internal resolutions."},
    {"value": 3, "letter": "C", "name": "Preset C (Legacy CNN)", "note": "Favors current frame; crisp fast motion, slight shimmer."},
    {"value": 4, "letter": "D", "name": "Preset D (Legacy CNN)", "note": "Default for Quality/Balanced in DLSS 3.1-3.7."},
    {"value": 5, "letter": "E", "name": "Preset E (CNN Latest)", "note": "Most refined legacy CNN preset before transformer era."},
    {"value": 6, "letter": "F", "name": "Preset F (Ultra Perf CNN)", "note": "Legacy CNN Ultra Performance / DLAA."},
    {"value": 10, "letter": "J", "name": "Preset J (Transformer v1)", "note": "Early DLSS 4 transformer model; strong stability."},
    {"value": 11, "letter": "K", "name": "Preset K (DLSS 4 Standard)", "note": "Recommended crisp all-rounder for Quality/Balanced/DLAA & RTX 20/30."},
    {"value": 12, "letter": "L", "name": "Preset L (DLSS 4.5 Ultra Perf)", "note": "High-detail FP8 model tuned for 4K Ultra Performance (best on RTX 40/50)."},
    {"value": 13, "letter": "M", "name": "Preset M (DLSS 4.5 Perf)", "note": "FP8 transformer model tuned for Performance mode (best on RTX 40/50)."},
    {"value": 14, "letter": "N", "name": "Preset N (Experimental)", "note": "Newer SDK preset slot if supported by installed DLL."},
    {"value": 15, "letter": "O", "name": "Preset O (Experimental)", "note": "Newer SDK preset slot if supported by installed DLL."},
]


def classify_dlss_generation(dll_name: str, file_ver: str) -> str:
    low = dll_name.lower()
    if low == "nvngx_dlssnr.dll" or low == "sl.dlss_nr.dll":
        return "DLSS 5 Neural Rendering"
    if not file_ver:
        return "Unknown"
    parts = [int(x) for x in re.findall(r"\d+", file_ver)[:4]]
    if not parts:
        return file_ver
    major = parts[0]
    minor = parts[1] if len(parts) > 1 else 0
    if major >= 310:
        if minor >= 5:
            return "DLSS 4.5 / 5 Era (310.x)"
        return "DLSS 4 Transformer Era (310.x)"
    if major == 3:
        if minor >= 8:
            return "DLSS 3.8+"
        if minor >= 7:
            return "DLSS 3.7"
        if minor >= 5:
            return "DLSS 3.5"
        return f"DLSS 3.{minor}"
    if major == 2:
        return f"DLSS 2.{minor}"
    return f"v{file_ver}"


def _backup_root(install_dir: str) -> Path:
    return Path(install_dir) / ".antigravity_backup" / "dlss"


def scan_game_dlss(game: dict[str, Any]) -> dict[str, Any]:
    """Recursively scan game directory for DLSS/NGX/Streamline DLLs and active preset overrides."""
    install_dir = Path(game.get("install_dir", ""))
    if not install_dir.is_dir():
        return {"dlls": [], "presets": _read_game_presets(game), "indicator_enabled": get_dlss_indicator_status(), "preset_options": DLSS_PRESET_OPTIONS}

    found: list[dict[str, Any]] = []
    broot = _backup_root(str(install_dir))

    for dp, dns, fns in os.walk(install_dir):
        dns[:] = [d for d in dns if d != ".antigravity_backup"]
        for fn in fns:
            lfn = fn.lower()
            if lfn not in TARGET_DLL_ROLES:
                continue
            fp = Path(dp) / fn
            role = TARGET_DLL_ROLES[lfn]
            pe = get_pe_version(fp)
            rel = str(fp.relative_to(install_dir))
            bak_file = broot / rel / f"{fn}.orig"
            bak_meta = broot / rel / "meta.json"
            orig_ver = ""
            if bak_meta.is_file():
                try:
                    orig_ver = json.loads(bak_meta.read_text(encoding="utf-8")).get("original_version", "")
                except Exception:
                    pass
            found.append({
                "name": fn,
                "path": str(fp),
                "rel_path": rel,
                "kind": role["kind"],
                "label": role["label"],
                "file_version": pe["file_version"],
                "product_version": pe["product_version"],
                "generation": classify_dlss_generation(fn, pe["file_version"]),
                "size_mb": round(pe["size"] / (1024 * 1024), 2),
                "mtime": pe["mtime"],
                "sha256": short_sha256(fp),
                "has_backup": bak_file.is_file(),
                "original_version": orig_ver,
            })

    # Prioritize nvngx_dlss.dll, nvngx_dlssnr.dll, nvngx_dlssg.dll, nvngx_dlssd.dll
    order = {"sr": 0, "nr": 1, "fg": 2, "rr": 3, "sl_sr": 4, "sl_nr": 5, "sl_fg": 6, "sl_rr": 7, "sl_core": 8, "sl_reflex": 9}
    found.sort(key=lambda x: (order.get(x["kind"], 99), x["rel_path"]))

    return {
        "dlls": found,
        "presets": _read_game_presets(game),
        "indicator_enabled": get_dlss_indicator_status(),
        "preset_options": DLSS_PRESET_OPTIONS,
    }


def _find_ini_in_game(game: dict[str, Any], filename: str) -> Path | None:
    target_low = filename.lower()
    for base_key in ("binary_dir", "install_dir"):
        b = game.get(base_key, "")
        if not b:
            continue
        p = Path(b) / filename
        if p.is_file():
            return p
    install_dir = Path(game.get("install_dir", ""))
    if install_dir.is_dir():
        for dp, dns, fns in os.walk(install_dir):
            dns[:] = [d for d in dns if d != ".antigravity_backup"]
            for fn in fns:
                if fn.lower() == target_low:
                    return Path(dp) / fn
    return None


def _parse_simple_ini_section(text: str, section_name: str) -> dict[str, str]:
    in_sec = False
    out: dict[str, str] = {}
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            in_sec = s[1:-1].strip().lower() == section_name.lower()
            continue
        if in_sec and s and not s.startswith((";", "#")) and "=" in s:
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _read_game_presets(game: dict[str, Any]) -> dict[str, Any]:
    opti_ini = _find_ini_in_game(game, "OptiScaler.ini")
    nvngx_ini = _find_ini_in_game(game, "nvngx.ini")
    result: dict[str, Any] = {
        "optiscaler_ini": str(opti_ini) if opti_ini else "",
        "nvngx_ini": str(nvngx_ini) if nvngx_ini else "",
        "override_enabled": False,
        "all": 0,
        "dlaa": 0,
        "ultra_quality": 0,
        "quality": 0,
        "balanced": 0,
        "performance": 0,
        "ultra_performance": 0,
        "active_backend": "none",
    }

    def to_int(val: str) -> int:
        val = val.strip().upper()
        if val in ("", "AUTO", "DEFAULT", "0"):
            return 0
        if val.isdigit():
            return int(val)
        if len(val) == 1 and "A" <= val <= "O":
            return ord(val) - ord("A") + 1
        return 0

    if opti_ini and opti_ini.is_file():
        txt = opti_ini.read_text(encoding="utf-8", errors="ignore")
        sec = _parse_simple_ini_section(txt, "DLSS")
        result["active_backend"] = "optiscaler"
        result["override_enabled"] = sec.get("RenderPresetOverride", "false").lower() == "true"
        result["all"] = to_int(sec.get("RenderPresetForAll", "0"))
        result["dlaa"] = to_int(sec.get("RenderPresetDLAA", "0"))
        result["ultra_quality"] = to_int(sec.get("RenderPresetUltraQuality", "0"))
        result["quality"] = to_int(sec.get("RenderPresetQuality", "0"))
        result["balanced"] = to_int(sec.get("RenderPresetBalanced", "0"))
        result["performance"] = to_int(sec.get("RenderPresetPerformance", "0"))
        result["ultra_performance"] = to_int(sec.get("RenderPresetUltraPerformance", "0"))
    elif nvngx_ini and nvngx_ini.is_file():
        txt = nvngx_ini.read_text(encoding="utf-8", errors="ignore")
        sec = _parse_simple_ini_section(txt, "DLSSPresets")
        result["active_backend"] = "dlsstweaks"
        result["override_enabled"] = any(to_int(v) > 0 for v in sec.values())
        result["dlaa"] = to_int(sec.get("DLAA", "0"))
        result["ultra_quality"] = to_int(sec.get("UltraQuality", "0"))
        result["quality"] = to_int(sec.get("Quality", "0"))
        result["balanced"] = to_int(sec.get("Balanced", "0"))
        result["performance"] = to_int(sec.get("Performance", "0"))
        result["ultra_performance"] = to_int(sec.get("UltraPerformance", "0"))
    return result


def set_ini_values_preserving_comments(text: str, section: str, updates: dict[str, str]) -> str:
    """Update or insert key=value pairs inside [section] while preserving comments & unrelated lines."""
    lines = text.splitlines(keepends=True)
    if not lines and text:
        lines = [text + "\n"]
    sec_start = -1
    sec_end = len(lines)
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            if sec_start >= 0:
                sec_end = i
                break
            if s[1:-1].strip().lower() == section.lower():
                sec_start = i

    if sec_start == -1:
        # Append new section cleanly
        prefix = "\n" if lines and not lines[-1].endswith("\n") else ""
        block = [f"{prefix}\n[{section}]\n" if lines else f"[{section}]\n"]
        for k, v in updates.items():
            block.append(f"{k}={v}\n")
        return "".join(lines) + "".join(block)

    remaining = {k.lower(): (k, v) for k, v in updates.items()}
    new_lines: list[str] = []
    for i, line in enumerate(lines):
        if sec_start < i < sec_end:
            s = line.strip()
            if s and not s.startswith((";", "#")) and "=" in s:
                key_part = s.split("=", 1)[0].strip()
                lk = key_part.lower()
                if lk in remaining:
                    orig_k, new_v = remaining.pop(lk)
                    eol = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
                    new_lines.append(f"{orig_k}={new_v}{eol}")
                    continue
        if i == sec_end and remaining:
            for orig_k, new_v in remaining.values():
                new_lines.append(f"{orig_k}={new_v}\n")
            remaining.clear()
        new_lines.append(line)

    if remaining:
        if new_lines and not new_lines[-1].endswith("\n"):
            new_lines[-1] += "\n"
        for orig_k, new_v in remaining.values():
            new_lines.append(f"{orig_k}={new_v}\n")
    return "".join(new_lines)


def apply_game_presets(storage: Storage, game: dict[str, Any], cfg: dict[str, Any], target: str = "auto") -> dict[str, Any]:
    """Write DLSS Render Preset overrides into OptiScaler.ini or nvngx.ini (DLSSTweaks)."""
    opti_ini = _find_ini_in_game(game, "OptiScaler.ini")
    nvngx_ini = _find_ini_in_game(game, "nvngx.ini")

    if target == "auto":
        target = "optiscaler" if opti_ini else ("dlsstweaks" if nvngx_ini else "dlsstweaks_create")

    override_on = bool(cfg.get("override_enabled", True))
    p_all = int(cfg.get("all", 0) or 0)
    p_dlaa = int(cfg.get("dlaa", 0) or 0)
    p_uq = int(cfg.get("ultra_quality", 0) or 0)
    p_q = int(cfg.get("quality", 0) or 0)
    p_b = int(cfg.get("balanced", 0) or 0)
    p_p = int(cfg.get("performance", 0) or 0)
    p_up = int(cfg.get("ultra_performance", 0) or 0)

    def fmt_opti(v: int) -> str:
        return str(v) if 0 < v <= 15 else "auto"

    def fmt_letter(v: int) -> str:
        if 1 <= v <= 15:
            return chr(ord("A") + v - 1)
        return "Default"

    if target == "optiscaler":
        if not opti_ini:
            return {"ok": False, "error": "OptiScaler.ini not found for this game. Install OptiScaler first or choose DLSSTweaks (nvngx.ini)."}
        txt = opti_ini.read_text(encoding="utf-8", errors="ignore")
        updates = {
            "RenderPresetOverride": "true" if override_on else "false",
            "RenderPresetForAll": fmt_opti(p_all),
            "RenderPresetDLAA": fmt_opti(p_dlaa),
            "RenderPresetUltraQuality": fmt_opti(p_uq),
            "RenderPresetQuality": fmt_opti(p_q),
            "RenderPresetBalanced": fmt_opti(p_b),
            "RenderPresetPerformance": fmt_opti(p_p),
            "RenderPresetUltraPerformance": fmt_opti(p_up),
        }
        new_txt = set_ini_values_preserving_comments(txt, "DLSS", updates)
        opti_ini.write_text(new_txt, encoding="utf-8")
        dest_file = str(opti_ini)
    else:
        if not nvngx_ini:
            bin_dir = Path(game.get("binary_dir") or Path(game["exe_path"]).parent)
            nvngx_ini = bin_dir / "nvngx.ini"
        txt = nvngx_ini.read_text(encoding="utf-8", errors="ignore") if nvngx_ini.is_file() else ""
        if not override_on:
            vals = {k: "Default" for k in ("DLAA", "UltraQuality", "Quality", "Balanced", "Performance", "UltraPerformance")}
        else:
            vals = {
                "DLAA": fmt_letter(p_dlaa or p_all),
                "UltraQuality": fmt_letter(p_uq or p_all),
                "Quality": fmt_letter(p_q or p_all),
                "Balanced": fmt_letter(p_b or p_all),
                "Performance": fmt_letter(p_p or p_all),
                "UltraPerformance": fmt_letter(p_up or p_all),
            }
        new_txt = set_ini_values_preserving_comments(txt, "DLSSPresets", vals)
        nvngx_ini.write_text(new_txt, encoding="utf-8")
        dest_file = str(nvngx_ini)

    # Summary label on game record
    summary_num = p_all or p_q or p_b or p_p or p_dlaa or p_up
    preset_label = fmt_letter(summary_num) if (override_on and summary_num > 0) else ("Default" if not override_on else "Custom")
    storage.update_game(game["id"], {"dlss_info": {"preset": preset_label}})
    return {"ok": True, "file": dest_file, "preset_label": preset_label, "target": target}


def get_dlss_indicator_status() -> bool:
    if os.name != "nt":
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\NVIDIA Corporation\Global\NGXCore", 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, "ShowDLSSIndicator")
            return str(val).strip() in {"1", "1024", "0x400"}
    except OSError:
        return False


def export_dlss_indicator_reg(enable: bool, dest_path: str) -> dict[str, Any]:
    """Generate a transparent .reg file the user can inspect and double-click (never modifies HKLM silently)."""
    val = "dword:00000400" if enable else "dword:00000000"
    content = (
        "Windows Registry Editor Version 5.00\r\n\r\n"
        "[HKEY_LOCAL_MACHINE\\SOFTWARE\\NVIDIA Corporation\\Global\\NGXCore]\r\n"
        f'"ShowDLSSIndicator"={val}\r\n'
    )
    Path(dest_path).write_text(content, encoding="utf-16-le")
    return {"ok": True, "path": dest_path, "enabled": enable}


# --- DLL Vault ---
def import_dll_to_vault(storage: Storage, source_path: str) -> dict[str, Any]:
    """Import a single .dll, a folder of .dlls, or a .zip into the local DLSS DLL vault."""
    src = Path(source_path)
    if not src.exists():
        return {"ok": False, "error": "Source path does not exist."}

    items = storage.get_dlss_vault()
    existing_hashes = {i.get("sha256") for i in items}
    added: list[dict[str, Any]] = []

    def _add_file(fp: Path, display_name: str | None = None) -> None:
        name = display_name or fp.name
        lfn = name.lower()
        if not lfn.endswith(".dll"):
            return
        pe = get_pe_version(fp)
        h = short_sha256(fp, length=16)
        if not h or h in existing_hashes:
            return
        role = TARGET_DLL_ROLES.get(lfn, {"kind": "other", "label": "Custom NGX/DLSS DLL"})
        ver = pe["file_version"] or pe["product_version"] or "unknown"
        vid = uuid.uuid4().hex[:8]
        safe_ver = re.sub(r"[^0-9A-Za-z._-]", "_", ver)
        dest_dir = DLSS_VAULT_DIR / f"{Path(name).stem}_{safe_ver}_{vid}"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / name
        shutil.copy2(fp, dest)
        entry = {
            "id": vid,
            "name": name,
            "kind": role["kind"],
            "label": role["label"],
            "file_version": pe["file_version"],
            "product_version": pe["product_version"],
            "generation": classify_dlss_generation(name, pe["file_version"]),
            "size_mb": round(pe["size"] / (1024 * 1024), 2),
            "sha256": h,
            "path": str(dest),
            "imported_at": time.time(),
        }
        items.append(entry)
        added.append(entry)
        existing_hashes.add(h)

    if src.is_file() and src.suffix.lower() == ".zip":
        tmp_dir = DLSS_VAULT_DIR / f"_tmp_{uuid.uuid4().hex[:6]}"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(src, "r") as zf:
                for m in zf.namelist():
                    base = Path(m).name
                    if base.lower().endswith(".dll"):
                        out = tmp_dir / base
                        with zf.open(m) as s, out.open("wb") as d:
                            shutil.copyfileobj(s, d)
                        _add_file(out, base)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    elif src.is_dir():
        for dp, _dns, fns in os.walk(src):
            for fn in fns:
                if fn.lower() in TARGET_DLL_ROLES or "dlss" in fn.lower() or fn.lower().startswith("sl."):
                    _add_file(Path(dp) / fn)
    elif src.is_file():
        _add_file(src)

    storage.set_dlss_vault(items)
    return {"ok": True, "added": added, "total": len(items)}


def remove_from_vault(storage: Storage, vault_id: str) -> dict[str, Any]:
    items = storage.get_dlss_vault()
    target = next((i for i in items if i["id"] == vault_id), None)
    if not target:
        return {"ok": False, "error": "Vault item not found."}
    try:
        p = Path(target["path"])
        if p.parent.parent == DLSS_VAULT_DIR:
            shutil.rmtree(p.parent, ignore_errors=True)
        elif p.is_file():
            p.unlink(missing_ok=True)
    except OSError:
        pass
    items = [i for i in items if i["id"] != vault_id]
    storage.set_dlss_vault(items)
    return {"ok": True, "total": len(items)}


def replace_game_dll(storage: Storage, game: dict[str, Any], target_dll_path: str, source_dll_path: str, auto_backup: bool = True) -> dict[str, Any]:
    """Safely back up the original game DLL (when auto_backup=True) and replace it with the user-provided DLL."""
    target = Path(target_dll_path)
    source = Path(source_dll_path)
    install_dir = Path(game["install_dir"])
    if not target.is_file():
        return {"ok": False, "error": "Target DLL not found in game folder."}
    if not source.is_file():
        return {"ok": False, "error": "Source DLL not found."}

    rel = target.relative_to(install_dir)
    bak_dir = _backup_root(str(install_dir)) / rel
    bak_file = bak_dir / f"{target.name}.orig"
    bak_meta = bak_dir / "meta.json"

    # Only overwrite original backup on the first swap so Revert always goes back to stock!
    if auto_backup and not bak_file.is_file():
        bak_dir.mkdir(parents=True, exist_ok=True)
        old_pe = get_pe_version(target)
        shutil.copy2(target, bak_file)
        bak_meta.write_text(
            json.dumps({
                "original_version": old_pe["file_version"],
                "original_sha256": short_sha256(target),
                "backed_up_at": time.time(),
            }, indent=2),
            encoding="utf-8",
        )

    shutil.copy2(source, target)
    new_pe = get_pe_version(target)
    if target.name.lower() == "nvngx_dlss.dll":
        storage.update_game(game["id"], {"dlss_info": {"version": new_pe["file_version"], "product_version": new_pe["product_version"]}})
    return {"ok": True, "new_version": new_pe["file_version"], "generation": classify_dlss_generation(target.name, new_pe["file_version"])}


def revert_game_dll(storage: Storage, game: dict[str, Any], target_dll_path: str) -> dict[str, Any]:
    target = Path(target_dll_path)
    install_dir = Path(game["install_dir"])
    rel = target.relative_to(install_dir)
    bak_dir = _backup_root(str(install_dir)) / rel
    bak_file = bak_dir / f"{target.name}.orig"
    if not bak_file.is_file():
        return {"ok": False, "error": "No original backup found for this DLL."}
    shutil.copy2(bak_file, target)
    pe = get_pe_version(target)
    if target.name.lower() == "nvngx_dlss.dll":
        storage.update_game(game["id"], {"dlss_info": {"version": pe["file_version"], "product_version": pe["product_version"]}})
    return {"ok": True, "restored_version": pe["file_version"]}


# ======================================================================
# DLSS Swapper Official Manifest & MD5-Verified Direct DLL Downloader
# ======================================================================
DLSS_SWAPPER_MANIFEST_URLS = (
    "https://raw.githubusercontent.com/beeradmoore/dlss-swapper-manifest-builder/main/manifest.json",
    "https://beeradmoore.github.io/dlss-swapper/manifest.json",
)
_MANIFEST_KEY_TO_KIND = {"dlss": "sr", "dlss_g": "fg", "dlss_d": "rr"}
_KIND_TO_FILENAME = {
    "sr": "nvngx_dlss.dll",
    "fg": "nvngx_dlssg.dll",
    "rr": "nvngx_dlssd.dll",
}


def _ver_sort_key(ver: str) -> tuple[int, ...]:
    nums = [int(p) for p in re.findall(r"\d+", str(ver or ""))]
    return tuple(nums) if nums else (0,)


def _md5_bytes(data: bytes) -> str:
    import hashlib
    return hashlib.md5(data).hexdigest().upper()


def fetch_dlss_swapper_manifest(storage: Storage, force_refresh: bool = False, timeout: float = 10.0) -> dict[str, Any]:
    """Fetch official DLSS Swapper manifest JSON (6h cache + offline fallback) with local download status."""
    import requests
    DLSS_VAULT_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = DLSS_VAULT_DIR / "manifest_cache.json"
    raw_manifest = None
    source_used = "cache"
    err_note = ""

    if not force_refresh and cache_path.is_file():
        try:
            if (time.time() - cache_path.stat().st_mtime) < 6 * 3600:
                raw_manifest = json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            raw_manifest = None

    if raw_manifest is None:
        for url in DLSS_SWAPPER_MANIFEST_URLS:
            try:
                r = requests.get(url, headers={"User-Agent": "KestrelLauncher/3.0"}, timeout=timeout)
                if r.status_code == 200:
                    parsed = r.json()
                    if isinstance(parsed, dict) and any(k in parsed for k in ("dlss", "dlss_g", "dlss_d")):
                        raw_manifest = parsed
                        source_used = url
                        cache_path.write_text(json.dumps(parsed), encoding="utf-8")
                        break
                err_note = f"HTTP {r.status_code}"
            except Exception as exc:
                err_note = str(exc)

    if raw_manifest is None and cache_path.is_file():
        try:
            raw_manifest = json.loads(cache_path.read_text(encoding="utf-8"))
            source_used = "offline-cache"
        except Exception:
            raw_manifest = None

    if not raw_manifest:
        return {
            "ok": False,
            "error": f"Could not reach DLSS Swapper manifest ({err_note or 'offline'}).",
            "items": {"sr": [], "fg": [], "rr": []},
        }

    # Index already-vaulted DLLs by (kind, version)
    vault_items = storage.get_dlss_vault()
    vault_by_key: dict[tuple[str, str], str] = {}
    for v in vault_items:
        if Path(v.get("path", "")).is_file():
            vk = str(v.get("kind", "")).lower()
            vv = str(v.get("file_version") or "").strip()
            vault_by_key[(vk, vv)] = v["path"]
            if v.get("swapper_key"):
                vault_by_key[(vk, str(v["swapper_key"]))] = v["path"]

    parsed_items: dict[str, list[dict[str, Any]]] = {"sr": [], "fg": [], "rr": []}
    for mkey, kind in _MANIFEST_KEY_TO_KIND.items():
        for it in (raw_manifest.get(mkey) or []):
            if not isinstance(it, dict):
                continue
            ver = str(it.get("version") or "").strip()
            dl_url = str(it.get("download_url") or "").strip()
            if not ver or not dl_url.startswith("https://"):
                continue
            is_dev = bool(it.get("is_dev_file"))
            folder_key = f"{ver}_dev" if is_dev else ver
            local_path = vault_by_key.get((kind, folder_key)) or ("" if is_dev else vault_by_key.get((kind, ver), ""))
            parsed_items[kind].append({
                "kind": kind,
                "version": ver,
                "folder_key": folder_key,
                "additional_label": str(it.get("additional_label") or "").strip(),
                "is_dev_file": is_dev,
                "is_signature_valid": bool(it.get("is_signature_valid", True)),
                "file_size_mb": round(int(it.get("file_size") or 0) / (1024 * 1024), 2),
                "zip_size_mb": round(int(it.get("zip_file_size") or 0) / (1024 * 1024), 2),
                "md5_hash": str(it.get("md5_hash") or "").upper(),
                "zip_md5_hash": str(it.get("zip_md5_hash") or "").upper(),
                "download_url": dl_url,
                "signed_datetime": str(it.get("signed_datetime") or ""),
                "downloaded": bool(local_path),
                "local_path": local_path,
            })
        parsed_items[kind].sort(key=lambda x: (_ver_sort_key(x["version"]), not x["is_dev_file"]), reverse=True)

    return {
        "ok": True,
        "source": source_used,
        "counts": {k: len(v) for k, v in parsed_items.items()},
        "items": parsed_items,
    }


def download_dlss_swapper_dll(
    storage: Storage,
    kind: str,
    version: str,
    download_url: str,
    expected_zip_md5: str = "",
    expected_dll_md5: str = "",
    is_dev: bool = False,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Download an official DLSS Swapper zip archive, verify MD5 checksums, extract into vault & register."""
    import io
    import requests
    if kind not in _KIND_TO_FILENAME:
        return {"ok": False, "error": f"Unsupported DLL category: {kind}"}
    url = str(download_url or "").strip()
    if not url.startswith("https://"):
        return {"ok": False, "error": "Download URL must use https://."}

    safe_ver = re.sub(r"[^0-9A-Za-z._-]+", "_", str(version or "unknown")).strip("_") or "unknown"
    folder_key = f"{safe_ver}_dev" if is_dev else safe_ver
    target_filename = _KIND_TO_FILENAME[kind]
    dest_dir = DLSS_VAULT_DIR / f"swapper_{kind}_{folder_key}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_dll = dest_dir / target_filename

    try:
        r = requests.get(url, headers={"User-Agent": "KestrelLauncher/3.0"}, timeout=timeout, stream=True)
        if r.status_code != 200:
            return {"ok": False, "error": f"Download failed with HTTP {r.status_code}."}
        chunks: list[bytes] = []
        total = 0
        for ch in r.iter_content(chunk_size=131072):
            total += len(ch)
            if total > 220 * 1024 * 1024:
                return {"ok": False, "error": "Archive exceeded 220 MB safety limit."}
            chunks.append(ch)
        raw_zip = b"".join(chunks)
    except Exception as exc:
        return {"ok": False, "error": f"Download error: {exc}"}

    if expected_zip_md5.strip() and _md5_bytes(raw_zip) != expected_zip_md5.strip().upper():
        return {"ok": False, "error": "ZIP MD5 checksum mismatch — download aborted."}

    try:
        with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
            dll_members = [n for n in zf.namelist() if not n.endswith("/") and n.lower().endswith(".dll") and ".." not in Path(n).parts]
            if not dll_members:
                return {"ok": False, "error": "Archive did not contain a .dll file."}
            chosen = next((n for n in dll_members if Path(n).name.lower() == target_filename.lower()), dll_members[0])
            dll_bytes = zf.read(chosen)
    except Exception as exc:
        return {"ok": False, "error": f"Could not extract archive: {exc}"}

    got_md5 = _md5_bytes(dll_bytes)
    if expected_dll_md5.strip() and got_md5 != expected_dll_md5.strip().upper():
        return {"ok": False, "error": "DLL MD5 checksum mismatch — extraction aborted."}

    tmp = dest_dll.with_suffix(".dll.kestrel_tmp")
    tmp.write_bytes(dll_bytes)
    os.replace(str(tmp), str(dest_dll))

    pe = get_pe_version(dest_dll)
    ver_final = pe["file_version"] or version
    role = TARGET_DLL_ROLES.get(target_filename.lower(), {"kind": kind, "label": target_filename})
    entry = {
        "id": uuid.uuid4().hex[:10],
        "name": target_filename,
        "path": str(dest_dll),
        "kind": kind,
        "label": role["label"],
        "file_version": ver_final,
        "product_version": pe["product_version"],
        "generation": classify_dlss_generation(target_filename, ver_final),
        "size_mb": round(len(dll_bytes) / (1024 * 1024), 2),
        "sha256": short_sha256(dest_dll),
        "md5": got_md5,
        "verified": bool(expected_dll_md5 or expected_zip_md5),
        "is_dev": bool(is_dev),
        "swapper_key": folder_key,
        "added_at": time.time(),
    }

    vault = [v for v in storage.get_dlss_vault() if str(v.get("path", "")).lower() != str(dest_dll).lower()]
    vault.insert(0, entry)
    storage.set_dlss_vault(vault)
    return {"ok": True, "entry": entry, "path": str(dest_dll), "version": ver_final, "verified": entry["verified"]}
