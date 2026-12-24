"""Relative hardware rating (online GPU spec lookup + baseline index) and game performance estimator."""

from __future__ import annotations

import html
import json
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from .storage import APP_VERSION, DATA_DIR

_HW_CACHE_FILE = DATA_DIR / "hw_ref_cache.json"
_PERF_CACHE_FILE = DATA_DIR / "perf_cache.json"
_CACHE_TTL_SEC = 7 * 24 * 3600

_HEADERS = {"User-Agent": f"KestrelLauncher/{APP_VERSION} (+https://github.com/praetor-git/kestrel-launcher)"}

# RightNowAI open GPU database (raw JSON on GitHub — specs, FP32 TFLOPS, bandwidth, cores, release year)
_ONLINE_GPU_URLS = {
    "NVIDIA": "https://raw.githubusercontent.com/RightNowAI/gpu-database/main/data/nvidia/all.json",
    "AMD": "https://raw.githubusercontent.com/RightNowAI/gpu-database/main/data/amd/all.json",
    "Intel": "https://raw.githubusercontent.com/RightNowAI/gpu-database/main/data/intel/all.json",
}

# Baseline 100 = mainstream 1080p gaming GPU (RTX 3060 12GB / RX 6600 XT / Ryzen 5 5600 / 16GB RAM).
# Values are APPROXIMATE relative rasterization gaming indices for comparison only.
_GPU_REL_INDEX: list[tuple[str, float]] = [
    # NVIDIA RTX 50
    ("rtx 5090", 355), ("rtx 5080", 265), ("rtx 5070 ti", 225), ("rtx 5070", 190),
    ("rtx 5060 ti", 150), ("rtx 5060", 130),
    # NVIDIA RTX 40
    ("rtx 4090", 300), ("rtx 4080 super", 232), ("rtx 4080", 226),
    ("rtx 4070 ti super", 200), ("rtx 4070 ti", 188), ("rtx 4070 super", 174), ("rtx 4070", 152),
    ("rtx 4060 ti", 122), ("rtx 4060 laptop", 96), ("rtx 4060", 104),
    ("rtx 4050 laptop", 72), ("rtx 4050", 78),
    # NVIDIA RTX 30
    ("rtx 3090 ti", 196), ("rtx 3090", 184), ("rtx 3080 ti", 180), ("rtx 3080", 164),
    ("rtx 3070 ti", 138), ("rtx 3070 laptop", 106), ("rtx 3070", 130),
    ("rtx 3060 ti", 114), ("rtx 3060 laptop", 84), ("rtx 3060", 100),
    ("rtx 3050 ti", 64), ("rtx 3050", 60),
    # NVIDIA RTX 20 / GTX 16 / GTX 10
    ("rtx 2080 ti", 134), ("rtx 2080 super", 114), ("rtx 2080", 108),
    ("rtx 2070 super", 102), ("rtx 2070", 92), ("rtx 2060 super", 86), ("rtx 2060", 76),
    ("gtx 1660 ti", 66), ("gtx 1660 super", 65), ("gtx 1660", 58), ("gtx 1650 super", 52), ("gtx 1650", 38),
    ("gtx 1080 ti", 94), ("gtx 1080", 74), ("gtx 1070 ti", 68), ("gtx 1070", 62),
    ("gtx 1060", 44), ("gtx 1050 ti", 26), ("gtx 1050", 20), ("gtx 980 ti", 54), ("gtx 970", 36), ("gtx 960", 24),
    # AMD RX 9000 / 7000 / 6000 / 5000 / Vega / 500
    ("rx 9070 xt", 220), ("rx 9070", 190), ("rx 9060 xt", 142),
    ("rx 7900 xtx", 232), ("rx 7900 xt", 198), ("rx 7900 gre", 172),
    ("rx 7800 xt", 156), ("rx 7700 xt", 136), ("rx 7600 xt", 102), ("rx 7600", 94),
    ("rx 6950 xt", 176), ("rx 6900 xt", 162), ("rx 6800 xt", 150), ("rx 6800", 130),
    ("rx 6750 xt", 118), ("rx 6700 xt", 112), ("rx 6700", 98),
    ("rx 6650 xt", 100), ("rx 6600 xt", 96), ("rx 6600", 84), ("rx 6500 xt", 46), ("rx 6400", 34),
    ("rx 5700 xt", 84), ("rx 5700", 76), ("rx 5600 xt", 68), ("rx 5500 xt", 48),
    ("rx 590", 42), ("rx 580", 38), ("rx 570", 32), ("rx 480", 34), ("rx 470", 28),
    ("vega 64", 60), ("vega 56", 54),
    ("radeon 780m", 30), ("radeon 680m", 24),
    # Intel Arc
    ("arc b580", 112), ("arc b570", 96),
    ("arc a770", 92), ("arc a750", 84), ("arc a580", 66), ("arc a380", 28),
    # Integrated fallbacks
    ("iris xe", 14), ("uhd graphics", 8), ("vega 8", 14), ("vega 7", 12), ("radeon graphics", 14),
]

