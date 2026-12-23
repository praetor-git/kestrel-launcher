"""OptiScaler (including DLSS 5 / Neural Rendering forks) inspector, manifest-tracked installer, uninstaller, and INI editor."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any

from .dlss_manager import set_ini_values_preserving_comments
from .pe_info import get_pe_version
from .storage import OPTISCALER_VAULT_DIR, Storage

OPTISCALER_RELEASES_API = "https://api.github.com/repos/optiscaler/OptiScaler/releases?per_page=15"
OPTISCALER_RELEASES_CACHE = OPTISCALER_VAULT_DIR / "releases_cache.json"
_ALLOWED_RELEASE_HOSTS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")


def find_7z_exe() -> str:
    """Locate 7-Zip executable (prefers bundled tools/7z.exe for standalone installs)."""
    app_root = Path(__file__).resolve().parent.parent
    candidates = [
        str(app_root / "tools" / "7z.exe"),
        r"C:\Program Files\7-Zip\7z.exe",
        r"C:\Program Files (x86)\7-Zip\7z.exe",
    ]
    for p in candidates:
        if Path(p).is_file():
            return p
    found = shutil.which("7z") or shutil.which("7za")
    if found:
        return found
    return ""


def _list_7z_members(archive: Path) -> list[str]:
    exe = find_7z_exe()
    if not exe:
        raise RuntimeError("7-Zip (7z.exe) is required to inspect/extract .7z archives. Install 7-Zip or choose a .zip / extracted folder.")
    cflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.run(
        [exe, "l", "-slt", "-ba", str(archive)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        timeout=30,
        creationflags=cflags,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"7z exited with code {proc.returncode}")
    files: list[str] = []
    cur_path = ""
    cur_is_dir = False
    for line in proc.stdout.splitlines():
        s = line.strip()
        if not s:
            if cur_path and not cur_is_dir:
                files.append(cur_path.replace("\\", "/"))
            cur_path = ""
            cur_is_dir = False
        elif s.startswith("Path = "):
            cur_path = s[7:].strip()
        elif s.startswith("Folder = +") or s.startswith("Attributes = D"):
            cur_is_dir = True
    if cur_path and not cur_is_dir:
        files.append(cur_path.replace("\\", "/"))
    return files


def _extract_7z_archive(archive: Path, dest_dir: Path) -> None:
    exe = find_7z_exe()
    if not exe:
        raise RuntimeError("7-Zip (7z.exe) is required to extract .7z archives. Please install 7-Zip from 7-zip.org.")
    dest_dir.mkdir(parents=True, exist_ok=True)
    cflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.run(
        [exe, "x", "-y", f"-o{dest_dir}", str(archive)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        timeout=120,
        creationflags=cflags,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or f"7z extraction failed ({proc.returncode})")
    # Strip single enclosing root folder if present
    entries = list(dest_dir.iterdir())
    if len(entries) == 1 and entries[0].is_dir():
        root_sub = entries[0]
        for child in list(root_sub.iterdir()):
            target = dest_dir / child.name
            if target.exists():
                continue
            shutil.move(str(child), str(target))
        try:
            root_sub.rmdir()
        except OSError:
            pass
    # Safety check: reject any symlink/reparse or escaping path
    resolved_root = str(dest_dir.resolve())
    for dp, dns, fns in os.walk(dest_dir):
        for fn in fns:
            fp = Path(dp) / fn
            if not str(fp.resolve()).startswith(resolved_root):
                fp.unlink(missing_ok=True)

PROXY_DLL_CHOICES = [
    "dxgi.dll",
    "winmm.dll",
    "version.dll",
    "dbghelp.dll",
    "d3d12.dll",
    "wininet.dll",
    "winhttp.dll",
    "nvngx.dll",
]

CORE_WRAPPER_NAMES = {"optiscaler.dll", "nvngx.dll", "dxgi.dll", "winmm.dll", "version.dll"}


def _manifest_file(install_dir: str) -> Path:
    return Path(install_dir) / ".antigravity_backup" / "optiscaler" / "manifest.json"


def _backup_dir(install_dir: str) -> Path:
    return Path(install_dir) / ".antigravity_backup" / "optiscaler" / "replaced"


def inspect_optiscaler_source(source_path: str) -> dict[str, Any]:
    """Inspect a user-provided OptiScaler folder or .zip archive (supports DLSS 5 / DLSS-NR forks)."""
    if not source_path:
        return {"ok": False, "error": "No path provided."}
    src = Path(source_path)
    if not src.exists():
        return {"ok": False, "error": f"Path not found: {source_path}"}

    files: list[str] = []
    if src.is_file() and src.suffix.lower() == ".zip":
        try:
            with zipfile.ZipFile(src, "r") as zf:
                files = [m for m in zf.namelist() if not m.endswith("/")]
        except Exception as exc:
            return {"ok": False, "error": f"Could not read zip archive: {exc}"}
        kind = "zip"
    elif src.is_file() and src.suffix.lower() == ".7z":
        try:
            files = _list_7z_members(src)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        kind = "7z"
    elif src.is_dir():
        for dp, _dns, fns in os.walk(src):
            for fn in fns:
                files.append(str((Path(dp) / fn).relative_to(src)).replace("\\", "/"))
        kind = "folder"
    else:
        return {"ok": False, "error": "Select an OptiScaler folder, .zip, or .7z archive."}

    low_map = {Path(f).name.lower(): f for f in files}
    wrapper = ""
    for cand in ("optiscaler.dll", "nvngx.dll", "dxgi.dll", "winmm.dll"):
        if cand in low_map:
            wrapper = low_map[cand]
            break

    has_ini = "optiscaler.ini" in low_map
    has_dlss_nr = "nvngx_dlssnr.dll" in low_map or "sl.dlss_nr.dll" in low_map
    has_fakenvapi = "fakenvapi.dll" in low_map or "nvapi64.dll" in low_map
    has_dlssg_fsr3 = any("dlssg_to_fsr3" in f.lower() for f in files)
    has_streamline = any(Path(f).name.lower().startswith("sl.") and f.lower().endswith(".dll") for f in files)
    has_addons = any(f.lower().endswith(".addon64") for f in files)

    return {
        "ok": bool(wrapper or has_ini),
        "kind": kind,
        "name": src.name,
        "path": str(src),
        "file_count": len(files),
        "wrapper_file": wrapper,
        "has_ini": has_ini,
        "has_dlss_nr": has_dlss_nr,
        "has_fakenvapi": has_fakenvapi,
        "has_dlssg_fsr3": has_dlssg_fsr3,
        "has_streamline": has_streamline,
        "has_addons": has_addons,
        "sample_files": sorted(files)[:30],
        "error": "" if (wrapper or has_ini) else "Could not find OptiScaler.dll or OptiScaler.ini inside that package.",
    }


def detect_target_binary_dir(game: dict[str, Any]) -> str:
    if game.get("binary_dir") and Path(game["binary_dir"]).is_dir():
        return game["binary_dir"]
    exe = Path(game.get("exe_path", ""))
    if exe.is_file():
        return str(exe.parent)
    return game.get("install_dir", "")


def get_optiscaler_status(game: dict[str, Any]) -> dict[str, Any]:
    """Check whether OptiScaler (and DLSS 5 / Neural Rendering) is installed in this game."""
    install_dir = game.get("install_dir", "")
    target_dir = Path(detect_target_binary_dir(game))
    mf = _manifest_file(install_dir)
    manifest: dict[str, Any] = {}
    if mf.is_file():
        try:
            manifest = json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}

    ini_path = target_dir / "OptiScaler.ini"
    unmanaged_found = ini_path.is_file() and not manifest
    dlss_nr_path = target_dir / "nvngx_dlssnr.dll"

    # Existing proxy DLL conflicts
    existing_proxies = []
    for p in PROXY_DLL_CHOICES:
        fp = target_dir / p
        if fp.is_file():
            pe = get_pe_version(fp)
            existing_proxies.append({
                "name": p,
                "size_mb": round(pe["size"] / (1024 * 1024), 2),
                "product_name": pe.get("product_name", ""),
                "is_managed": str(fp).lower() in {str(Path(f["dest"])).lower() for f in manifest.get("installed_files", [])},
            })

    # Parse key INI options if present & detect DLSSNR vs DlssNr section casing
    ini_settings: dict[str, str] = {}
    ini_raw = ""
    nr_section = "DLSSNR"
    if ini_path.is_file():
        ini_raw = ini_path.read_text(encoding="utf-8", errors="ignore")
        sec = ""
        for ln in ini_raw.splitlines():
            s = ln.strip()
            if s.startswith("[") and s.endswith("]"):
                sec = s[1:-1].strip()
                if sec.lower() == "dlssnr":
                    nr_section = sec
                continue
            if s and not s.startswith((";", "#")) and "=" in s:
                k, v = s.split("=", 1)
                ini_settings[f"{sec}.{k.strip()}"] = v.strip()

    scale_overrides = {
        "global_enabled": ini_settings.get("UpscaleRatio.UpscaleRatioOverrideEnabled", "false").lower() == "true",
        "global_value": ini_settings.get("UpscaleRatio.UpscaleRatioOverrideValue", "auto"),
        "quality_enabled": ini_settings.get("QualityOverrides.QualityRatioOverrideEnabled", "false").lower() == "true",
        "drs_min_override": ini_settings.get("QualityOverrides.DrsMinOverrideEnabled", "false").lower() == "true",
        "drs_max_override": ini_settings.get("QualityOverrides.DrsMaxOverrideEnabled", "false").lower() == "true",
        "dlaa": ini_settings.get("QualityOverrides.QualityRatioDLAA", "auto"),
        "ultra_quality": ini_settings.get("QualityOverrides.QualityRatioUltraQuality", "auto"),
        "quality": ini_settings.get("QualityOverrides.QualityRatioQuality", "auto"),
        "balanced": ini_settings.get("QualityOverrides.QualityRatioBalanced", "auto"),
        "performance": ini_settings.get("QualityOverrides.QualityRatioPerformance", "auto"),
        "ultra_performance": ini_settings.get("QualityOverrides.QualityRatioUltraPerformance", "auto"),
        "output_enabled": ini_settings.get("OutputScaling.Enabled", "false").lower() == "true",
        "output_multiplier": ini_settings.get("OutputScaling.Multiplier", "1.0"),
    }

    def _gi(sec_key: str, default: str = "auto") -> str:
        val = ini_settings.get(sec_key, "").strip()
        return val if val else default

    dx12_up = _gi("Upscalers.Dx12Upscaler", "auto").lower()
    vk_up = _gi("Upscalers.VulkanUpscaler", "auto").lower()
    fsr4_update = _gi("FSR.Fsr4Update", "false").lower() == "true"
    fsr4_gpu_sup = _gi("Config.Fsr4GpuSupport", "auto").lower()
    fsr4_nonlinear = _gi("FSR4.NonLinearColorSpace", "false").lower() == "true"

    sr_override_on = _gi("DLSS.RenderPresetOverride", "false").lower() == "true"
    if scale_overrides["quality_enabled"]:
        sr_mode = "per_quality"
    elif scale_overrides["global_enabled"]:
        sr_mode = "global_scale_preset"
    elif sr_override_on:
        per_set = any(
            _gi(f"DLSS.{k}", "auto").lower() not in ("auto", "0", "")
            for k in ("RenderPresetDLAA", "RenderPresetUltraQuality", "RenderPresetQuality", "RenderPresetBalanced", "RenderPresetPerformance", "RenderPresetUltraPerformance")
        )
        sr_mode = "per_quality" if (per_set and _gi("DLSS.RenderPresetForAll", "auto").lower() in ("auto", "0")) else "preset_only"
    else:
        sr_mode = "off"

    studio_settings = {
        "sr_mode": sr_mode,
        "sr_override": sr_override_on,
        "sr_all": _gi("DLSS.RenderPresetForAll", "auto"),
        "sr_dlaa": _gi("DLSS.RenderPresetDLAA", "auto"),
        "sr_ultra_quality": _gi("DLSS.RenderPresetUltraQuality", "auto"),
        "sr_quality": _gi("DLSS.RenderPresetQuality", "auto"),
        "sr_balanced": _gi("DLSS.RenderPresetBalanced", "auto"),
        "sr_performance": _gi("DLSS.RenderPresetPerformance", "auto"),
        "sr_ultra_performance": _gi("DLSS.RenderPresetUltraPerformance", "auto"),
        "sharpness_override": _gi("Sharpness.OverrideSharpness", "false").lower() == "true",
        "sharpness": _gi("Sharpness.Sharpness", "0.3"),
        "dx12_upscaler": dx12_up,
        "vulkan_upscaler": vk_up,
        "fsr4_nvidia_enabled": (fsr4_update or fsr4_gpu_sup == "2" or dx12_up == "fsr4"),
        "fsr4_mode": "fsr4" if dx12_up == "fsr4" else "fsr31",
        "fsr4_nonlinear": fsr4_nonlinear,
        "fg_type": _gi("FrameGen.FGType", "auto").lower(),
        "fg_input": _gi("FrameGen.FGInput", "auto").lower(),
        "fg_output": _gi("FrameGen.FGOutput", "auto").lower(),
        "fg_enabled": _gi("OptiFG.Enabled", _gi("FrameGen.FGEnabled", "false")).lower() == "true",
        "fg_multiplier": _gi("FrameGen.InterpolationCount", _gi("DLSSG.InterpolationCount", "auto")).lower(),
        "fg_preset": _gi("DLSSG.RenderPreset", "auto").lower(),
        "fg_dynamic_mfg": _gi("DLSSG.DynamicMFG", "auto").lower() == "true",
        "fg_hudfix": _gi("OptiFG.HUDFix", "false").lower() == "true",
        "fg_hudfix_limit": _gi("OptiFG.HUDFixLimit", "1"),
        "fg_async": _gi("OptiFG.AllowAsync", "false").lower() == "true",
        "fg_scale_depth": _gi("OptiFG.ScaleDepth", "false").lower() == "true",
        "fg_resource_flip": _gi("OptiFG.ResourceFlip", "false").lower() == "true",
        "framerate_limit": _gi("Framerate.FramerateLimit", "auto").lower(),
        "rr_override": _gi("DLSSD.RenderPresetOverride", "false").lower() == "true",
        "rr_all": _gi("DLSSD.RenderPresetForAll", "auto"),
        "rr_dlaa": _gi("DLSSD.RenderPresetDLAA", "auto"),
        "rr_quality": _gi("DLSSD.RenderPresetQuality", "auto"),
        "rr_balanced": _gi("DLSSD.RenderPresetBalanced", "auto"),
        "rr_performance": _gi("DLSSD.RenderPresetPerformance", "auto"),
        "rr_ultra_performance": _gi("DLSSD.RenderPresetUltraPerformance", "auto"),
        "nr_enabled": _gi(f"{nr_section}.Enabled", "false").lower() == "true",
        "nr_scale": _gi(f"{nr_section}.ModelResolutionScale", "1.0"),
        "nr_interval": _gi(f"{nr_section}.IntervalPass", "1"),
        "nr_before_upscaler": _gi(f"{nr_section}.RunBeforeUpscaler", "true").lower() == "true",
        "nr_anti_ghosting": _gi(f"{nr_section}.AntiGhosting", "true").lower() == "true",
        "overlay_key": _gi("Menu.ShortcutKey", "0x2D"),
    }

    return {
        "target_dir": str(target_dir),
        "installed": bool(manifest) or unmanaged_found,
        "managed": bool(manifest),
        "manifest": manifest,
        "ini_path": str(ini_path) if ini_path.is_file() else "",
        "ini_settings": ini_settings,
        "scale_overrides": scale_overrides,
        "studio": studio_settings,
        "ini_raw": ini_raw[:60000],
        "nr_section": nr_section,
        "has_dlss_nr": dlss_nr_path.is_file(),
        "dlss_nr_version": get_pe_version(dlss_nr_path)["file_version"] if dlss_nr_path.is_file() else "",
        "existing_proxies": existing_proxies,
        "proxy_choices": PROXY_DLL_CHOICES,
    }


def _strip_common_zip_root(members: list[str]) -> str:
    tops = {m.split("/")[0] for m in members if "/" in m}
    has_root_dll = any("/" not in m and m.lower().endswith((".dll", ".ini")) for m in members)
    if len(tops) == 1 and not has_root_dll:
        return next(iter(tops)) + "/"
    return ""


def install_optiscaler(
    storage: Storage,
    game: dict[str, Any],
    source_path: str,
    proxy_dll: str = "dxgi.dll",
    dlss_nr_path: str = "",
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Install OptiScaler (+ optional DLSS 5 Neural Rendering DLL) with full manifest tracking & rollback."""
    options = options or {}
    insp = inspect_optiscaler_source(source_path)
    if not insp["ok"]:
        return {"ok": False, "error": insp.get("error", "Invalid OptiScaler package.")}

    if proxy_dll not in PROXY_DLL_CHOICES:
        proxy_dll = "dxgi.dll"

    install_dir = game["install_dir"]
    target_dir = Path(detect_target_binary_dir(game))
    target_dir.mkdir(parents=True, exist_ok=True)
    mf = _manifest_file(install_dir)
    if mf.is_file():
        return {"ok": False, "error": "OptiScaler is already installed via Kestrel. Remove it first before reinstalling."}

    bdir = _backup_dir(install_dir)
    bdir.mkdir(parents=True, exist_ok=True)
    installed_files: list[dict[str, Any]] = []
    skipped_scripts = {"setup_windows.bat", "setup_linux.sh", "setup.bat", "remove optiscaler.bat", "uninstall.bat"}

    def _stage_copy(src_file: Path, dest_rel: str) -> None:
        dest = target_dir / dest_rel
        # Never allow path traversal
        if not str(dest.resolve()).startswith(str(target_dir.resolve())):
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        backed_up = ""
        if dest.is_file():
            bak_path = bdir / dest_rel
            bak_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, bak_path)
            backed_up = str(bak_path)
        shutil.copy2(src_file, dest)
        installed_files.append({"dest": str(dest), "rel": dest_rel.replace("\\", "/"), "backed_up": backed_up})

    src = Path(source_path)
    tmp_extract: Path | None = None
    try:
        if insp["kind"] == "zip":
            tmp_extract = Path(install_dir) / ".antigravity_backup" / "_opti_tmp"
            if tmp_extract.exists():
                shutil.rmtree(tmp_extract, ignore_errors=True)
            tmp_extract.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(src, "r") as zf:
                names = [m for m in zf.namelist() if not m.endswith("/")]
                prefix = _strip_common_zip_root(names)
                for m in names:
                    rel = m[len(prefix):] if prefix and m.startswith(prefix) else m
                    if not rel or ".." in Path(rel).parts:
                        continue
                    out = tmp_extract / rel
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(m) as s, out.open("wb") as d:
                        shutil.copyfileobj(s, d)
            work_root = tmp_extract
        elif insp["kind"] == "7z":
            tmp_extract = Path(install_dir) / ".antigravity_backup" / "_opti_tmp"
            if tmp_extract.exists():
                shutil.rmtree(tmp_extract, ignore_errors=True)
            _extract_7z_archive(src, tmp_extract)
            work_root = tmp_extract
        else:
            work_root = src

        wrapper_rel_low = insp["wrapper_file"].lower()
        wrapper_name_low = Path(insp["wrapper_file"]).name.lower() if insp["wrapper_file"] else ""
        include_fakenvapi = bool(options.get("include_fakenvapi", True))

        for dp, _dns, fns in os.walk(work_root):
            for fn in fns:
                fp = Path(dp) / fn
                rel = str(fp.relative_to(work_root)).replace("\\", "/")
                lfn = fn.lower()
                # Skip interactive bat/sh scripts & docs to keep game folder clean
                if lfn in skipped_scripts or lfn.endswith((".md", ".reg")):
                    continue
                if not include_fakenvapi and lfn in {"fakenvapi.dll", "fakenvapi.ini"}:
                    continue
                # Rename the main OptiScaler wrapper to chosen proxy DLL name
                if wrapper_rel_low and (rel.lower() == wrapper_rel_low or lfn == wrapper_name_low):
                    _stage_copy(fp, proxy_dll)
                elif not wrapper_rel_low and lfn == "optiscaler.dll":
                    _stage_copy(fp, proxy_dll)
                else:
                    _stage_copy(fp, rel)

        # Optional separate DLSS 5 Neural Rendering DLL supplied by user
        dlss_nr_installed = insp["has_dlss_nr"]
        if dlss_nr_path and Path(dlss_nr_path).is_file():
            nr_src = Path(dlss_nr_path)
            _stage_copy(nr_src, nr_src.name if nr_src.name.lower().endswith(".dll") else "nvngx_dlssnr.dll")
            dlss_nr_installed = True

        # Configure OptiScaler.ini if present or generate minimal one
        ini_path = target_dir / "OptiScaler.ini"
        if not ini_path.is_file():
            ini_text = ""
            backed = ""
        else:
            ini_text = ini_path.read_text(encoding="utf-8", errors="ignore")
            backed = "existing"

        # Apply user-selected backend & DLSS 5 NR tweaks
        dx12_upscaler = str(options.get("dx12_upscaler", "auto") or "auto")
        ini_text = set_ini_values_preserving_comments(ini_text, "Upscalers", {"Dx12Upscaler": dx12_upscaler})

        if dlss_nr_installed and options.get("enable_dlss_nr", True):
            nr_sec = str(options.get("nr_section", "") or "")
            if not nr_sec:
                nr_sec = "DlssNr" if "[DlssNr]" in ini_text else "DLSSNR"
            ini_text = set_ini_values_preserving_comments(
                ini_text,
                nr_sec,
                {
                    "Enabled": "true",
                    "RunBeforeUpscaler": "true" if options.get("nr_before_upscaler", True) else "false",
                    "ModelResolutionScale": str(options.get("nr_res_scale", "1.0")),
                    "IntervalPass": str(int(options.get("nr_interval", 1) or 1)),
                    "AntiGhosting": "true" if options.get("nr_anti_ghosting", True) else "false",
                },
            )

        if options.get("spoof_dlss_inputs"):
            ini_text = set_ini_values_preserving_comments(ini_text, "Spoofing", {"Dxgi": "true"})

        overlay_key_map = {
            "insert": "0x2D",
            "home": "0x24",
            "end": "0x23",
            "pageup": "0x21",
            "f9": "0x78",
            "f10": "0x79",
            "f11": "0x7A",
        }
        ov_key = str(options.get("overlay_key", "") or "").strip().lower()
        if ov_key in overlay_key_map:
            ini_text = set_ini_values_preserving_comments(ini_text, "Menu", {"ShortcutKey": overlay_key_map[ov_key]})

        if options.get("dlss_preset_override"):
            pval = str(options.get("dlss_preset_value", "11"))
            ini_text = set_ini_values_preserving_comments(
                ini_text,
                "DLSS",
                {"RenderPresetOverride": "true", "RenderPresetForAll": pval},
            )

        if not backed:
            ini_path.write_text(ini_text, encoding="utf-8")
            installed_files.append({"dest": str(ini_path), "rel": "OptiScaler.ini", "backed_up": ""})
        else:
            ini_path.write_text(ini_text, encoding="utf-8")

        manifest = {
            "package_name": insp["name"],
            "source_path": source_path,
            "target_dir": str(target_dir),
            "proxy_dll": proxy_dll,
            "dlss_nr": dlss_nr_installed,
            "installed_at": time.time(),
            "installed_files": installed_files,
        }
        mf.parent.mkdir(parents=True, exist_ok=True)
        mf.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        storage.update_game(
            game["id"],
            {
                "optiscaler": {
                    "installed": True,
                    "proxy_dll": proxy_dll,
                    "dlss_nr": dlss_nr_installed,
                    "package_name": insp["name"],
                    "installed_at": manifest["installed_at"],
                }
            },
        )
        return {"ok": True, "file_count": len(installed_files), "proxy_dll": proxy_dll, "dlss_nr": dlss_nr_installed}
    except Exception as exc:
        return {"ok": False, "error": f"OptiScaler install failed: {exc}"}
    finally:
        if tmp_extract and tmp_extract.exists():
            shutil.rmtree(tmp_extract, ignore_errors=True)


