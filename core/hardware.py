"""Fast cached hardware detection for Ultra+ Unreal Engine presets, detailed specs, and performance estimation."""

from __future__ import annotations

import ctypes
import json
import os
import platform
import subprocess
import threading
import winreg
from typing import Any

import psutil

_cache_lock = threading.Lock()
_cached_info: dict[str, Any] | None = None


def _read_reg_str(root: int, subkey: str, value_name: str) -> str:
    try:
        with winreg.OpenKey(root, subkey, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, value_name)
            if isinstance(val, bytes):
                val = val.decode("utf-16-le", errors="ignore").rstrip("\x00")
            return str(val).strip() if val is not None else ""
    except OSError:
        return ""


def _detect_gpu_windows() -> dict[str, Any]:
    """Read GPU name, vendor, driver info, and accurate VRAM (>4GB via qwMemorySize)."""
    best_name = ""
    best_vram_mb = 0
    best_driver_ver = ""
    best_driver_date = ""
    all_gpus: list[dict[str, Any]] = []

    try:
        class_key_path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, class_key_path, 0, winreg.KEY_READ) as ck:
            i = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(ck, i)
                    i += 1
                except OSError:
                    break
                if not sub_name.isdigit():
                    continue
                try:
                    with winreg.OpenKey(ck, sub_name, 0, winreg.KEY_READ) as sk:
                        desc = ""
                        for field in ("DriverDesc", "HardwareInformation.AdapterString"):
                            try:
                                val, _ = winreg.QueryValueEx(sk, field)
                                if isinstance(val, bytes):
                                    val = val.decode("utf-16-le", errors="ignore").rstrip("\x00")
                                if val:
                                    desc = str(val).strip()
                                    break
                            except OSError:
                                pass
                        if not desc:
                            continue
                        low = desc.lower()
                        if any(skip in low for skip in ("microsoft basic", "virtual", "citrix", "parsec", "meta", "iddsample")):
                            continue
                        vram_bytes = 0
                        for vfield in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                            try:
                                val, _ = winreg.QueryValueEx(sk, vfield)
                                if isinstance(val, bytes):
                                    vram_bytes = int.from_bytes(val[:8].ljust(8, b"\x00"), "little", signed=False)
                                elif isinstance(val, int) and val > 0:
                                    vram_bytes = val
                                if vram_bytes > 0:
                                    break
                            except OSError:
                                pass
                        drv_ver = ""
                        drv_date = ""
                        try:
                            drv_ver = str(winreg.QueryValueEx(sk, "DriverVersion")[0] or "").strip()
                        except OSError:
                            pass
                        try:
                            drv_date = str(winreg.QueryValueEx(sk, "DriverDate")[0] or "").strip()
                        except OSError:
                            pass

                        vram_mb = int(vram_bytes // (1024 * 1024)) if vram_bytes > 1024 * 1024 else 0
                        all_gpus.append({
                            "name": desc,
                            "vram_gb": round(vram_mb / 1024, 1) if vram_mb else 0,
                            "driver_version": drv_ver,
                            "driver_date": drv_date,
                        })
                        if vram_mb > best_vram_mb or (vram_mb == best_vram_mb and not best_name):
                            best_name = desc
                            best_vram_mb = vram_mb
                            best_driver_ver = drv_ver
                            best_driver_date = drv_date
                except OSError:
                    continue
    except OSError:
        pass

    # Fallback: PowerShell CIM if registry yielded no name
    if not best_name:
        try:
            creation = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            out = subprocess.check_output(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion | ConvertTo-Json -Compress",
                ],
                text=True,
                timeout=4,
                creationflags=creation,
            )
            data = json.loads(out.strip()) if out.strip() else []
            if isinstance(data, dict):
                data = [data]
            for item in data:
                name = str(item.get("Name") or "")
                ram = int(item.get("AdapterRAM") or 0) // (1024 * 1024)
                if name and ram >= best_vram_mb:
                    best_name = name
                    best_vram_mb = ram
                    best_driver_ver = str(item.get("DriverVersion") or "")
        except Exception:
            pass

    low = best_name.lower()
    best_vendor = "Unknown"
    if "nvidia" in low or "geforce" in low or "rtx" in low or "gtx" in low:
        best_vendor = "NVIDIA"
    elif "amd" in low or "radeon" in low:
        best_vendor = "AMD"
    elif "intel" in low or "arc" in low:
        best_vendor = "Intel"

    rtx_gen = ""
    if "rtx 50" in low:
        rtx_gen = "Blackwell (RTX 50)"
    elif "rtx 40" in low:
        rtx_gen = "Ada Lovelace (RTX 40)"
    elif "rtx 30" in low:
        rtx_gen = "Ampere (RTX 30)"
    elif "rtx 20" in low:
        rtx_gen = "Turing (RTX 20)"
    elif "rx 90" in low:
        rtx_gen = "RDNA 4"
    elif "rx 7" in low:
        rtx_gen = "RDNA 3"
    elif "rx 6" in low:
        rtx_gen = "RDNA 2"
    elif "arc b" in low:
        rtx_gen = "Battlemage"
    elif "arc a" in low:
        rtx_gen = "Alchemist"

    # Deduplicate GPU list
    seen_g: set[str] = set()
    uniq_gpus: list[dict[str, Any]] = []
    for g in all_gpus:
        k = f"{g['name'].lower()}|{g['vram_gb']}"
        if k not in seen_g:
            seen_g.add(k)
            uniq_gpus.append(g)

    return {
        "name": best_name or "Unknown GPU",
        "vendor": best_vendor,
        "vram_mb": best_vram_mb,
        "vram_gb": round(best_vram_mb / 1024, 1) if best_vram_mb else 0,
        "driver_version": best_driver_ver,
        "driver_date": best_driver_date,
        "rtx_gen": rtx_gen,
        "supports_native_fp8": "RTX 50" in rtx_gen or "RTX 40" in rtx_gen,
        "all_gpus": uniq_gpus,
    }


