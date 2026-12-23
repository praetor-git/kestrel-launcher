"""Fast cached hardware detection for Ultra+ Unreal Engine preset recommendations."""

from __future__ import annotations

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


def _detect_gpu_windows() -> dict[str, Any]:
    """Read GPU name and accurate VRAM (supporting >4GB GPUs via registry qwMemorySize)."""
    best_name = ""
    best_vram_mb = 0
    best_vendor = "Unknown"

    # Method 1: Display adapter class registry (instant, supports 64-bit qwMemorySize for >4GB GPUs!)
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
                        if any(skip in low for skip in ("microsoft basic", "virtual", "citrix", "parsec", "meta")):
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
                        vram_mb = int(vram_bytes // (1024 * 1024)) if vram_bytes > 1024 * 1024 else 0
                        if vram_mb > best_vram_mb or (vram_mb == best_vram_mb and not best_name):
                            best_name = desc
                            best_vram_mb = vram_mb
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
                    "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM | ConvertTo-Json -Compress",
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
        except Exception:
            pass

    low = best_name.lower()
    if "nvidia" in low or "geforce" in low or "rtx" in low or "gtx" in low:
        best_vendor = "NVIDIA"
    elif "amd" in low or "radeon" in low:
        best_vendor = "AMD"
    elif "intel" in low or "arc" in low:
        best_vendor = "Intel"

    # Detect RTX tier hints (for DLSS 4.5 FP8 / DLSS 5 NR guidance)
    rtx_gen = ""
    if "rtx 50" in low:
        rtx_gen = "Blackwell (RTX 50)"
    elif "rtx 40" in low:
        rtx_gen = "Ada Lovelace (RTX 40)"
    elif "rtx 30" in low:
        rtx_gen = "Ampere (RTX 30)"
    elif "rtx 20" in low:
        rtx_gen = "Turing (RTX 20)"

    return {
        "name": best_name or "Unknown GPU",
        "vendor": best_vendor,
        "vram_mb": best_vram_mb,
        "vram_gb": round(best_vram_mb / 1024, 1) if best_vram_mb else 0,
        "rtx_gen": rtx_gen,
        "supports_native_fp8": "RTX 50" in rtx_gen or "RTX 40" in rtx_gen,
    }


def _detect_cpu_name() -> str:
    if os.name == "nt":
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
                0,
                winreg.KEY_READ,
            ) as k:
                val, _ = winreg.QueryValueEx(k, "ProcessorNameString")
                if val:
                    return str(val).strip()
        except OSError:
            pass
    return platform.processor() or "Unknown CPU"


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
    # Never blow past RAM headroom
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
        gpu = _detect_gpu_windows() if os.name == "nt" else {"name": "Unknown", "vendor": "Unknown", "vram_mb": 0, "vram_gb": 0, "rtx_gen": "", "supports_native_fp8": False}
        vm = psutil.virtual_memory()
        ram_gb = round(vm.total / (1024 ** 3), 1)
        info = {
            "gpu": gpu,
            "cpu": _detect_cpu_name(),
            "cpu_cores": psutil.cpu_count(logical=False) or 1,
            "cpu_threads": psutil.cpu_count(logical=True) or 1,
            "ram_gb": ram_gb,
            "os": f"Windows {platform.release()} ({platform.version()})" if os.name == "nt" else platform.platform(),
            "recommendation": recommend_ue_tier(gpu, ram_gb),
        }
        _cached_info = info
        return info