def remove_optiscaler(storage: Storage, game: dict[str, Any]) -> dict[str, Any]:
    """Cleanly remove every file installed by Kestrel and restore any replaced originals."""
    install_dir = game["install_dir"]
    target_dir = Path(detect_target_binary_dir(game))
    mf = _manifest_file(install_dir)
    removed = 0
    restored = 0

    if mf.is_file():
        manifest = json.loads(mf.read_text(encoding="utf-8"))
        for entry in manifest.get("installed_files", []):
            dest = Path(entry["dest"])
            bak = Path(entry["backed_up"]) if entry.get("backed_up") else None
            try:
                if bak and bak.is_file():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(bak, dest)
                    bak.unlink(missing_ok=True)
                    restored += 1
                elif dest.is_file():
                    dest.unlink(missing_ok=True)
                    removed += 1
            except OSError:
                continue
        # Remove empty directories created by OptiScaler
        for entry in manifest.get("installed_files", []):
            parent = Path(entry["dest"]).parent
            while parent != target_dir and str(parent).startswith(str(target_dir)):
                try:
                    if parent.is_dir() and not any(parent.iterdir()):
                        parent.rmdir()
                except OSError:
                    break
                parent = parent.parent
        # Clean up OptiScaler.log if created at runtime
        for leftover in ("OptiScaler.log",):
            lp = target_dir / leftover
            if lp.is_file():
                try:
                    lp.unlink()
                except OSError:
                    pass
        shutil.rmtree(mf.parent, ignore_errors=True)
    else:
        # Unmanaged manual removal: only delete known OptiScaler marker files safely
        for fname in ("OptiScaler.ini", "OptiScaler.log", "OptiScaler.dll", "nvngx_dlssnr.dll"):
            fp = target_dir / fname
            if fp.is_file():
                try:
                    fp.unlink()
                    removed += 1
                except OSError:
                    pass

    storage.update_game(
        game["id"],
        {
            "optiscaler": {
                "installed": False,
                "proxy_dll": "",
                "dlss_nr": False,
                "package_name": "",
                "installed_at": 0,
            }
        },
    )
    return {"ok": True, "removed": removed, "restored": restored}


