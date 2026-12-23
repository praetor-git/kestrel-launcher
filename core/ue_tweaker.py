"""Ultra+ Manager-inspired Unreal Engine 4/5 Engine.ini & CustomSettings.ini tweaker."""

from __future__ import annotations

import os
import re
import shutil
import stat
import time
from pathlib import Path
from typing import Any

from .hardware import get_hardware_info
from .storage import Storage

BLOCK_BEGIN = "; --- BEGIN ANTIGRAVITY ULTRA+ TWEAKS ---"
BLOCK_END = "; --- END ANTIGRAVITY ULTRA+ TWEAKS ---"

# Structured Ultra+ Manager-inspired CVar catalog grouped into UI tabs
UE_TWEAK_CATEGORIES: list[dict[str, Any]] = [
    {
        "id": "ray_tracing",
        "title": "Ray Tracing & Lumen",
        "desc": "Tune Lumen Global Illumination, reflection surface quality, and hardware ray tracing.",
        "controls": [
            {"cvar": "r.Lumen.HardwareRayTracing", "label": "Hardware Ray Tracing for Lumen", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off (Software)"}, {"v": "1", "l": "On (Hardware RT)"}], "note": "Uses RT cores for cleaner GI & reflections (higher GPU cost)."},
            {"cvar": "r.Lumen.DiffuseIndirect.Allow", "label": "Lumen Global Illumination", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off"}, {"v": "1", "l": "On"}], "note": "Dynamic bounce lighting."},
            {"cvar": "r.Lumen.ScreenProbeGather.DownsampleFactor", "label": "Lumen GI Resolution (Downsample)", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "8", "l": "Ultra+ (8 - Sharpest)"}, {"v": "16", "l": "High (16)"}, {"v": "32", "l": "Balanced (32)"}, {"v": "48", "l": "Performance (48)"}], "note": "Lower = crisper GI and less shimmering/noise."},
            {"cvar": "r.Lumen.ScreenProbeGather.RadianceCache.ProbeResolution", "label": "Radiance Cache Probe Resolution", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "16", "l": "Low (16)"}, {"v": "32", "l": "High (32)"}, {"v": "64", "l": "Ultra+ (64)"}], "note": "Improves indirect lighting precision."},
            {"cvar": "r.Lumen.Reflections.Allow", "label": "Lumen Reflections", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off"}, {"v": "1", "l": "On"}], "note": "Dynamic scene reflections."},
            {"cvar": "r.Lumen.Reflections.DownsampleFactor", "label": "Lumen Reflections Quality", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Ultra+ Native (0)"}, {"v": "1", "l": "High (1)"}, {"v": "2", "l": "Performance (2)"}], "note": "Lower eliminates blurry/noisy reflections."},
            {"cvar": "r.Lumen.Reflections.MaxRoughnessToTrace", "label": "Max Roughness to Trace", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0.35", "l": "Glossy Only (0.35)"}, {"v": "0.5", "l": "Balanced (0.5)"}, {"v": "0.8", "l": "High (0.8)"}, {"v": "1.0", "l": "Ultra+ All Surfaces (1.0)"}], "note": "Higher lets rough stone/wood receive accurate reflections."},
            {"cvar": "r.Lumen.TranslucencyReflections.FrontLayer.Enable", "label": "Glass & Water Front-Layer Reflections", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off"}, {"v": "1", "l": "On"}], "note": "Sharper reflections on glass & puddles."},
            {"cvar": "r.LumenScene.Radiosity.ProbeSpacing", "label": "Radiosity Probe Spacing", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "2", "l": "Ultra+ (2)"}, {"v": "4", "l": "High (4)"}, {"v": "8", "l": "Performance (8)"}], "note": "Finer spacing improves contact bounce lighting."},
        ],
    },
    {
        "id": "shadows",
        "title": "Shadows & VSM",
        "desc": "Eliminate shadow shimmering, tune Virtual Shadow Maps, and adjust contact shadows.",
        "controls": [
            {"cvar": "r.Shadow.Virtual.Enable", "label": "Virtual Shadow Maps (VSM)", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off (Classic CSM)"}, {"v": "1", "l": "On (VSM)"}], "note": "Turning VSM off can boost FPS dramatically on older GPUs."},
            {"cvar": "r.Shadow.Virtual.MaxPhysicalPages", "label": "VSM Max Physical Pages", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "2048", "l": "Low VRAM (2048)"}, {"v": "4096", "l": "Balanced (4096)"}, {"v": "8192", "l": "Ultra+ (8192)"}], "note": "Prevents shadow popping/flickering on high-VRAM GPUs."},
            {"cvar": "r.Shadow.Virtual.ResolutionLodBiasDirectional", "label": "Directional Shadow Crispness (LOD Bias)", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "-1.5", "l": "Ultra+ Razor Sharp (-1.5)"}, {"v": "-0.5", "l": "High (-0.5)"}, {"v": "0", "l": "Balanced (0)"}, {"v": "1.0", "l": "Performance (+1.0)"}], "note": "Negative values sharpen sun/moon shadows."},
            {"cvar": "r.Shadow.MaxResolution", "label": "Max Classic Shadow Resolution", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "1024", "l": "Performance (1024)"}, {"v": "2048", "l": "High (2048)"}, {"v": "4096", "l": "Ultra+ (4096)"}], "note": "Applies when VSM is disabled or for non-virtual lights."},
            {"cvar": "r.Shadow.DistanceScale", "label": "Shadow Draw Distance", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0.7", "l": "Performance (0.7x)"}, {"v": "1.0", "l": "Normal (1.0x)"}, {"v": "1.5", "l": "High (1.5x)"}, {"v": "2.0", "l": "Ultra+ (2.0x)"}], "note": "Extends visible shadow cascades."},
            {"cvar": "r.ContactShadows", "label": "Contact Shadows", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off (Fix Flicker)"}, {"v": "1", "l": "On"}], "note": "Disable if you notice shimmering micro-shadows on faces/foliage."},
            {"cvar": "r.Shadow.CSM.MaxCascades", "label": "Shadow Cascades", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "2", "l": "Performance (2)"}, {"v": "4", "l": "Balanced (4)"}, {"v": "8", "l": "Ultra+ (8)"}], "note": "Smoother shadow transitions over distance."},
        ],
    },
    {
        "id": "fog",
        "title": "Fog, Volumetrics & Lighting",
        "desc": "Reduce washed-out haze, sharpen volumetric light shafts, and tame auto-exposure.",
        "controls": [
            {"cvar": "r.VolumetricFog", "label": "Volumetric Fog", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off (Max Clarity & FPS)"}, {"v": "1", "l": "On"}], "note": "Disabling removes heavy milky haze in dark scenes."},
            {"cvar": "r.VolumetricFog.GridPixelSize", "label": "Volumetric Fog Pixel Size", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "4", "l": "Ultra+ (4 - Fine)"}, {"v": "8", "l": "High (8)"}, {"v": "16", "l": "Performance (16)"}], "note": "Smaller = smoother fog shafts without blocky edges."},
            {"cvar": "r.VolumetricFog.GridSizeZ", "label": "Volumetric Fog Depth Slices", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "64", "l": "Performance (64)"}, {"v": "128", "l": "High (128)"}, {"v": "192", "l": "Ultra+ (192)"}], "note": "More slices prevent banding inside fog."},
            {"cvar": "r.VolumetricCloud", "label": "Volumetric Clouds", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off"}, {"v": "1", "l": "On"}], "note": "Saves noticeable GPU frame time outdoors if turned off."},
            {"cvar": "r.Fog", "label": "Exponential Height Fog", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off"}, {"v": "1", "l": "On"}], "note": "Removes distant atmospheric haze completely when off."},
            {"cvar": "r.LightShaftQuality", "label": "God Rays / Light Shafts", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off"}, {"v": "1", "l": "On"}], "note": "Toggle sun bloom shafts."},
            {"cvar": "r.EyeAdaptationQuality", "label": "Auto-Exposure / Eye Adaptation", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off (Stable Brightness)"}, {"v": "1", "l": "Low"}, {"v": "2", "l": "High"}], "note": "Prevents blinding brightness shifts exiting caves/buildings."},
        ],
    },
    {
        "id": "nanite_lod",
        "title": "Nanite, LOD & Streaming",
        "desc": "Push geometric detail, view distance, foliage density, and anisotropic texture filtering.",
        "controls": [
            {"cvar": "r.Nanite.MaxPixelsPerEdge", "label": "Nanite Detail Density", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0.5", "l": "Ultra+ (0.5 - Finer Mesh)"}, {"v": "1", "l": "High (1)"}, {"v": "2", "l": "Performance (2)"}], "note": "Lower = denser geometry with less LOD morphing."},
            {"cvar": "r.ViewDistanceScale", "label": "View Distance Scale", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0.75", "l": "Performance (0.75x)"}, {"v": "1.0", "l": "Normal (1.0x)"}, {"v": "1.5", "l": "High (1.5x)"}, {"v": "2.0", "l": "Ultra+ (2.0x)"}], "note": "Controls object cull/LOD distance."},
            {"cvar": "foliage.DensityScale", "label": "Foliage Density", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0.5", "l": "Performance (0.5)"}, {"v": "1.0", "l": "Normal (1.0)"}, {"v": "1.5", "l": "Lush (1.5)"}], "note": "Grass/shrub draw density."},
            {"cvar": "r.StaticMeshLODDistanceScale", "label": "Static Mesh LOD Scale", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0.5", "l": "Ultra+ (0.5 - Later Pop)"}, {"v": "0.75", "l": "High (0.75)"}, {"v": "1.0", "l": "Normal (1.0)"}, {"v": "1.5", "l": "Performance (1.5)"}], "note": "Lower keeps high-poly meshes further away."},
            {"cvar": "r.MaxAnisotropy", "label": "Anisotropic Filtering", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "4", "l": "4x"}, {"v": "8", "l": "8x"}, {"v": "16", "l": "16x (Sharpest)"}], "note": "Virtually zero FPS cost on modern GPUs."},
            {"cvar": "r.MipMapLODBias", "label": "Texture MipMap LOD Bias", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "-1.0", "l": "Ultra Sharp (-1.0)"}, {"v": "-0.5", "l": "Crisp (-0.5)"}, {"v": "0", "l": "Normal (0)"}, {"v": "0.5", "l": "Soft (+0.5)"}], "note": "Negative values sharpen textures under DLSS/FSR."},
        ],
    },
    {
        "id": "vram_stutter",
        "title": "VRAM & Stutter Fix",
        "desc": "Size the texture streaming pool safely for your GPU VRAM and smooth shader compilation.",
        "controls": [
            {"cvar": "r.Streaming.PoolSize", "label": "Texture Streaming Pool (MB)", "type": "number", "default": "", "min": 512, "max": 16384, "step": 256, "note": "Leave blank for default, or click Auto-Size from GPU VRAM."},
            {"cvar": "r.Streaming.LimitPoolSizeToVRAM", "label": "Clamp Pool Size to Physical VRAM", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off"}, {"v": "1", "l": "On (Recommended)"}], "note": "Prevents paging to slow system RAM."},
            {"cvar": "r.Streaming.FramesForFullUpdate", "label": "Streaming Update Cadence", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "1", "l": "Ultra Fast (1)"}, {"v": "3", "l": "Balanced (3)"}, {"v": "5", "l": "Low Stutter (5)"}], "note": "Higher reduces CPU hitches during fast traversal."},
            {"cvar": "r.ShaderPipelineCache.Enabled", "label": "PSO Shader Pipeline Cache", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "1", "l": "On (Smooth)"}, {"v": "0", "l": "Off"}], "note": "Helps eliminate traversal shader stutters."},
            {"cvar": "r.CreateShadersOnLoad", "label": "Pre-create Shaders on Load", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "1", "l": "On (Less Gameplay Stutter)"}, {"v": "0", "l": "Off"}], "note": "Slightly longer load time, smoother gameplay."},
            {"cvar": "r.GTSyncType", "label": "Game Thread Sync (Latency)", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "1", "l": "Low Latency (1)"}, {"v": "2", "l": "Balanced (2)"}], "note": "Tunes CPU/GPU frame pacing queue."},
            {"cvar": "r.OneFrameThreadLag", "label": "One Frame Thread Lag", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off (Lowest Input Lag)"}, {"v": "1", "l": "On (Higher FPS)"}], "note": "Disable for snappy input response on fast CPUs."},
        ],
    },
    {
        "id": "post_clarity",
        "title": "Post-Processing & Clarity",
        "desc": "Strip Chromatic Aberration, Film Grain, Motion Blur, Depth of Field, and soften-free sharpening.",
        "controls": [
            {"cvar": "r.SceneColorFringeQuality", "label": "Chromatic Aberration", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "OFF (Recommended)"}, {"v": "1", "l": "On"}], "note": "Removes red/blue edge color fringing."},
            {"cvar": "r.SceneColorFringe.Max", "label": "Chromatic Aberration Max Intensity", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "0 (Disabled)"}], "note": "Hard-locks CA intensity to zero."},
            {"cvar": "r.Tonemapper.GrainQuantization", "label": "Film Grain Quantization", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "OFF (Clean Image)"}, {"v": "1", "l": "On"}], "note": "Kills artificial film grain noise."},
            {"cvar": "r.FilmGrain", "label": "Film Grain Overlay", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "OFF"}, {"v": "1", "l": "On"}], "note": "Secondary film grain toggle used by newer UE5 builds."},
            {"cvar": "r.MotionBlurQuality", "label": "Motion Blur", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "OFF"}, {"v": "1", "l": "Low"}, {"v": "3", "l": "Medium"}, {"v": "4", "l": "Max"}], "note": "Disable for crystal-clear camera pans."},
            {"cvar": "r.DepthOfFieldQuality", "label": "Depth of Field (DOF)", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "OFF"}, {"v": "1", "l": "Low"}, {"v": "2", "l": "Medium"}, {"v": "4", "l": "Max"}], "note": "Removes background blur."},
            {"cvar": "r.LensFlareQuality", "label": "Lens Flare", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "OFF"}, {"v": "1", "l": "Low"}, {"v": "2", "l": "Standard"}], "note": "Removes fake camera glare circles."},
            {"cvar": "r.Tonemapper.Quality", "label": "Tonemapper Quality (Vignette)", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Minimal (No Vignette)"}, {"v": "1", "l": "No Grain/Vignette (1)"}, {"v": "5", "l": "Full (5)"}], "note": "Lower removes edge darkening vignette (check colors in-game)."},
            {"cvar": "r.BloomQuality", "label": "Bloom", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "OFF"}, {"v": "2", "l": "Low"}, {"v": "5", "l": "Full"}], "note": "Controls glow around bright highlights."},
            {"cvar": "r.Tonemapper.Sharpen", "label": "Tonemapper Sharpening", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "0", "l": "Off (0)"}, {"v": "0.4", "l": "Subtle (0.4)"}, {"v": "0.8", "l": "Crisp (0.8)"}, {"v": "1.2", "l": "Strong (1.2)"}], "note": "Counters TAA/upscaler softness."},
            {"cvar": "r.Upscale.Quality", "label": "Upscale Quality", "type": "select", "default": "", "options": [{"v": "", "l": "Default"}, {"v": "1", "l": "Low"}, {"v": "3", "l": "High"}, {"v": "5", "l": "Ultra (5)"}], "note": "Higher quality spatial filter."},
        ],
    },
]