def _detect_display_windows() -> dict[str, Any]:
    """Detect primary resolution, refresh rate, and monitor count via Win32 ctypes (instant)."""
    if os.name != "nt":
        return {"width": 0, "height": 0, "resolution": "", "refresh_hz": 0, "monitors": 1}
    try:
        user32 = ctypes.windll.user32
        monitors = int(user32.GetSystemMetrics(80) or 1)  # SM_CMONITORS

        class DEVMODEW(ctypes.Structure):
            _fields_ = [
                ("dmDeviceName", ctypes.c_wchar * 32),
                ("dmSpecVersion", ctypes.c_uint16),
                ("dmDriverVersion", ctypes.c_uint16),
                ("dmSize", ctypes.c_uint16),
                ("dmDriverExtra", ctypes.c_uint16),
                ("dmFields", ctypes.c_uint32),
                ("dmPositionX", ctypes.c_int32),
                ("dmPositionY", ctypes.c_int32),
                ("dmDisplayOrientation", ctypes.c_uint32),
                ("dmDisplayFixedOutput", ctypes.c_uint32),
                ("dmColor", ctypes.c_int16),
                ("dmDuplex", ctypes.c_int16),
                ("dmYResolution", ctypes.c_int16),
                ("dmTTOption", ctypes.c_int16),
                ("dmCollate", ctypes.c_int16),
                ("dmFormName", ctypes.c_wchar * 32),
                ("dmLogPixels", ctypes.c_uint16),
                ("dmBitsPerPel", ctypes.c_uint32),
                ("dmPelsWidth", ctypes.c_uint32),
                ("dmPelsHeight", ctypes.c_uint32),
                ("dmDisplayFlags", ctypes.c_uint32),
                ("dmDisplayFrequency", ctypes.c_uint32),
                ("dmICMMethod", ctypes.c_uint32),
                ("dmICMIntent", ctypes.c_uint32),
                ("dmMediaType", ctypes.c_uint32),
                ("dmDitherType", ctypes.c_uint32),
                ("dmReserved1", ctypes.c_uint32),
                ("dmReserved2", ctypes.c_uint32),
                ("dmPanningWidth", ctypes.c_uint32),
                ("dmPanningHeight", ctypes.c_uint32),
            ]

        dm = DEVMODEW()
        dm.dmSize = ctypes.sizeof(DEVMODEW)
        ENUM_CURRENT_SETTINGS = -1
        if user32.EnumDisplaySettingsW(None, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
            w = int(dm.dmPelsWidth)
            h = int(dm.dmPelsHeight)
            hz = int(dm.dmDisplayFrequency)
            return {
                "width": w,
                "height": h,
                "resolution": f"{w}×{h}" if w and h else "",
                "refresh_hz": hz if hz > 1 else 0,
                "monitors": max(1, monitors),
            }
    except Exception:
        pass
    return {"width": 0, "height": 0, "resolution": "", "refresh_hz": 0, "monitors": 1}


def _detect_cpu_name() -> str:
    if os.name == "nt":
        name = _read_reg_str(
            winreg.HKEY_LOCAL_MACHINE,
            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            "ProcessorNameString",
        )
        if name:
            return name
    return platform.processor() or "Unknown CPU"


def _detect_cpu_max_ghz() -> float:
    try:
        freq = psutil.cpu_freq()
        if freq and (freq.max or freq.current):
            mhz = freq.max if freq.max and freq.max > 0 else freq.current
            if mhz:
                return round(float(mhz) / 1000.0, 2)
    except Exception:
        pass
    if os.name == "nt":
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
                0,
                winreg.KEY_READ,
            ) as k:
                val, _ = winreg.QueryValueEx(k, "~MHz")
                if val:
                    return round(float(val) / 1000.0, 2)
        except OSError:
            pass
    return 0.0