def save_optiscaler_ini(game: dict[str, Any], updates: dict[str, dict[str, str]] | None = None, raw_text: str | None = None) -> dict[str, Any]:
    target_dir = Path(detect_target_binary_dir(game))
    ini_path = target_dir / "OptiScaler.ini"
    if raw_text is not None:
        ini_path.write_text(raw_text, encoding="utf-8")
        return {"ok": True, "path": str(ini_path)}
    txt = ini_path.read_text(encoding="utf-8", errors="ignore") if ini_path.is_file() else ""
    for section, kv in (updates or {}).items():
        txt = set_ini_values_preserving_comments(txt, section, kv)
    ini_path.write_text(txt, encoding="utf-8")
    return {"ok": True, "path": str(ini_path)}


def apply_scale_overrides(game: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Write exact OptiScaler [UpscaleRatio], [QualityOverrides], and [OutputScaling] keys with 1.0 -> 1.01 DLAA fix."""
    target_dir = Path(detect_target_binary_dir(game))
    ini_path = target_dir / "OptiScaler.ini"
    if not ini_path.is_file():
        return {"ok": False, "error": "OptiScaler.ini not found. Install OptiScaler for this game first."}

    safe_dlaa = bool(payload.get("safe_dlaa", True))

    def _fix_ratio(val: Any) -> str:
        s = str(val or "auto").strip().lower()
        if s in ("", "auto"):
            return "auto"
        try:
            f = float(s)
        except ValueError:
            return "auto"
        # Known OptiScaler quirk: exact 1.0 disables upscaler in many games — use 1.01 instead!
        if safe_dlaa and 0.999 <= f <= 1.004:
            return "1.01"
        f = max(1.0, min(4.0, f))
        return f"{f:.2f}".rstrip("0").rstrip(".") if f != int(f) else f"{f:.1f}"

    global_on = bool(payload.get("global_enabled", False))
    quality_on = bool(payload.get("quality_enabled", False))
    output_on = bool(payload.get("output_enabled", False))

    try:
        out_mult = max(0.5, min(3.0, float(payload.get("output_multiplier", 1.0) or 1.0)))
    except (TypeError, ValueError):
        out_mult = 1.0

    updates: dict[str, dict[str, str]] = {
        "UpscaleRatio": {
            "UpscaleRatioOverrideEnabled": "true" if global_on else "false",
            "UpscaleRatioOverrideValue": _fix_ratio(payload.get("global_value", "auto")) if global_on else "auto",
        },
        "QualityOverrides": {
            "QualityRatioOverrideEnabled": "true" if quality_on else "false",
            "QualityRatioDLAA": _fix_ratio(payload.get("dlaa", "auto")),
            "QualityRatioUltraQuality": _fix_ratio(payload.get("ultra_quality", "auto")),
            "QualityRatioQuality": _fix_ratio(payload.get("quality", "auto")),
            "QualityRatioBalanced": _fix_ratio(payload.get("balanced", "auto")),
            "QualityRatioPerformance": _fix_ratio(payload.get("performance", "auto")),
            "QualityRatioUltraPerformance": _fix_ratio(payload.get("ultra_performance", "auto")),
        },
        "OutputScaling": {
            "Enabled": "true" if output_on else "false",
            "Multiplier": f"{out_mult:.2f}".rstrip("0").rstrip(".") if out_mult != int(out_mult) else f"{out_mult:.1f}",
        },
    }
    res = save_optiscaler_ini(game, updates=updates)
    return {**res, "applied": updates, "safe_dlaa_applied": safe_dlaa}


def apply_unified_studio(storage: Storage, game: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """Atomically write unified OptiScaler & DLSS settings: SR (model + scale per quality), RR, FG + multiplier, FSR4 for NVIDIA, DLSS 5 NR & Sharpness."""
    target_dir = Path(detect_target_binary_dir(game))
    ini_path = target_dir / "OptiScaler.ini"
    target_dir.mkdir(parents=True, exist_ok=True)

    safe_dlaa = bool(cfg.get("safe_dlaa", True))
    drs_lock = bool(cfg.get("drs_lock", True))

    def _clean_preset(v: Any) -> str:
        s = str(v if v is not None else "auto").strip().lower()
        if s in ("", "auto", "0"):
            return "auto"
        return s if s.isdigit() and 1 <= int(s) <= 15 else "auto"

    def _clean_ratio(v: Any) -> str:
        s = str(v if v is not None else "auto").strip().lower()
        if s in ("", "auto", "0"):
            return "auto"
        try:
            f = float(s)
        except ValueError:
            return "auto"
        if safe_dlaa and 0.99 <= f <= 1.005:
            return "1.01"
        f = max(1.0, min(4.0, f))
        return f"{f:.2f}".rstrip("0").rstrip(".") if f != int(f) else f"{f:.1f}"

    sr_mode = str(cfg.get("sr_mode", "off")).strip().lower()
    if sr_mode not in {"off", "preset_only", "global_scale_preset", "per_quality"}:
        sr_mode = "off"

    dlss_kv: dict[str, str] = {}
    up_ratio_kv: dict[str, str] = {}
    qual_kv: dict[str, str] = {}

    if sr_mode == "off":
        dlss_kv = {"RenderPresetOverride": "false", "RenderPresetForAll": "auto", "RenderPresetDLAA": "auto", "RenderPresetUltraQuality": "auto", "RenderPresetQuality": "auto", "RenderPresetBalanced": "auto", "RenderPresetPerformance": "auto", "RenderPresetUltraPerformance": "auto"}
        up_ratio_kv = {"UpscaleRatioOverrideEnabled": "false", "UpscaleRatioOverrideValue": "auto"}
        qual_kv = {"QualityRatioOverrideEnabled": "false", "DrsMinOverrideEnabled": "false", "DrsMaxOverrideEnabled": "false", "QualityRatioDLAA": "auto", "QualityRatioUltraQuality": "auto", "QualityRatioQuality": "auto", "QualityRatioBalanced": "auto", "QualityRatioPerformance": "auto", "QualityRatioUltraPerformance": "auto"}
    elif sr_mode == "preset_only":
        gp = _clean_preset(cfg.get("sr_all", "auto"))
        dlss_kv = {"RenderPresetOverride": "true" if gp != "auto" else "false", "RenderPresetForAll": gp, "RenderPresetDLAA": "auto", "RenderPresetUltraQuality": "auto", "RenderPresetQuality": "auto", "RenderPresetBalanced": "auto", "RenderPresetPerformance": "auto", "RenderPresetUltraPerformance": "auto"}
        up_ratio_kv = {"UpscaleRatioOverrideEnabled": "false", "UpscaleRatioOverrideValue": "auto"}
        qual_kv = {"QualityRatioOverrideEnabled": "false", "DrsMinOverrideEnabled": "false", "DrsMaxOverrideEnabled": "false"}
    elif sr_mode == "global_scale_preset":
        gp = _clean_preset(cfg.get("sr_all", "auto"))
        dlss_kv = {"RenderPresetOverride": "true" if gp != "auto" else "false", "RenderPresetForAll": gp, "RenderPresetDLAA": "auto", "RenderPresetUltraQuality": "auto", "RenderPresetQuality": "auto", "RenderPresetBalanced": "auto", "RenderPresetPerformance": "auto", "RenderPresetUltraPerformance": "auto"}
        up_ratio_kv = {"UpscaleRatioOverrideEnabled": "true", "UpscaleRatioOverrideValue": _clean_ratio(cfg.get("global_ratio", "1.5"))}
        qual_kv = {"QualityRatioOverrideEnabled": "false", "DrsMinOverrideEnabled": "true" if drs_lock else "false", "DrsMaxOverrideEnabled": "true" if drs_lock else "false"}
    else:  # per_quality: both model preset AND resolution scale per tier!
        dlss_kv = {
            "RenderPresetOverride": "true",
            "RenderPresetForAll": "auto",
            "RenderPresetDLAA": _clean_preset(cfg.get("sr_dlaa")),
            "RenderPresetUltraQuality": _clean_preset(cfg.get("sr_ultra_quality")),
            "RenderPresetQuality": _clean_preset(cfg.get("sr_quality")),
            "RenderPresetBalanced": _clean_preset(cfg.get("sr_balanced")),
            "RenderPresetPerformance": _clean_preset(cfg.get("sr_performance")),
            "RenderPresetUltraPerformance": _clean_preset(cfg.get("sr_ultra_performance")),
        }
        up_ratio_kv = {"UpscaleRatioOverrideEnabled": "false", "UpscaleRatioOverrideValue": "auto"}
        qual_kv = {
            "QualityRatioOverrideEnabled": "true",
            "DrsMinOverrideEnabled": "true" if drs_lock else "false",
            "DrsMaxOverrideEnabled": "true" if drs_lock else "false",
            "QualityRatioDLAA": _clean_ratio(cfg.get("scale_dlaa")),
            "QualityRatioUltraQuality": _clean_ratio(cfg.get("scale_ultra_quality")),
            "QualityRatioQuality": _clean_ratio(cfg.get("scale_quality")),
            "QualityRatioBalanced": _clean_ratio(cfg.get("scale_balanced")),
            "QualityRatioPerformance": _clean_ratio(cfg.get("scale_performance")),
            "QualityRatioUltraPerformance": _clean_ratio(cfg.get("scale_ultra_performance")),
        }

    # FSR 4 for NVIDIA cards
    fsr4_on = bool(cfg.get("fsr4_nvidia_enabled", False))
    fsr4_mode = str(cfg.get("fsr4_mode", "fsr31")).strip().lower()
    dx12_up = str(cfg.get("dx12_upscaler", "auto")).strip().lower()
    if fsr4_on:
        dx12_up = "fsr4" if fsr4_mode == "fsr4" else "fsr31"
    vk_up = str(cfg.get("vulkan_upscaler", "auto")).strip().lower()

    # Ray Reconstruction ([DLSSD])
    rr_on = bool(cfg.get("rr_override", False))
    dlssd_kv = {
        "RenderPresetOverride": "true" if rr_on else "false",
        "RenderPresetForAll": _clean_preset(cfg.get("rr_all")),
        "RenderPresetDLAA": _clean_preset(cfg.get("rr_dlaa")),
        "RenderPresetQuality": _clean_preset(cfg.get("rr_quality")),
        "RenderPresetBalanced": _clean_preset(cfg.get("rr_balanced")),
        "RenderPresetPerformance": _clean_preset(cfg.get("rr_performance")),
        "RenderPresetUltraPerformance": _clean_preset(cfg.get("rr_ultra_performance")),
    }

    # Frame Generation ([FrameGen] + [OptiFG] + [DLSSG])
    fg_mult = str(cfg.get("fg_multiplier", "auto")).strip().lower()
    if fg_mult not in {"auto", "1", "2", "3"}:
        fg_mult = "auto"
    fg_preset = str(cfg.get("fg_preset", "auto")).strip().lower()
    if fg_preset not in {"auto", "1", "2", "3", "4", "5", "6"}:
        fg_preset = "auto"

    fl_raw = str(cfg.get("framerate_limit", "auto")).strip().lower()
    fl_val = fl_raw if (fl_raw != "0" and fl_raw.replace(".", "", 1).isdigit()) else "auto"

    try:
        sharp_v = f"{max(0.0, min(1.0, float(cfg.get('sharpness', 0.3) or 0.3))):.2f}"
    except (TypeError, ValueError):
        sharp_v = "0.30"

    try:
        out_mult = max(0.5, min(3.0, float(cfg.get("output_multiplier", 1.0) or 1.0)))
    except (TypeError, ValueError):
        out_mult = 1.0

    # Detect existing NR section capitalization
    nr_sec = "DLSSNR"
    if ini_path.is_file():
        raw_cur = ini_path.read_text(encoding="utf-8", errors="ignore")
        if "[DlssNr]" in raw_cur:
            nr_sec = "DlssNr"

    updates: dict[str, dict[str, str]] = {
        "DLSS": dlss_kv,
        "UpscaleRatio": up_ratio_kv,
        "QualityOverrides": qual_kv,
        "OutputScaling": {
            "Enabled": "true" if cfg.get("output_enabled") else "false",
            "Multiplier": f"{out_mult:.2f}".rstrip("0").rstrip(".") if out_mult != int(out_mult) else f"{out_mult:.1f}",
        },
        "Sharpness": {
            "OverrideSharpness": "true" if cfg.get("sharpness_override") else "false",
            "Sharpness": sharp_v,
        },
        "Upscalers": {
            "Dx12Upscaler": dx12_up if dx12_up in {"auto", "dlss", "xess", "fsr31", "fsr4", "fsr22", "fsr21"} else "auto",
            "VulkanUpscaler": vk_up if vk_up in {"auto", "dlss", "xess", "fsr31", "fsr4", "fsr22", "fsr21"} else "auto",
        },
        "FSR": {
            "Fsr4Update": "true" if fsr4_on else "false",
        },
        "Config": {
            "Fsr4GpuSupport": "2" if fsr4_on else "auto",
        },
        "FSR4": {
            "NonLinearColorSpace": "true" if (fsr4_on and cfg.get("fsr4_nonlinear")) else "false",
        },
        "DLSSD": dlssd_kv,
        "FrameGen": {
            "FGType": str(cfg.get("fg_type", "auto")).lower(),
            "FGInput": str(cfg.get("fg_input", "auto")).lower(),
            "FGOutput": str(cfg.get("fg_output", "auto")).lower(),
            "InterpolationCount": fg_mult,
        },
        "OptiFG": {
            "Enabled": "true" if cfg.get("fg_enabled") else "false",
            "HUDFix": "true" if cfg.get("fg_hudfix") else "false",
            "HUDFixLimit": str(max(1, min(30, int(cfg.get("fg_hudfix_limit") or 1)))),
            "AllowAsync": "true" if cfg.get("fg_async") else "false",
            "ScaleDepth": "true" if cfg.get("fg_scale_depth") else "false",
            "ResourceFlip": "true" if cfg.get("fg_resource_flip") else "false",
        },
        "DLSSG": {
            "InterpolationCount": fg_mult,
            "RenderPreset": fg_preset,
            "DynamicMFG": "true" if cfg.get("fg_dynamic_mfg") else "false",
        },
        "Framerate": {
            "FramerateLimit": fl_val,
        },
        nr_sec: {
            "Enabled": "true" if cfg.get("nr_enabled") else "false",
            "ModelResolutionScale": str(cfg.get("nr_scale", "1.0") or "1.0"),
            "IntervalPass": str(max(1, min(4, int(cfg.get("nr_interval") or 1)))),
            "RunBeforeUpscaler": "true" if cfg.get("nr_before_upscaler", True) else "false",
            "AntiGhosting": "true" if cfg.get("nr_anti_ghosting", True) else "false",
        },
    }

    res = save_optiscaler_ini(game, updates=updates)
    if res.get("ok"):
        # Keep card badge summary accurate
        label_map = {"1": "A", "2": "B", "3": "C", "4": "D", "5": "E", "6": "F", "10": "J", "11": "K", "12": "L", "13": "M", "14": "N", "15": "O"}
        p_lbl = label_map.get(dlss_kv.get("RenderPresetForAll", ""), "")
        if not p_lbl and sr_mode == "per_quality":
            p_lbl = "Custom"
        storage.update_game(game["id"], {"dlss_info": {"preset": p_lbl}})
    return {**res, "status": get_optiscaler_status(game)}


def fetch_optiscaler_releases(force_refresh: bool = False, include_prerelease: bool = False, timeout: float = 12.0) -> dict[str, Any]:
    """Fetch official OptiScaler GitHub releases (cached for 6 hours with offline fallback)."""
    import requests
    OPTISCALER_VAULT_DIR.mkdir(parents=True, exist_ok=True)
    raw_list: list[dict[str, Any]] | None = None
    source_used = "cache"
    err_note = ""

    if not force_refresh and OPTISCALER_RELEASES_CACHE.is_file():
        try:
            if (time.time() - OPTISCALER_RELEASES_CACHE.stat().st_mtime) < 6 * 3600:
                loaded = json.loads(OPTISCALER_RELEASES_CACHE.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    raw_list = loaded
        except Exception:
            raw_list = None

    if raw_list is None:
        try:
            r = requests.get(
                OPTISCALER_RELEASES_API,
                headers={"User-Agent": "KestrelLauncher/1.0", "Accept": "application/vnd.github+json"},
                timeout=timeout,
            )
            if r.status_code == 200:
                parsed = r.json()
                if isinstance(parsed, list):
                    raw_list = parsed
                    source_used = "github"
                    OPTISCALER_RELEASES_CACHE.write_text(json.dumps(parsed), encoding="utf-8")
            else:
                err_note = f"HTTP {r.status_code}"
        except Exception as exc:
            err_note = str(exc)

    if raw_list is None and OPTISCALER_RELEASES_CACHE.is_file():
        try:
            loaded = json.loads(OPTISCALER_RELEASES_CACHE.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                raw_list = loaded
                source_used = "offline-cache"
        except Exception:
            raw_list = None

    if raw_list is None:
        return {
            "ok": False,
            "error": f"Could not reach OptiScaler releases on GitHub ({err_note or 'offline'}).",
            "releases": [],
            "has_7z": bool(find_7z_exe()),
        }

    releases: list[dict[str, Any]] = []
    for rel in raw_list:
        if not isinstance(rel, dict) or rel.get("draft"):
            continue
        is_pre = bool(rel.get("prerelease"))
        if is_pre and not include_prerelease:
            continue
        tag = str(rel.get("tag_name") or rel.get("name") or "").strip()
        if not tag:
            continue
        best_asset: dict[str, Any] | None = None
        for a in (rel.get("assets") or []):
            aname = str(a.get("name") or "")
            alow = aname.lower()
            aurl = str(a.get("browser_download_url") or "")
            if not aurl.startswith("https://"):
                continue
            if alow.endswith((".7z", ".zip")) and "source" not in alow:
                # Prefer .zip if no 7-Zip installed, otherwise prefer main Optiscaler archive
                if best_asset is None:
                    best_asset = a
                elif not find_7z_exe() and alow.endswith(".zip") and not str(best_asset.get("name", "")).lower().endswith(".zip"):
                    best_asset = a
                elif "optiscaler" in alow and "optiscaler" not in str(best_asset.get("name", "")).lower():
                    best_asset = a
        if not best_asset:
            continue
        aname = str(best_asset["name"])
        safe_tag = re.sub(r"[^0-9A-Za-z._-]+", "_", tag).strip("_") or "latest"
        local_file = OPTISCALER_VAULT_DIR / f"OptiScaler_{safe_tag}" / aname
        releases.append({
            "tag": tag,
            "name": str(rel.get("name") or tag).strip(),
            "prerelease": is_pre,
            "published_at": str(rel.get("published_at") or "")[:10],
            "html_url": str(rel.get("html_url") or ""),
            "notes": str(rel.get("body") or "").strip()[:450],
            "asset_name": aname,
            "asset_ext": Path(aname).suffix.lower(),
            "download_url": str(best_asset["browser_download_url"]),
            "size_mb": round(int(best_asset.get("size") or 0) / (1024 * 1024), 2),
            "size_bytes": int(best_asset.get("size") or 0),
            "downloaded": local_file.is_file(),
            "local_path": str(local_file) if local_file.is_file() else "",
        })

    return {
        "ok": True,
        "source": source_used,
        "has_7z": bool(find_7z_exe()),
        "latest": releases[0] if releases else None,
        "releases": releases,
    }


def download_optiscaler_release(
    storage: Storage,
    version: str,
    asset_name: str,
    download_url: str,
    expected_size: int = 0,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """Download an official OptiScaler GitHub release archive into the OptiScaler vault & register it."""
    import urllib.parse
    import requests

    url = str(download_url or "").strip()
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not any(host == h or host.endswith("." + h) for h in _ALLOWED_RELEASE_HOSTS):
        return {"ok": False, "error": "Download URL must be an official GitHub HTTPS release link."}

    safe_asset = Path(str(asset_name or "")).name
    if not safe_asset.lower().endswith((".7z", ".zip")):
        return {"ok": False, "error": "Only .7z and .zip OptiScaler release archives are supported."}
    if safe_asset.lower().endswith(".7z") and not find_7z_exe():
        return {"ok": False, "error": "7-Zip is required to install .7z archives. Please install 7-Zip from 7-zip.org and try again."}

    safe_ver = re.sub(r"[^0-9A-Za-z._-]+", "_", str(version or "latest")).strip("_") or "latest"
    dest_dir = OPTISCALER_VAULT_DIR / f"OptiScaler_{safe_ver}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_file = dest_dir / safe_asset
    tmp_file = dest_file.with_suffix(dest_file.suffix + ".kestrel_tmp")

    try:
        r = requests.get(url, headers={"User-Agent": "KestrelLauncher/1.0"}, timeout=timeout, stream=True)
        if r.status_code != 200:
            return {"ok": False, "error": f"Download failed with HTTP {r.status_code}."}
        total = 0
        with tmp_file.open("wb") as f:
            for chunk in r.iter_content(chunk_size=131072):
                if not chunk:
                    continue
                total += len(chunk)
                if total > 250 * 1024 * 1024:
                    tmp_file.unlink(missing_ok=True)
                    return {"ok": False, "error": "Release archive exceeded 250 MB safety limit."}
                f.write(chunk)
    except Exception as exc:
        tmp_file.unlink(missing_ok=True)
        return {"ok": False, "error": f"Download error: {exc}"}

    if expected_size > 0 and total < int(expected_size * 0.9):
        tmp_file.unlink(missing_ok=True)
        return {"ok": False, "error": "Downloaded archive appears incomplete."}

    os.replace(str(tmp_file), str(dest_file))
    insp = inspect_optiscaler_source(str(dest_file))
    if not insp.get("ok"):
        return {"ok": False, "error": insp.get("error", "Downloaded archive could not be verified as OptiScaler.")}

    storage.update_settings({"optiscaler_source_path": str(dest_file)})
    pkgs = [p for p in storage.get_optiscaler_packages() if str(p.get("path", "")).lower() != str(dest_file).lower()]
    pkg_entry = {
        "id": uuid.uuid4().hex[:8],
        "name": f"OptiScaler {version} ({safe_asset})",
        "path": str(dest_file),
        "has_dlss_nr": bool(insp.get("has_dlss_nr")),
        "kind": insp.get("kind", "7z"),
        "added_at": time.time(),
    }
    pkgs.insert(0, pkg_entry)
    storage.set_optiscaler_packages(pkgs)
    return {"ok": True, "path": str(dest_file), "package": pkg_entry, "inspection": insp, "size_mb": round(total / (1024 * 1024), 2)}
