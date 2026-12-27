//! Unreal Engine 4/5 Ultra+ Manager-inspired Engine.ini tweaker with safe delimited block & backups.

use serde_json::{json, Value};
use std::collections::HashMap;
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use walkdir::WalkDir;

use crate::hardware::get_hardware_info;
use crate::storage::Storage;

const BLOCK_BEGIN: &str = "; --- BEGIN ANTIGRAVITY ULTRA+ TWEAKS ---";
const BLOCK_END: &str = "; --- END ANTIGRAVITY ULTRA+ TWEAKS ---";

fn ue_categories() -> Value {
    json!([
        {
            "id": "clarity", "label": "Image Clarity & Post-FX",
            "desc": "Disable sharpening haze, chromatic aberration, film grain, motion blur, and lens artifacts.",
            "controls": [
                {"cvar": "r.SceneColorFringeQuality", "label": "Chromatic Aberration", "type": "select", "note": "0 disables color fringing completely", "options": [{"v":"0","l":"0 — Off"},{"v":"1","l":"1 — On"}]},
                {"cvar": "r.Tonemapper.GrainQuantization", "label": "Film Grain Quantization", "type": "select", "note": "0 removes film grain", "options": [{"v":"0","l":"0 — Off"},{"v":"1","l":"1 — On"}]},
                {"cvar": "r.MotionBlurQuality", "label": "Motion Blur", "type": "select", "note": "0 disables motion blur", "options": [{"v":"0","l":"0 — Off"},{"v":"2","l":"2 — Low"},{"v":"4","l":"4 — High"}]},
                {"cvar": "r.DepthOfFieldQuality", "label": "Depth of Field", "type": "select", "note": "0 keeps distant scenery sharp", "options": [{"v":"0","l":"0 — Off"},{"v":"2","l":"2 — Medium"},{"v":"4","l":"4 — High"}]},
                {"cvar": "r.DefaultFeature.LensFlare", "label": "Lens Flare", "type": "select", "note": "0 disables lens flare", "options": [{"v":"0","l":"0 — Off"},{"v":"1","l":"1 — On"}]}
            ]
        },
        {
            "id": "streaming", "label": "Streaming & Stutter",
            "desc": "Tune texture VRAM pool and shader/PSOs to eliminate traversal hitching.",
            "controls": [
                {"cvar": "r.Streaming.PoolSize", "label": "Texture Pool Size (MB)", "type": "number", "min": 512, "max": 24576, "step": 256, "note": "Match ~50-65% of GPU VRAM"},
                {"cvar": "r.Streaming.LimitPoolSizeToVRAM", "label": "Clamp Pool to VRAM", "type": "select", "note": "Prevents spilling to system RAM", "options": [{"v":"0","l":"0 — Off"},{"v":"1","l":"1 — On"}]},
                {"cvar": "r.GTSyncType", "label": "Game Thread Sync", "type": "select", "note": "1 reduces frame pacing spikes", "options": [{"v":"0","l":"0 — Default"},{"v":"1","l":"1 — RHI Sync"},{"v":"2","l":"2 — Swap Chain"}]}
            ]
        },
        {
            "id": "lighting", "label": "Lumen, Shadows & RT",
            "desc": "Balance Unreal Engine 5 Lumen GI, reflections, and shadow quality.",
            "controls": [
                {"cvar": "r.Lumen.HardwareRayTracing", "label": "Lumen Hardware RT", "type": "select", "note": "Better GI & reflections on RTX/RDNA3+", "options": [{"v":"0","l":"0 — Software"},{"v":"1","l":"1 — Hardware RT"}]},
                {"cvar": "r.Lumen.Reflections.Allow", "label": "Lumen Reflections", "type": "select", "note": "Disable for big FPS boost", "options": [{"v":"0","l":"0 — Off"},{"v":"1","l":"1 — On"}]},
                {"cvar": "r.Shadow.Virtual.Enable", "label": "Virtual Shadow Maps", "type": "select", "note": "0 falls back to classic cascades", "options": [{"v":"0","l":"0 — Off"},{"v":"1","l":"1 — On"}]}
            ]
        }
    ])
}