def _detect_os_friendly() -> str:
    if os.name != "nt":
        return platform.platform()
    key = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    prod = _read_reg_str(winreg.HKEY_LOCAL_MACHINE, key, "ProductName")
    disp_ver = _read_reg_str(winreg.HKEY_LOCAL_MACHINE, key, "DisplayVersion")
    build_str = _read_reg_str(winreg.HKEY_LOCAL_MACHINE, key, "CurrentBuildNumber") or _read_reg_str(winreg.HKEY_LOCAL_MACHINE, key, "CurrentBuild")
    ubr = ""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_READ) as k:
            ubr_val, _ = winreg.QueryValueEx(k, "UBR")
            ubr = f".{ubr_val}"
    except OSError:
        pass
    try:
        build = int(build_str)
    except ValueError:
        build = 0
    if build >= 22000:
        edition = prod.replace("Windows 10", "Windows 11") if prod else "Windows 11"
    else:
        edition = prod or f"Windows {platform.release()}"
    parts = [edition]
    if disp_ver:
        parts.append(disp_ver)
    if build:
        parts.append(f"(Build {build}{ubr})")
    return " ".join(parts)


def _detect_drives() -> list[dict[str, Any]]:
    drives: list[dict[str, Any]] = []
    seen: set[str] = set()
    try:
        for p in psutil.disk_partitions(all=False):
            mp = p.mountpoint
            if not mp or mp in seen:
                continue
            if os.name == "nt" and "cdrom" in (p.opts or "").lower():
                continue
            try:
                u = psutil.disk_usage(mp)
                if u.total < 1024 ** 3:
                    continue
                seen.add(mp)
                drives.append({
                    "mount": mp,
                    "fstype": p.fstype or "",
                    "free_gb": round(u.free / (1024 ** 3), 1),
                    "total_gb": round(u.total / (1024 ** 3), 1),
                    "used_pct": round(float(u.percent), 1),
                })
            except OSError:
                continue
    except Exception:
        pass
    return drives


def recommend_ue_tier(gpu_info: dict[str, Any], ram_gb: float) -> dict[str, Any]:
    vram = gpu_info.get("vram_gb", 0) or 0
    if vram >= 15.5:
        tier = "ultra_plus"
        label = "Ultra+ Cinematic"
        pool_mb = min(10240, max(6144, int(vram * 1024 * 0.55)))
    elif vram >= 11.5:
        tier = "ultra"
        label = "Ultra"
        pool_mb = min(7168, max(4096, int(vram * 1024 * 0.58)))
    elif vram >= 7.5:
        tier = "balanced"
        label = "Balanced"
        pool_mb = min(4608, max(3072, int(vram * 1024 * 0.55)))
    elif vram >= 5.5:
        tier = "performance"
        label = "Performance"
        pool_mb = 2560
    else:
        tier = "handheld"
        label = "Low VRAM / Handheld"
        pool_mb = 1536
    if ram_gb and ram_gb < 12:
        pool_mb = min(pool_mb, 2048)
    return {
        "tier": tier,
        "label": label,
        "recommended_pool_mb": (pool_mb // 256) * 256,
        "reason": f"Matched to {vram:.1f} GB VRAM & {ram_gb:.0f} GB RAM" if vram else f"Fallback for {ram_gb:.0f} GB RAM",
    }


def get_hardware_info(force_refresh: bool = False) -> dict[str, Any]:
    global _cached_info
    with _cache_lock:
        if _cached_info is not None and not force_refresh:
            return _cached_info
        gpu = (
            _detect_gpu_windows()
            if os.name == "nt"
            else {"name": "Unknown", "vendor": "Unknown", "vram_mb": 0, "vram_gb": 0, "driver_version": "", "driver_date": "", "rtx_gen": "", "supports_native_fp8": False, "all_gpus": []}
        )
        vm = psutil.virtual_memory()
        ram_gb = round(vm.total / (1024 ** 3), 1)
        ram_avail_gb = round(vm.available / (1024 ** 3), 1)
        drives = _detect_drives()
        sys_drive = next((d for d in drives if d["mount"].upper().startswith("C:")), drives[0] if drives else None)
        info = {
            "gpu": gpu,
            "display": _detect_display_windows(),
            "cpu": _detect_cpu_name(),
            "cpu_cores": psutil.cpu_count(logical=False) or 1,
            "cpu_threads": psutil.cpu_count(logical=True) or 1,
            "cpu_max_ghz": _detect_cpu_max_ghz(),
            "ram_gb": ram_gb,
            "ram_available_gb": ram_avail_gb,
            "ram_used_pct": round(float(vm.percent), 1),
            "drives": drives,
            "system_drive_free_gb": sys_drive["free_gb"] if sys_drive else 0,
            "system_drive_total_gb": sys_drive["total_gb"] if sys_drive else 0,
            "arch": platform.machine() or "AMD64",
            "os": _detect_os_friendly(),
            "recommendation": recommend_ue_tier(gpu, ram_gb),
        }
        _cached_info = info
        return info