# One-click Ultra+ inspired presets
def build_presets(recommended_pool_mb: int) -> dict[str, dict[str, Any]]:
    pool = str(recommended_pool_mb)
    return {
        "clarity": {
            "name": "Pure Clarity (No Post-FX)",
            "desc": "Kills Chromatic Aberration, Film Grain, Motion Blur, Lens Flare, DOF & subtle sharpen. Zero FPS loss.",
            "values": {
                "r.SceneColorFringeQuality": "0",
                "r.SceneColorFringe.Max": "0",
                "r.Tonemapper.GrainQuantization": "0",
                "r.FilmGrain": "0",
                "r.MotionBlurQuality": "0",
                "r.DepthOfFieldQuality": "0",
                "r.LensFlareQuality": "0",
                "r.Tonemapper.Sharpen": "0.5",
                "r.MaxAnisotropy": "16",
            },
        },
        "performance": {
            "name": "Performance & Stutter Fix",
            "desc": "Boosts FPS on mid/older GPUs while stabilizing shader stutter and VRAM streaming.",
            "values": {
                "r.Lumen.HardwareRayTracing": "0",
                "r.Lumen.ScreenProbeGather.DownsampleFactor": "48",
                "r.Lumen.Reflections.DownsampleFactor": "2",
                "r.Shadow.Virtual.MaxPhysicalPages": "2048",
                "r.Shadow.Virtual.ResolutionLodBiasDirectional": "1.0",
                "r.Shadow.DistanceScale": "0.7",
                "r.VolumetricFog": "0",
                "r.Nanite.MaxPixelsPerEdge": "2",
                "r.ViewDistanceScale": "0.75",
                "foliage.DensityScale": "0.5",
                "r.Streaming.PoolSize": pool,
                "r.Streaming.LimitPoolSizeToVRAM": "1",
                "r.ShaderPipelineCache.Enabled": "1",
                "r.CreateShadersOnLoad": "1",
                "r.SceneColorFringeQuality": "0",
                "r.Tonemapper.GrainQuantization": "0",
                "r.MotionBlurQuality": "0",
            },
        },
        "balanced": {
            "name": "Ultra+ Balanced",
            "desc": "Crisper Lumen reflections, better shadows, clean post-FX, and smart VRAM streaming.",
            "values": {
                "r.Lumen.ScreenProbeGather.DownsampleFactor": "16",
                "r.Lumen.Reflections.DownsampleFactor": "1",
                "r.Lumen.Reflections.MaxRoughnessToTrace": "0.5",
                "r.Shadow.Virtual.MaxPhysicalPages": "4096",
                "r.Shadow.Virtual.ResolutionLodBiasDirectional": "-0.5",
                "r.VolumetricFog.GridPixelSize": "8",
                "r.VolumetricFog.GridSizeZ": "128",
                "r.MaxAnisotropy": "16",
                "r.MipMapLODBias": "-0.5",
                "r.Streaming.PoolSize": pool,
                "r.Streaming.LimitPoolSizeToVRAM": "1",
                "r.ShaderPipelineCache.Enabled": "1",
                "r.CreateShadersOnLoad": "1",
                "r.SceneColorFringeQuality": "0",
                "r.SceneColorFringe.Max": "0",
                "r.Tonemapper.GrainQuantization": "0",
                "r.FilmGrain": "0",
                "r.MotionBlurQuality": "0",
                "r.LensFlareQuality": "0",
                "r.Tonemapper.Sharpen": "0.5",
            },
        },
        "ultra_plus": {
            "name": "Ultra+ Cinematic",
            "desc": "Maximum visual fidelity: razor Lumen GI/reflections, dense Nanite, fine VSM shadows & volumetric fog.",
            "values": {
                "r.Lumen.HardwareRayTracing": "1",
                "r.Lumen.ScreenProbeGather.DownsampleFactor": "8",
                "r.Lumen.ScreenProbeGather.RadianceCache.ProbeResolution": "64",
                "r.Lumen.Reflections.DownsampleFactor": "0",
                "r.Lumen.Reflections.MaxRoughnessToTrace": "1.0",
                "r.Lumen.TranslucencyReflections.FrontLayer.Enable": "1",
                "r.LumenScene.Radiosity.ProbeSpacing": "2",
                "r.Shadow.Virtual.MaxPhysicalPages": "8192",
                "r.Shadow.Virtual.ResolutionLodBiasDirectional": "-1.5",
                "r.Shadow.DistanceScale": "2.0",
                "r.VolumetricFog.GridPixelSize": "4",
                "r.VolumetricFog.GridSizeZ": "192",
                "r.Nanite.MaxPixelsPerEdge": "0.5",
                "r.ViewDistanceScale": "2.0",
                "r.StaticMeshLODDistanceScale": "0.5",
                "r.MaxAnisotropy": "16",
                "r.MipMapLODBias": "-0.5",
                "r.Streaming.PoolSize": pool,
                "r.Streaming.LimitPoolSizeToVRAM": "1",
                "r.ShaderPipelineCache.Enabled": "1",
                "r.CreateShadersOnLoad": "1",
                "r.SceneColorFringeQuality": "0",
                "r.SceneColorFringe.Max": "0",
                "r.Tonemapper.GrainQuantization": "0",
                "r.FilmGrain": "0",
                "r.MotionBlurQuality": "0",
                "r.LensFlareQuality": "0",
                "r.Tonemapper.Sharpen": "0.4",
            },
        },
        "low_latency": {
            "name": "Competitive / Low Latency",
            "desc": "Zero blur, zero fog haze, minimal thread lag for crisp responsive play.",
            "values": {
                "r.OneFrameThreadLag": "0",
                "r.GTSyncType": "1",
                "r.VolumetricFog": "0",
                "r.MotionBlurQuality": "0",
                "r.DepthOfFieldQuality": "0",
                "r.SceneColorFringeQuality": "0",
                "r.Tonemapper.GrainQuantization": "0",
                "r.BloomQuality": "0",
                "r.LensFlareQuality": "0",
                "r.EyeAdaptationQuality": "0",
                "r.MaxAnisotropy": "16",
                "r.Tonemapper.Sharpen": "0.8",
            },
        },
    }