fn ue_presets() -> Value {
    json!({
        "perf": {
            "name": "Performance (Max FPS)",
            "desc": "Clean image, low post-FX overhead, software Lumen & tight shadow cost.",
            "values": {
                "r.SceneColorFringeQuality": "0", "r.Tonemapper.GrainQuantization": "0",
                "r.MotionBlurQuality": "0", "r.DepthOfFieldQuality": "0",
                "r.DefaultFeature.LensFlare": "0", "r.Streaming.PoolSize": "3072",
                "r.Lumen.HardwareRayTracing": "0"
            }
        },
        "balanced": {
            "name": "Balanced Ultra+ Crisp",
            "desc": "Removes CA/grain/blur while keeping crisp shadows & smooth streaming.",
            "values": {
                "r.SceneColorFringeQuality": "0", "r.Tonemapper.GrainQuantization": "0",
                "r.MotionBlurQuality": "0", "r.DefaultFeature.LensFlare": "0",
                "r.Streaming.PoolSize": "4096", "r.Streaming.LimitPoolSizeToVRAM": "1"
            }
        },
        "high": {
            "name": "High Fidelity + Clean Post-FX",
            "desc": "Great 1440p clarity with Lumen reflections & larger texture pool.",
            "values": {
                "r.SceneColorFringeQuality": "0", "r.Tonemapper.GrainQuantization": "0",
                "r.MotionBlurQuality": "0", "r.Streaming.PoolSize": "6144",
                "r.Lumen.Reflections.Allow": "1", "r.Shadow.Virtual.Enable": "1"
            }
        },
        "ultra": {
            "name": "Ultra+ Cinematic (16 GB+ VRAM)",
            "desc": "Maximum Lumen HW RT, huge streaming pool, zero distracting post-FX.",
            "values": {
                "r.SceneColorFringeQuality": "0", "r.Tonemapper.GrainQuantization": "0",
                "r.MotionBlurQuality": "0", "r.DefaultFeature.LensFlare": "0",
                "r.Streaming.PoolSize": "8192", "r.Lumen.HardwareRayTracing": "1",
                "r.Lumen.Reflections.Allow": "1", "r.Shadow.Virtual.Enable": "1"
            }
        }
    })
}

fn locate_engine_ini(game: &Value) -> Option<PathBuf> {
    let title_low = game.get("title").and_then(|v| v.as_str()).unwrap_or("").to_lowercase();
    let compact_title: String = title_low.chars().filter(|c| c.is_ascii_alphanumeric()).collect();
    if let Ok(la) = env::var("LOCALAPPDATA") {
        let la_p = PathBuf::from(la);
        for e in WalkDir::new(&la_p).max_depth(4).into_iter().filter_map(|e| e.ok()) {
            if !e.file_type().is_file() { continue; }
            if !e.file_name().to_string_lossy().eq_ignore_ascii_case("Engine.ini") { continue; }
            let path_low = e.path().to_string_lossy().to_lowercase();
            let path_cmp: String = path_low.chars().filter(|c| c.is_ascii_alphanumeric()).collect();
            if path_low.contains("saved\\config\\") && (!compact_title.is_empty() && path_cmp.contains(&compact_title)) {
                return Some(e.path().to_path_buf());
            }
        }
    }
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    if !install_dir.is_empty() {
        for e in WalkDir::new(install_dir).max_depth(5).into_iter().filter_map(|e| e.ok()) {
            if e.file_type().is_file() && e.file_name().to_string_lossy().eq_ignore_ascii_case("Engine.ini") {
                return Some(e.path().to_path_buf());
            }
        }
    }
    None
}

fn parse_current_cvars(path: &Path) -> HashMap<String, String> {
    let mut map = HashMap::new();
    let txt = fs::read_to_string(path).unwrap_or_default();
    for line in txt.lines() {
        let s = line.trim();
        if s.is_empty() || s.starts_with(';') || s.starts_with('#') || s.starts_with('[') { continue; }
        if let Some((k, v)) = s.split_once('=') {
            if k.trim().starts_with("r.") {
                map.insert(k.trim().to_string(), v.trim().to_string());
            }
        }
    }
    map
}

pub fn find_ue_config_info(game: &Value) -> Value {
    let ini = locate_engine_ini(game);
    let exists = ini.as_ref().map(|p| p.is_file()).unwrap_or(false);
    let ro = ini.as_ref().and_then(|p| p.metadata().ok()).map(|m| m.permissions().readonly()).unwrap_or(false);
    let cur = ini.as_ref().map(|p| parse_current_cvars(p)).unwrap_or_default();
    json!({
        "found": exists,
        "engine_ini": ini.map(|p| p.to_string_lossy().to_string()).unwrap_or_default(),
        "engine_ini_exists": exists,
        "read_only": ro,
        "current_values": cur,
        "hardware": get_hardware_info(false),
        "categories": ue_categories(),
        "presets": ue_presets()
    })
}