_CPU_REL_INDEX: list[tuple[str, float]] = [
    ("9950x3d", 195), ("9800x3d", 190), ("7950x3d", 178), ("7800x3d", 175), ("7600x3d", 155),
    ("9950x", 168), ("9900x", 160), ("9700x", 148), ("9600x", 140),
    ("7950x", 158), ("7900x", 152), ("7900", 146), ("7700x", 142), ("7700", 136), ("7600x", 134), ("7600", 128), ("7500f", 124),
    ("5950x", 122), ("5900x", 120), ("5800x3d", 148), ("5700x3d", 138), ("5800x", 112), ("5700x", 108), ("5600x", 105), ("5600", 100), ("5500", 82),
    ("3950x", 92), ("3900x", 90), ("3700x", 84), ("3600", 78), ("2700x", 64), ("2600", 58), ("1600", 48),
    # Intel Core Ultra / 14th / 13th / 12th / 11th / 10th / older
    ("285k", 165), ("265k", 152), ("245k", 138),
    ("14900k", 168), ("14700k", 156), ("14600k", 142), ("14400", 114), ("14100", 90),
    ("13900k", 165), ("13700k", 150), ("13600k", 138), ("13400", 110), ("13100", 88),
    ("12900k", 146), ("12700k", 136), ("12600k", 126), ("12400", 104), ("12100", 82),
    ("11900k", 110), ("11700k", 104), ("11600k", 98), ("11400", 88),
    ("10900k", 108), ("10700k", 98), ("10600k", 92), ("10400", 80), ("10100", 66),
    ("9900k", 96), ("9700k", 84), ("9600k", 76), ("9400", 66),
    ("8700k", 80), ("8600k", 68), ("8400", 60), ("7700k", 62), ("6700k", 54), ("4790k", 44), ("4770", 40),
]


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_json(path: Path, data: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _norm_hw_name(s: str) -> str:
    low = str(s or "").lower()
    low = re.sub(r"\(r\)|\(tm\)|nvidia|geforce|amd|radeon|intel|graphics|gpu|cpu|processor", " ", low)
    low = re.sub(r"[^a-z0-9]+", " ", low)
    return " ".join(low.split())


def _lookup_gpu_score(name: str, vram_gb: float = 0) -> tuple[float, bool]:
    low = str(name or "").lower()
    is_laptop = any(w in low for w in ("laptop", "mobile", "max-q"))
    for key, score in _GPU_REL_INDEX:
        if key in low:
            # Slight laptop adjustment if specific laptop entry didn't match
            if is_laptop and "laptop" not in key:
                score *= 0.80
            return round(score, 1), True
    # Fallback heuristic from VRAM
    if vram_gb >= 20:
        return 210.0, False
    if vram_gb >= 15.5:
        return 160.0, False
    if vram_gb >= 11.5:
        return 120.0, False
    if vram_gb >= 7.5:
        return 88.0, False
    if vram_gb >= 5.5:
        return 58.0, False
    if vram_gb >= 3.5:
        return 34.0, False
    return 18.0, False


def _lookup_cpu_score(name: str, cores: int = 4, threads: int = 8, max_ghz: float = 0.0) -> tuple[float, bool]:
    low = str(name or "").lower()
    # Sort longest match first happens by careful ordering in list; do explicit longest match
    for key, score in sorted(_CPU_REL_INDEX, key=lambda kv: len(kv[0]), reverse=True):
        if key in low:
            return round(score, 1), True
    # Heuristic fallback from core/thread/clock
    base = 28.0 + min(cores, 16) * 5.2 + min(threads, 32) * 1.4
    if max_ghz >= 5.0:
        base += 20
    elif max_ghz >= 4.2:
        base += 12
    elif max_ghz >= 3.5:
        base += 6
    return round(max(20.0, min(160.0, base)), 1), False


def _score_to_tier(score: float) -> dict[str, str]:
    if score >= 210:
        return {"grade": "S+", "label": "Enthusiast / Flagship", "percentile": "Top ~5%"}
    if score >= 155:
        return {"grade": "S", "label": "High-End Gaming", "percentile": "Top ~15%"}
    if score >= 115:
        return {"grade": "A", "label": "Upper Mid-Range", "percentile": "Top ~30%"}
    if score >= 85:
        return {"grade": "B", "label": "Mainstream 1080p/1440p", "percentile": "Mid ~50%"}
    if score >= 55:
        return {"grade": "C", "label": "Entry / Older Gaming", "percentile": "Lower ~30%"}
    return {"grade": "D", "label": "Budget / Light Gaming", "percentile": "Entry tier"}


def _fetch_online_gpu_specs(gpu_name: str, vendor: str, force_online: bool = False) -> dict[str, Any]:
    """Fetch matching GPU specs from RightNowAI's open GitHub GPU JSON database (7-day cache)."""
    cache = _read_json(_HW_CACHE_FILE)
    vkey = vendor if vendor in _ONLINE_GPU_URLS else ""
    cache_key = f"{vkey}|{_norm_hw_name(gpu_name)}"
    now = time.time()
    cached_entry = cache.get(cache_key)
    if cached_entry and not force_online and (now - float(cached_entry.get("fetched_at") or 0)) < _CACHE_TTL_SEC:
        return cached_entry
    if not vkey:
        return {}
    url = _ONLINE_GPU_URLS[vkey]
    try:
        r = requests.get(url, headers=_HEADERS, timeout=10)
        if r.status_code != 200:
            return cached_entry or {}
        raw = r.json()
        items = raw if isinstance(raw, list) else (raw.get("gpus") or raw.get("data") or list(raw.values()) if isinstance(raw, dict) else [])
        target_norm = _norm_hw_name(gpu_name)
        target_toks = set(target_norm.split())
        best = None
        best_score = 0.0
        for it in items:
            if not isinstance(it, dict):
                continue
            cand_name = str(it.get("name") or it.get("model") or it.get("Name") or "")
            if not cand_name:
                continue
            cnorm = _norm_hw_name(cand_name)
            if cnorm == target_norm:
                best = it
                best_score = 99.0
                break
            ctoks = set(cnorm.split())
            if not ctoks:
                continue
            overlap = len(target_toks & ctoks)
            score = overlap / max(len(target_toks), len(ctoks))
            if score > best_score and overlap >= 2:
                best_score = score
                best = it
        if best and best_score >= 0.55:
            fp32 = best.get("fp32_tflops") or best.get("fp32") or best.get("tflops_fp32") or None
            bw = best.get("memory_bandwidth_gb_s") or best.get("memory_bandwidth") or best.get("bandwidth_gbps") or None
            arch = best.get("architecture") or best.get("arch") or ""
            year = best.get("release_year") or best.get("year") or best.get("launch_year") or ""
            cores = best.get("cuda_cores") or best.get("shaders") or best.get("cores") or best.get("shading_units") or None
            entry = {
                "matched": True,
                "matched_name": str(best.get("name") or best.get("model") or gpu_name),
                "architecture": str(arch),
                "release_year": str(year),
                "fp32_tflops": round(float(fp32), 1) if isinstance(fp32, (int, float)) else None,
                "bandwidth_gbps": round(float(bw), 0) if isinstance(bw, (int, float)) else None,
                "cores": int(cores) if isinstance(cores, (int, float)) else None,
                "source": "RightNowAI Open GPU DB (GitHub)",
                "fetched_at": int(now),
            }
            cache[cache_key] = entry
            _write_json(_HW_CACHE_FILE, cache)
            return entry
    except Exception:
        return cached_entry or {}
    return cached_entry or {}


def _lookup_rt_scores(gpu_name: str, gpu_score: float, vram_gb: float = 0) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute approximate relative Ray Tracing (RT) and Path Tracing (PT) capability ratings."""
    low = str(gpu_name or "").lower()
    if "rtx 50" in low:
        rt_mult, pt_mult, rt_note = 1.12, 1.08, "Blackwell RT cores + DLSS 4 Ray Reconstruction / MFG"
    elif "rtx 40" in low:
        rt_mult, pt_mult, rt_note = 1.08, 0.96, "Ada RT cores + DLSS 3/4 Ray Reconstruction / FG"
    elif "rtx 30" in low:
        rt_mult, pt_mult, rt_note = 0.95, 0.68, "Ampere RT cores (solid RT; upscaling needed for PT)"
    elif "rtx 20" in low:
        rt_mult, pt_mult, rt_note = 0.80, 0.44, "1st-gen Turing RT cores (light RT recommended)"
    elif "rx 90" in low:
        rt_mult, pt_mult, rt_note = 0.92, 0.60, "RDNA 4 RT accelerators (major AMD RT leap)"
    elif "rx 7" in low:
        rt_mult, pt_mult, rt_note = 0.68, 0.34, "RDNA 3 RT (light–medium RT; heavy PT cost)"
    elif "rx 6" in low:
        rt_mult, pt_mult, rt_note = 0.46, 0.18, "RDNA 2 basic RT (PT not recommended)"
    elif "arc b" in low:
        rt_mult, pt_mult, rt_note = 0.84, 0.42, "Battlemage RT cores (strong value RT; heavy PT)"
    elif "arc a" in low:
        rt_mult, pt_mult, rt_note = 0.72, 0.30, "Alchemist RT cores (moderate RT; heavy PT)"
    else:
        rt_mult, pt_mult, rt_note = 0.22, 0.08, "No dedicated modern RT hardware detected"

    # VRAM strongly impacts Path Tracing stability and frame pacing
    vram_pt_mult = 1.0
    if vram_gb and vram_gb < 10:
        vram_pt_mult = 0.68
    elif vram_gb and vram_gb < 12:
        vram_pt_mult = 0.86

    rt_score = round(gpu_score * rt_mult, 1)
    pt_score = round(gpu_score * pt_mult * vram_pt_mult, 1)

    if pt_score >= 210:
        pt_label, pt_grade = "4K/1440p Path Tracing Ready (w/ DLSS/FG)", "S+"
    elif pt_score >= 150:
        pt_label, pt_grade = "1440p Path Tracing Ready (w/ upscaling)", "S"
    elif pt_score >= 105:
        pt_label, pt_grade = "1080p–1440p Path Tracing (w/ upscaling)", "A"
    elif pt_score >= 70:
        pt_label, pt_grade = "1080p Heavy Upscaling Only", "B"
    elif pt_score >= 40:
        pt_label, pt_grade = "Struggles with Path Tracing", "C"
    else:
        pt_label, pt_grade = "Not Recommended for Path Tracing", "D"

    rt_tier = _score_to_tier(rt_score)
    return (
        {"score": rt_score, **rt_tier, "note": rt_note},
        {"score": pt_score, "grade": pt_grade, "label": pt_label, "note": f"VRAM factor: {vram_gb:.1f} GB" if vram_gb else "VRAM unknown"},
    )


def rate_hardware(hw: dict[str, Any], force_online: bool = False) -> dict[str, Any]:
    """Compute an approximate relative hardware rating using baseline index + optional online GPU spec lookup."""
    gpu = hw.get("gpu") or {}
    gpu_name = str(gpu.get("name") or "Unknown GPU")
    gpu_vendor = str(gpu.get("vendor") or "Unknown")
    vram_gb = float(gpu.get("vram_gb") or 0)
    cpu_name = str(hw.get("cpu") or "Unknown CPU")
    cores = int(hw.get("cpu_cores") or 4)
    threads = int(hw.get("cpu_threads") or 8)
    max_ghz = float(hw.get("cpu_max_ghz") or 0)
    ram_gb = float(hw.get("ram_gb") or 0)

    gpu_score, gpu_exact = _lookup_gpu_score(gpu_name, vram_gb)
    cpu_score, cpu_exact = _lookup_cpu_score(cpu_name, cores, threads, max_ghz)

    # RAM index (16 GB = 100 baseline)
    if ram_gb >= 60:
        ram_score = 165.0
    elif ram_gb >= 30:
        ram_score = 140.0
    elif ram_gb >= 22:
        ram_score = 120.0
    elif ram_gb >= 15:
        ram_score = 100.0
    elif ram_gb >= 11:
        ram_score = 72.0
    elif ram_gb >= 7:
        ram_score = 48.0
    else:
        ram_score = 25.0

    # Online spec lookup enriches details (non-blocking fallback if offline)
    online = _fetch_online_gpu_specs(gpu_name, gpu_vendor, force_online=force_online) if force_online else (_read_json(_HW_CACHE_FILE).get(f"{gpu_vendor}|{_norm_hw_name(gpu_name)}") or {})

    overall = round(gpu_score * 0.62 + cpu_score * 0.25 + ram_score * 0.13, 1)
    gpu_tier = _score_to_tier(gpu_score)
    cpu_tier = _score_to_tier(cpu_score)
    overall_tier = _score_to_tier(overall)
    rt_info, pt_info = _lookup_rt_scores(gpu_name, gpu_score, vram_gb)

    # Sweet-spot target recommendation
    if gpu_score >= 180 and vram_gb >= 12:
        sweet = "4K High/Ultra (or 1440p high refresh)"
    elif gpu_score >= 125 and vram_gb >= 10:
        sweet = "1440p High/Ultra"
    elif gpu_score >= 88 and vram_gb >= 7.5:
        sweet = "1080p High/Ultra · 1440p Medium/High"
    elif gpu_score >= 55:
        sweet = "1080p Medium"
    else:
        sweet = "1080p Low / 720p"

    return {
        "ok": True,
        "is_relative": True,
        "baseline_label": "100 = Mainstream PC (RTX 3060 / Ryzen 5 5600 / 16 GB RAM)",
        "overall": {"score": overall, **overall_tier},
        "gpu": {"score": gpu_score, "matched_exact": gpu_exact, **gpu_tier},
        "rt": rt_info,
        "pt": pt_info,
        "cpu": {"score": cpu_score, "matched_exact": cpu_exact, **cpu_tier},
        "ram": {"score": ram_score, "gb": ram_gb, **_score_to_tier(ram_score)},
        "sweet_spot": sweet,
        "online_specs": online if online.get("matched") else None,
        "source": online.get("source") if online.get("matched") else "Built-in Relative Gaming Reference Index",
        "fetched_at": online.get("fetched_at") if online.get("matched") else 0,
        "note": (
            "Relative estimate only — scores compare approximate raster gaming capability against a mainstream baseline (100). "
            "Actual FPS varies significantly by game engine, ray tracing, upscaling (DLSS/FSR/XeSS), thermals, and driver version."
        ),
    }


def _strip_html(raw: str) -> str:
    txt = re.sub(r"<br\s*/?>", "\n", str(raw or ""), flags=re.I)
    txt = re.sub(r"</li>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = html.unescape(txt)
    lines = [" ".join(ln.split()) for ln in txt.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _extract_req_field(text: str, label: str) -> str:
    m = re.search(rf"{label}\s*:\s*([^\n]+)", text, re.I)
    return m.group(1).strip() if m else ""


def _parse_ram_gb(val: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)\s*GB", val or "", re.I)
    return float(m.group(1)) if m else 0.0


def _parse_storage_gb(val: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(GB|TB)", val or "", re.I)
    if not m:
        return 0.0
    n = float(m.group(1))
    return n * 1024.0 if m.group(2).upper() == "TB" else n


def _parse_req_gpu_score(gpu_text: str) -> tuple[float, float, str]:
    """Return (avg_score, estimated_vram_gb, summary_token) from Steam's Graphics requirement line."""
    low = str(gpu_text or "").lower()
    if not low:
        return 0.0, 0.0, ""
    scores: list[float] = []
    for key, sc in _GPU_REL_INDEX:
        if key in low:
            scores.append(sc)
            # Avoid matching both 'rtx 3060 ti' and 'rtx 3060' heavily by checking substring?
            if len(scores) >= 3:
                break
    # Also parse VRAM hint like "8 GB VRAM" or "6GB"
    vm = re.search(r"(\d+)\s*gb", low)
    req_vram = float(vm.group(1)) if vm else 0.0
    if scores:
        avg = sum(scores) / len(scores)
        return round(avg, 1), req_vram, gpu_text[:110]
    # Fallback from VRAM mention alone
    if req_vram >= 12:
        return 115.0, req_vram, gpu_text[:110]
    if req_vram >= 8:
        return 82.0, req_vram, gpu_text[:110]
    if req_vram >= 6:
        return 58.0, req_vram, gpu_text[:110]
    if req_vram >= 4:
        return 36.0, req_vram, gpu_text[:110]
    return 0.0, req_vram, gpu_text[:110]


def search_online_titles(query: str, limit: int = 8) -> list[dict[str, Any]]:
    q = str(query or "").strip()
    if len(q) < 2:
        return []
    try:
        r = requests.get(
            f"https://store.steampowered.com/api/storesearch/?term={quote(q)}&l=english&cc=US",
            headers=_HEADERS,
            timeout=8,
        )
        if r.status_code != 200:
            return []
        items = r.json().get("items") or []
        out: list[dict[str, Any]] = []
        for it in items[:limit]:
            aid = str(it.get("id") or "")
            if not aid:
                continue
            out.append({
                "appid": aid,
                "name": str(it.get("name") or ""),
                "tiny_image": str(it.get("tiny_image") or ""),
            })
        return out
    except Exception:
        return []


def _fetch_steam_requirements(appid: str, force_refresh: bool = False) -> dict[str, Any]:
    aid = str(appid or "").strip()
    if not aid.isdigit():
        return {}
    cache = _read_json(_PERF_CACHE_FILE)
    now = time.time()
    cached = cache.get(aid)
    if cached and not force_refresh and (now - float(cached.get("fetched_at") or 0)) < _CACHE_TTL_SEC:
        return cached
    try:
        r = requests.get(
            f"https://store.steampowered.com/api/appdetails?appids={aid}&l=english&cc=US",
            headers=_HEADERS,
            timeout=10,
        )
        if r.status_code != 200:
            return cached or {}
        block = (r.json() or {}).get(aid) or {}
        if not block.get("success"):
            return cached or {}
        data = block.get("data") or {}
        pcreq = data.get("pc_requirements") or {}
        if isinstance(pcreq, list):
            pcreq = {}
        min_txt = _strip_html(pcreq.get("minimum") or "")
        rec_txt = _strip_html(pcreq.get("recommended") or "")
        genres = [str(g.get("description")) for g in (data.get("genres") or []) if isinstance(g, dict) and g.get("description")]
        release_date = str((data.get("release_date") or {}).get("date") or "")
        ym = re.search(r"(19|20)\d{2}", release_date)
        entry = {
            "appid": aid,
            "name": str(data.get("name") or ""),
            "header_image": str(data.get("header_image") or ""),
            "release_year": int(ym.group(0)) if ym else 0,
            "genres": genres[:4],
            "min_raw": min_txt[:1000],
            "rec_raw": rec_txt[:1000],
            "min_gpu": _extract_req_field(min_txt, "Graphics"),
            "rec_gpu": _extract_req_field(rec_txt, "Graphics"),
            "min_cpu": _extract_req_field(min_txt, "Processor"),
            "rec_cpu": _extract_req_field(rec_txt, "Processor"),
            "min_ram_gb": _parse_ram_gb(_extract_req_field(min_txt, "Memory")),
            "rec_ram_gb": _parse_ram_gb(_extract_req_field(rec_txt, "Memory")),
            "min_storage_gb": _parse_storage_gb(_extract_req_field(min_txt, "Storage")),
            "rec_storage_gb": _parse_storage_gb(_extract_req_field(rec_txt, "Storage")),
            "fetched_at": int(now),
        }
        cache[aid] = entry
        _write_json(_PERF_CACHE_FILE, cache)
        return entry
    except Exception:
        return cached or {}


def _fps_range(base_fps: float) -> str:
    lo = max(12, int(round(base_fps * 0.84 / 5.0) * 5))
    hi = max(lo + 5, int(round(base_fps * 1.14 / 5.0) * 5))
    if hi >= 240:
        return "180+ FPS"
    return f"{lo}–{hi} FPS"


def estimate_game_performance(
    hw: dict[str, Any],
    title: str = "",
    appid: str = "",
    engine: str = "",
    installed: bool = False,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Approximately estimate how well a game runs on the user's hardware (installed or online title)."""
    rating = rate_hardware(hw, force_online=False)
    user_gpu_score = float(rating["gpu"]["score"])
    user_cpu_score = float(rating["cpu"]["score"])
    user_ram = float(hw.get("ram_gb") or 0)
    user_vram = float((hw.get("gpu") or {}).get("vram_gb") or 0)

    resolved_appid = str(appid or "").strip()
    search_used = ""
    if not resolved_appid.isdigit() and title.strip():
        matches = search_online_titles(title.strip(), limit=3)
        if matches:
            resolved_appid = matches[0]["appid"]
            search_used = matches[0]["name"]

    reqs = _fetch_steam_requirements(resolved_appid, force_refresh=force_refresh) if resolved_appid.isdigit() else {}
    display_title = reqs.get("name") or title or search_used or "Game"
    year = int(reqs.get("release_year") or 0)
    eng_low = str(engine or "").lower()

    # Determine target Minimum / Recommended GPU score baselines
    min_gpu_sc, min_vram, _ = _parse_req_gpu_score(reqs.get("min_gpu", ""))
    rec_gpu_sc, rec_vram, _ = _parse_req_gpu_score(reqs.get("rec_gpu", ""))
    min_ram = float(reqs.get("min_ram_gb") or 0)
    rec_ram = float(reqs.get("rec_ram_gb") or 0)
    min_storage = float(reqs.get("min_storage_gb") or 0)
    rec_storage = float(reqs.get("rec_storage_gb") or 0)

    source_kind = "Steam Official PC Requirements" if (min_gpu_sc > 0 or rec_gpu_sc > 0) else "Engine / Era Heuristic Estimate"

    if rec_gpu_sc <= 0:
        if "unreal engine 5" in eng_low or "ue5" in eng_low:
            rec_gpu_sc = 112.0
            min_gpu_sc = min_gpu_sc or 60.0
            rec_vram = rec_vram or 10.0
        elif year >= 2024:
            rec_gpu_sc = 104.0
            min_gpu_sc = min_gpu_sc or 54.0
            rec_vram = rec_vram or 8.0
        elif year >= 2021 or "unreal engine 4" in eng_low:
            rec_gpu_sc = 78.0
            min_gpu_sc = min_gpu_sc or 42.0
            rec_vram = rec_vram or 6.0
        elif year >= 2017:
            rec_gpu_sc = 54.0
            min_gpu_sc = min_gpu_sc or 28.0
        else:
            rec_gpu_sc = 40.0
            min_gpu_sc = min_gpu_sc or 22.0
    if min_gpu_sc <= 0:
        min_gpu_sc = max(18.0, round(rec_gpu_sc * 0.56, 1))
    if rec_ram <= 0:
        rec_ram = 16.0 if (year >= 2020 or "ue5" in eng_low) else 8.0
    if min_ram <= 0:
        min_ram = 8.0

    # Relative ratios
    gpu_rec_ratio = user_gpu_score / max(15.0, rec_gpu_sc)
    gpu_min_ratio = user_gpu_score / max(12.0, min_gpu_sc)
    cpu_factor = min(1.2, max(0.55, user_cpu_score / max(55.0, rec_gpu_sc * 0.85)))
    ram_penalty = 1.0
    bottlenecks: list[str] = []

    if user_ram and user_ram < min_ram:
        ram_penalty = 0.68
        bottlenecks.append(f"RAM below minimum ({user_ram:.0f} GB vs {min_ram:.0f} GB)")
    elif user_ram and user_ram < rec_ram:
        ram_penalty = 0.88
        bottlenecks.append(f"RAM below recommended ({user_ram:.0f} GB vs {rec_ram:.0f} GB)")

    vram_penalty = 1.0
    if rec_vram and user_vram and user_vram < (rec_vram - 1.5):
        vram_penalty = 0.86 if user_vram >= (min_vram or 4) else 0.72
        bottlenecks.append(f"VRAM tight ({user_vram:.1f} GB vs ~{rec_vram:.0f} GB recommended)")

    if gpu_rec_ratio < 0.75:
        bottlenecks.append("GPU below recommended tier")
    if user_cpu_score < 70 and rec_gpu_sc >= 95:
        bottlenecks.append("CPU may limit high-refresh minimums")

    # Approximate native High-settings 1080p FPS model (60 FPS baseline at ratio 1.0)
    eff_ratio = gpu_rec_ratio * (0.78 + 0.22 * cpu_factor) * ram_penalty * vram_penalty
    fps_1080 = max(14.0, 62.0 * (eff_ratio ** 0.92))
    fps_1440 = fps_1080 * 0.68
    fps_4k = fps_1080 * 0.39
    fps_1440_up = fps_1440 * 1.38
    fps_4k_up = fps_4k * 1.55

    # Verdict & recommended settings
    if gpu_min_ratio < 0.82 or (user_ram and user_ram < min_ram):
        verdict = "Below Minimum"
        badge = "danger"
        preset = "720p–1080p Low + Upscaling (Performance)"
    elif gpu_rec_ratio < 0.72:
        verdict = "Playable (Low–Medium)"
        badge = "warn"
        preset = "1080p Low–Medium (DLSS/FSR Quality)"
    elif gpu_rec_ratio < 0.96:
        verdict = "Good (Medium–High)"
        badge = "warn"
        preset = "1080p Medium–High (60+ FPS target)"
    elif gpu_rec_ratio < 1.38:
        verdict = "Smooth (High)"
        badge = "success"
        preset = "1080p High/Ultra · 1440p Medium–High"
    elif gpu_rec_ratio < 1.95:
        verdict = "Runs Great (High/Ultra)"
        badge = "success"
        preset = "1440p High/Ultra · 4K with DLSS/FSR"
    else:
        verdict = "Effortless (Ultra / High-Hz)"
        badge = "accent"
        preset = "1440p Ultra High-Hz · 4K High/Ultra"

    return {
        "ok": True,
        "title": display_title,
        "appid": resolved_appid,
        "installed": installed,
        "header_image": reqs.get("header_image", ""),
        "release_year": year,
        "genres": reqs.get("genres", []),
        "source": source_kind,
        "verdict": verdict,
        "badge": badge,
        "preset": preset,
        "pct_of_recommended": int(round(gpu_rec_ratio * 100)),
        "pct_of_minimum": int(round(gpu_min_ratio * 100)),
        "estimates": {
            "1080p_high": _fps_range(fps_1080),
            "1440p_high": _fps_range(fps_1440),
            "1440p_upscaled": _fps_range(fps_1440_up),
            "4k_high": _fps_range(fps_4k),
            "4k_upscaled": _fps_range(fps_4k_up),
        },
        "bottlenecks": bottlenecks or ["Balanced for this target — no obvious hardware bottleneck detected."],
        "requirements": {
            "min_gpu": reqs.get("min_gpu", ""),
            "rec_gpu": reqs.get("rec_gpu", ""),
            "min_cpu": reqs.get("min_cpu", ""),
            "rec_cpu": reqs.get("rec_cpu", ""),
            "min_ram_gb": min_ram if reqs.get("min_ram_gb") else 0,
            "rec_ram_gb": rec_ram if reqs.get("rec_ram_gb") else 0,
            "min_storage_gb": min_storage,
            "rec_storage_gb": rec_storage,
        },
        "user_hardware": {
            "gpu": (hw.get("gpu") or {}).get("name", "Unknown GPU"),
            "vram_gb": user_vram,
            "cpu": hw.get("cpu", "Unknown CPU"),
            "ram_gb": user_ram,
            "gpu_score": user_gpu_score,
            "rec_gpu_score": rec_gpu_sc,
            "min_gpu_score": min_gpu_sc,
        },
        "note": (
            "Approximate relative guess based on parsed requirements and baseline GPU/CPU scaling. "
            "Actual FPS varies heavily by graphics preset, ray tracing, shader compilation, engine updates, and upscaling."
        ),
    }