def _compact(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def find_ue_config_info(game: dict[str, Any]) -> dict[str, Any]:
    """Locate UE4/UE5 Saved/Config/<Platform>/Engine.ini and check if Ultra+ mod is already installed."""
    title_c = _compact(game.get("title", ""))
    exe_stem = Path(game.get("exe_path", "")).stem
    exe_c = _compact(re.sub(r"(?i)-?win64-?shipping|shipping|win64", "", exe_stem))
    install_dir = Path(game.get("install_dir", ""))

    found_dirs: list[Path] = []
    # 1. Check portable Saved/Config inside game folder first
    for sub_candidate in install_dir.glob("*/Saved/Config/*"):
        if sub_candidate.is_dir() and sub_candidate.name.lower() in {"windows", "windowsnoeditor", "wingdk"}:
            found_dirs.append(sub_candidate)

    # 2. Check %LOCALAPPDATA%\<Project>\Saved\Config\<Platform>
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    if local.is_dir():
        for proj_dir in local.iterdir():
            if not proj_dir.is_dir():
                continue
            saved_cfg = proj_dir / "Saved" / "Config"
            if not saved_cfg.is_dir():
                continue
            pc = _compact(proj_dir.name)
            matched = False
            if pc and title_c and (pc == title_c or (len(pc) >= 4 and pc in title_c) or (len(title_c) >= 4 and title_c in pc)):
                matched = True
            elif pc and exe_c and (pc == exe_c or (len(pc) >= 4 and pc in exe_c) or (len(exe_c) >= 4 and exe_c in pc)):
                matched = True
            if matched:
                for plat in ("Windows", "WindowsNoEditor", "WinGDK"):
                    pd = saved_cfg / plat
                    if pd.is_dir():
                        found_dirs.append(pd)

    # Also detect if Ultra+ mod (CustomSettings.ini / UltraPlus) is installed in the game folder
    ultraplus_custom_ini = ""
    if install_dir.is_dir():
        for dp, dns, fns in os.walk(install_dir):
            if len(Path(dp).relative_to(install_dir).parts) > 5:
                dns[:] = []
                continue
            for fn in fns:
                if fn.lower() == "customsettings.ini" and "ultra" in dp.lower():
                    ultraplus_custom_ini = str(Path(dp) / fn)
                    break

    chosen_dir = found_dirs[0] if found_dirs else None
    engine_ini = (chosen_dir / "Engine.ini") if chosen_dir else None
    read_only = False
    if engine_ini and engine_ini.is_file():
        read_only = not bool(os.stat(engine_ini).st_mode & stat.S_IWUSR)

    current_values = {}
    if engine_ini and engine_ini.is_file():
        current_values = parse_managed_cvars(engine_ini.read_text(encoding="utf-8", errors="ignore"))

    hw = get_hardware_info()
    return {
        "found": bool(chosen_dir),
        "config_dir": str(chosen_dir) if chosen_dir else "",
        "all_dirs": [str(d) for d in found_dirs],
        "engine_ini": str(engine_ini) if engine_ini else "",
        "engine_ini_exists": bool(engine_ini and engine_ini.is_file()),
        "read_only": read_only,
        "ultraplus_mod_detected": bool(ultraplus_custom_ini),
        "ultraplus_custom_ini": ultraplus_custom_ini,
        "current_values": current_values,
        "categories": UE_TWEAK_CATEGORIES,
        "presets": build_presets(hw["recommendation"]["recommended_pool_mb"]),
        "hardware": hw,
    }


def parse_managed_cvars(text: str) -> dict[str, str]:
    """Read CVars from our managed block first, falling back to any [SystemSettings] entries."""
    out: dict[str, str] = {}
    in_sys = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            in_sys = s[1:-1].strip().lower() == "systemsettings"
            continue
        if in_sys and s and not s.startswith((";", "#")) and "=" in s:
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _apply_block_to_engine_ini(existing_text: str, values: dict[str, str]) -> str:
    """Insert/replace Antigravity's delimited tweak block inside [SystemSettings] without touching user lines."""
    # Remove any previous managed block cleanly
    cleaned = re.sub(
        re.escape(BLOCK_BEGIN) + r".*?" + re.escape(BLOCK_END) + r"\r?\n?",
        "",
        existing_text,
        flags=re.S,
    )
    active = {k: str(v).strip() for k, v in values.items() if str(v).strip() != ""}
    if not active:
        return cleaned

    block_lines = [BLOCK_BEGIN]
    for k, v in active.items():
        block_lines.append(f"{k}={v}")
    block_lines.append(BLOCK_END)
    block_str = "\n".join(block_lines) + "\n"

    # Find [SystemSettings] header
    m = re.search(r"(?im)^\[SystemSettings\]\s*$", cleaned)
    if m:
        insert_pos = m.end()
        rest = cleaned[insert_pos:]
        if not rest.startswith("\n") and not rest.startswith("\r\n"):
            block_str = "\n" + block_str
        else:
            rest = rest.lstrip("\r\n")
            block_str = "\n" + block_str
        return cleaned[:insert_pos] + block_str + rest
    else:
        sep = "" if (not cleaned or cleaned.endswith("\n")) else "\n"
        spacer = "\n" if cleaned.strip() else ""
        return cleaned + sep + spacer + "[SystemSettings]\n" + block_str


def _set_writable(path: Path, writable: bool) -> None:
    if not path.is_file():
        return
    mode = os.stat(path).st_mode
    if writable:
        os.chmod(path, mode | stat.S_IWUSR)
    else:
        os.chmod(path, mode & ~stat.S_IWUSR & ~stat.S_IWGRP & ~stat.S_IWOTH)


def apply_ue_tweaks(
    storage: Storage,
    game: dict[str, Any],
    values: dict[str, str],
    engine_ini_path: str = "",
    set_read_only: bool = False,
    target_custom_ini: bool = False,
) -> dict[str, Any]:
    """Write Ultra+ inspired tweaks to Engine.ini (or Ultra+ CustomSettings.ini if requested)."""
    info = find_ue_config_info(game)
    if target_custom_ini and info["ultraplus_custom_ini"]:
        target = Path(info["ultraplus_custom_ini"])
    elif engine_ini_path:
        target = Path(engine_ini_path)
    elif info["engine_ini"]:
        target = Path(info["engine_ini"])
    else:
        return {"ok": False, "error": "Could not find UE Saved/Config directory yet. Launch the game once or browse to Engine.ini manually."}

    target.parent.mkdir(parents=True, exist_ok=True)
    # Backup original once before modifying
    bak_dir = Path(game["install_dir"]) / ".antigravity_backup" / "ue_config"
    bak_dir.mkdir(parents=True, exist_ok=True)
    bak_file = bak_dir / f"{target.name}.orig"
    if target.is_file() and not bak_file.is_file():
        shutil.copy2(target, bak_file)

    was_ro = target.is_file() and not bool(os.stat(target).st_mode & stat.S_IWUSR)
    if was_ro:
        _set_writable(target, True)

    existing = target.read_text(encoding="utf-8", errors="ignore") if target.is_file() else ""
    new_text = _apply_block_to_engine_ini(existing, values)
    target.write_text(new_text, encoding="utf-8")

    if set_read_only:
        _set_writable(target, False)

    flags_patch: dict[str, Any] = {"ue_tweaked": bool(any(str(v).strip() for v in values.values()))}
    if str(values.get("r.SceneColorFringeQuality", "")).strip() == "0":
        flags_patch["ca_disabled"] = True
    storage.update_game(game["id"], {"flags": flags_patch})

    return {"ok": True, "path": str(target), "read_only": set_read_only, "applied_count": sum(1 for v in values.values() if str(v).strip())}


def restore_ue_engine_ini(storage: Storage, game: dict[str, Any], engine_ini_path: str = "") -> dict[str, Any]:
    info = find_ue_config_info(game)
    target = Path(engine_ini_path or info["engine_ini"] or "")
    bak_file = Path(game["install_dir"]) / ".antigravity_backup" / "ue_config" / f"{target.name}.orig"
    if not target.name:
        return {"ok": False, "error": "No Engine.ini path specified."}
    if target.is_file():
        _set_writable(target, True)
    if bak_file.is_file():
        shutil.copy2(bak_file, target)
    elif target.is_file():
        txt = target.read_text(encoding="utf-8", errors="ignore")
        cleaned = re.sub(re.escape(BLOCK_BEGIN) + r".*?" + re.escape(BLOCK_END) + r"\r?\n?", "", txt, flags=re.S)
        target.write_text(cleaned, encoding="utf-8")
    else:
        return {"ok": False, "error": "No Engine.ini or backup found."}
    storage.update_game(game["id"], {"flags": {"ue_tweaked": False}})
    return {"ok": True, "path": str(target)}


def toggle_ue_readonly(engine_ini_path: str, read_only: bool) -> dict[str, Any]:
    p = Path(engine_ini_path)
    if not p.is_file():
        return {"ok": False, "error": "Engine.ini not found."}
    _set_writable(p, not read_only)
    return {"ok": True, "read_only": read_only}