pub fn apply_ue_tweaks(storage: &Storage, game: &Value, values: &Value, engine_ini_path: &str, read_only: bool) -> Value {
    let target = if !engine_ini_path.is_empty() {
        PathBuf::from(engine_ini_path)
    } else if let Some(p) = locate_engine_ini(game) {
        p
    } else {
        return json!({"ok": false, "error": "Could not locate Engine.ini — browse for it manually."});
    };

    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    let bak_dir = Path::new(install_dir).join(".antigravity_backup").join("ue_config");
    let _ = fs::create_dir_all(&bak_dir);
    let orig_bak = bak_dir.join(format!("{}.orig", target.file_name().unwrap_or_default().to_string_lossy()));
    if target.is_file() && !orig_bak.is_file() {
        let _ = fs::copy(&target, &orig_bak);
    }

    if let Ok(m) = target.metadata() {
        let mut perms = m.permissions();
        perms.set_readonly(false);
        let _ = fs::set_permissions(&target, perms);
    }

    let existing = fs::read_to_string(&target).unwrap_or_default();
    // Remove previous Kestrel/Antigravity block
    let mut cleaned = String::new();
    let mut skipping = false;
    for line in existing.lines() {
        if line.trim() == BLOCK_BEGIN { skipping = true; continue; }
        if line.trim() == BLOCK_END { skipping = false; continue; }
        if !skipping { cleaned.push_str(line); cleaned.push('\n'); }
    }

    let mut block_lines = Vec::new();
    if let Some(map) = values.as_object() {
        for (k, v) in map {
            let vs = v.as_str().map(String::from).unwrap_or_else(|| v.to_string());
            if !vs.trim().is_empty() {
                block_lines.push(format!("{}={}", k.trim(), vs.trim()));
            }
        }
    }
    let count = block_lines.len();
    if !cleaned.to_lowercase().contains("[systemsettings]") {
        cleaned.push_str("\n[SystemSettings]\n");
    }
    cleaned.push_str(BLOCK_BEGIN);
    cleaned.push('\n');
    for bl in block_lines {
        cleaned.push_str(&bl);
        cleaned.push('\n');
    }
    cleaned.push_str(BLOCK_END);
    cleaned.push('\n');

    if let Some(par) = target.parent() { let _ = fs::create_dir_all(par); }
    if let Err(e) = fs::write(&target, cleaned) {
        return json!({"ok": false, "error": e.to_string()});
    }
    if read_only {
        if let Ok(m) = target.metadata() {
            let mut perms = m.permissions();
            perms.set_readonly(true);
            let _ = fs::set_permissions(&target, perms);
        }
    }
    if let Some(gid) = game.get("id").and_then(|v| v.as_str()) {
        storage.update_game(gid, &json!({"flags": {"ue_tweaked": count > 0}}));
    }
    json!({"ok": true, "applied_count": count, "file": target.to_string_lossy()})
}

pub fn restore_ue_engine_ini(storage: &Storage, game: &Value, engine_ini_path: &str) -> Value {
    let target = if !engine_ini_path.is_empty() {
        PathBuf::from(engine_ini_path)
    } else if let Some(p) = locate_engine_ini(game) {
        p
    } else {
        return json!({"ok": false, "error": "Engine.ini not found."});
    };
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    let orig_bak = Path::new(install_dir)
        .join(".antigravity_backup")
        .join("ue_config")
        .join(format!("{}.orig", target.file_name().unwrap_or_default().to_string_lossy()));
    if !orig_bak.is_file() {
        return json!({"ok": false, "error": "No backup found for Engine.ini."});
    }
    if let Ok(m) = target.metadata() {
        let mut perms = m.permissions();
        perms.set_readonly(false);
        let _ = fs::set_permissions(&target, perms);
    }
    if let Err(e) = fs::copy(&orig_bak, &target) {
        return json!({"ok": false, "error": e.to_string()});
    }
    if let Some(gid) = game.get("id").and_then(|v| v.as_str()) {
        storage.update_game(gid, &json!({"flags": {"ue_tweaked": false}}));
    }
    json!({"ok": true})
}

pub fn toggle_ue_readonly(engine_ini_path: &str, read_only: bool) -> Value {
    let p = Path::new(engine_ini_path);
    if !p.is_file() { return json!({"ok": false, "error": "File not found."}); }
    match p.metadata() {
        Ok(m) => {
            let mut perms = m.permissions();
            perms.set_readonly(read_only);
            match fs::set_permissions(p, perms) {
                Ok(_) => json!({"ok": true, "read_only": read_only}),
                Err(e) => json!({"ok": false, "error": e.to_string()}),
            }
        }
        Err(e) => json!({"ok": false, "error": e.to_string()}),
    }
}
