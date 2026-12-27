//! Fast parallel DRM-free game scanner, engine detector, title cleaner, and Steam AppID extractor.

use once_cell::sync::Lazy;
use rayon::prelude::*;
use regex::Regex;
use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};
use walkdir::WalkDir;

use crate::nexus::slugify_title;

const IGNORED_DIRS: &[&str] = &[
    "_commonredist", "commonredist", "directx", "vcredist", "redist", "redistributable",
    "dotnet", "mono", "installer", "installers", "uninstall", "support", "extras",
    "bonus", "soundtrack", "artbook", "wallpaper", "wallpapers", ".antigravity_backup",
    "engine", "crashreport", "easyanticheat", "battleye", "shadercache",
];

const IGNORED_EXE_SUBSTR: &[&str] = &[
    "unins", "setup", "redist", "vcredist", "dxsetup", "dotnet", "crash", "reporter",
    "launcher", "updater", "patcher", "helper", "config", "benchmark", "editor",
    "unitycrashhandler", "ueprereq", "easyanticheat", "battleye", "touchup", "activation",
    "cleanup", "sendrpt", "webhelper", "cefprocess", "7z",
];

static VER_STRIP: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)\b(v\d+(\.\d+)+|\d+\.\d+(\.\d+)+|build\s*\d+|gog|fitgirl|dodi|codex|rune|tenoke|flt|empress|elamigos|repack|portable|deluxe|goty|edition|x64|win64)\b").unwrap());
static MULTI_SPACE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\s+").unwrap());
static APPID_INI: Lazy<Regex> = Lazy::new(|| Regex::new(r#"(?im)^\s*(?:RealAppId|AppId|AppID|id)\s*=\s*"?(\d{3,10})"?"#).unwrap());

pub fn clean_game_title(raw: &str) -> String {
    let mut s = VER_STRIP.replace_all(raw, " ").to_string();
    s = s.replace(['.', '_', '-'], " ");
    let clean = MULTI_SPACE.replace_all(s.trim(), " ").trim().to_string();
    if clean.is_empty() { raw.trim().to_string() } else { clean }
}

pub fn extract_steam_appid(dir: &Path) -> String {
    for rel in [
        "steam_appid.txt",
        "steam_settings/steam_appid.txt",
        "Engine/Binaries/ThirdParty/Steamworks/Steamv157/Win64/steam_appid.txt",
    ] {
        let p = dir.join(rel);
        if p.is_file() {
            if let Ok(t) = fs::read_to_string(&p) {
                let id = t.trim().lines().next().unwrap_or("").trim();
                if id.len() >= 3 && id.len() <= 10 && id.chars().all(|c| c.is_ascii_digit()) {
                    return id.to_string();
                }
            }
        }
    }
    for e in WalkDir::new(dir).max_depth(4).into_iter().filter_map(|e| e.ok()) {
        if !e.file_type().is_file() {
            continue;
        }
        let name = e.file_name().to_string_lossy().to_lowercase();
        if name == "steam_appid.txt" {
            if let Ok(t) = fs::read_to_string(e.path()) {
                let id = t.trim().chars().take_while(|c| c.is_ascii_digit()).collect::<String>();
                if id.len() >= 3 && id.len() <= 10 {
                    return id;
                }
            }
        } else if matches!(
            name.as_str(),
            "steam_emu.ini" | "codex.ini" | "tenoke.ini" | "flt.ini" | "cream_api.ini" | "smartsteamemu.ini"
        ) {
            if let Ok(t) = fs::read_to_string(e.path()) {
                if let Some(cap) = APPID_INI.captures(&t) {
                    return cap[1].to_string();
                }
            }
        }
    }
    String::new()
}

pub fn detect_engine(dir: &Path) -> (String, String) {
    let mut has_ue = false;
    let mut has_unity = false;
    let mut has_re = false;
    let mut has_red = false;
    let mut has_creation = false;
    let mut has_godot = false;

    for e in WalkDir::new(dir).max_depth(4).into_iter().filter_map(|e| e.ok()) {
        let name = e.file_name().to_string_lossy().to_lowercase();
        if name.ends_with("-win64-shipping.exe") || name == "ue4game.exe" || name == "ue5game.exe" {
            has_ue = true;
        } else if name == "unityplayer.dll" || name == "gameassembly.dll" {
            has_unity = true;
        } else if name.ends_with(".pak") && e.metadata().map(|m| m.len()).unwrap_or(0) > 10 * 1024 * 1024 {
            if e.path().to_string_lossy().to_lowercase().contains("paks") {
                has_ue = true;
            }
        } else if name == "re_chunk_000.pak" {
            has_re = true;
        } else if name == "red4ext" || name == "cyberpunk2077.exe" || name.ends_with(".archive") {
            has_red = true;
        } else if name.ends_with(".esm") && e.path().to_string_lossy().to_lowercase().contains("data") {
            has_creation = true;
        } else if name.ends_with(".pck") && e.metadata().map(|m| m.len()).unwrap_or(0) > 5 * 1024 * 1024 {
            has_godot = true;
        }
    }
    if has_ue {
        // Distinguish UE5 vs UE4 heuristically
        let is_ue5 = WalkDir::new(dir)
            .max_depth(5)
            .into_iter()
            .filter_map(|e| e.ok())
            .any(|e| {
                let n = e.file_name().to_string_lossy().to_lowercase();
                n.ends_with(".ucas") || n.ends_with(".utoc")
            });
        let ver = if is_ue5 { "5".to_string() } else { "4".to_string() };
        ("Unreal Engine".to_string(), ver)
    } else if has_unity {
        ("Unity".to_string(), String::new())
    } else if has_re {
        ("RE Engine".to_string(), String::new())
    } else if has_red {
        ("REDengine".to_string(), String::new())
    } else if has_creation {
        ("Creation Engine".to_string(), String::new())
    } else if has_godot {
        ("Godot".to_string(), String::new())
    } else {
        ("Unknown".to_string(), String::new())
    }
}

pub fn find_game_executables(dir: &Path) -> Vec<Value> {
    let mut shipping = Vec::new();
    let mut ship_dir = Vec::new();
    let mut normal = Vec::new();
    let mut non_ship_release = Vec::new();

    for e in WalkDir::new(dir)
        .max_depth(5)
        .into_iter()
        .filter_entry(|ent| {
            let n = ent.file_name().to_string_lossy().to_lowercase();
            !IGNORED_DIRS.contains(&n.as_str())
        })
        .filter_map(|e| e.ok())
    {
        if !e.file_type().is_file() {
            continue;
        }
        let name = e.file_name().to_string_lossy().to_lowercase();
        if !name.ends_with(".exe") {
            continue;
        }
        let sz = e.metadata().map(|m| m.len()).unwrap_or(0);
        if sz < 120 * 1024 {
            continue;
        }
        if IGNORED_EXE_SUBSTR.iter().any(|bad| name.contains(bad)) {
            continue;
        }
        let p = e.path().to_path_buf();
        let path_low = p.to_string_lossy().to_lowercase().replace('/', "\\");
        if name.contains("shipping") {
            shipping.push((sz, p));
        } else if path_low.contains("\\ship\\") {
            ship_dir.push((sz, p));
        } else if path_low.contains("\\release\\") {
            non_ship_release.push((sz, p));
        } else {
            normal.push((sz, p));
        }
    }

    let title_low = clean_game_title(dir.file_name().and_then(|n| n.to_str()).unwrap_or("")).to_lowercase();
    let title_tokens: Vec<&str> = title_low.split(|c: char| !c.is_ascii_alphanumeric()).filter(|t| t.len() >= 3).collect();
    let score_pair = |(sz, p): &(u64, PathBuf)| -> (usize, u64) {
        let stem = p.file_stem().and_then(|s| s.to_str()).unwrap_or("").to_lowercase();
        let hits = title_tokens.iter().filter(|t| stem.contains(*t)).count();
        (hits, *sz)
    };
    shipping.sort_by(|a, b| score_pair(b).cmp(&score_pair(a)));
    ship_dir.sort_by(|a, b| score_pair(b).cmp(&score_pair(a)));
    normal.sort_by(|a, b| score_pair(b).cmp(&score_pair(a)));
    non_ship_release.sort_by(|a, b| score_pair(b).cmp(&score_pair(a)));

    let mut combined: Vec<(u64, PathBuf)> = shipping;
    combined.extend(ship_dir);
    combined.extend(normal);
    combined.extend(non_ship_release);
    combined
        .into_iter()
        .take(25)
        .map(|(sz, p)| {
            let rel = p.strip_prefix(dir).map(|r| r.to_string_lossy().replace('\\', "/")).unwrap_or_default();
            json!({
                "path": p.to_string_lossy(),
                "name": p.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default(),
                "rel_path": rel,
                "size_mb": ((sz as f64 / (1024.0 * 1024.0)) * 100.0).round() / 100.0
            })
        })
        .collect()
}

pub fn analyze_game_folder(dir: &Path) -> Option<Value> {
    if !dir.is_dir() {
        return None;
    }
    let exes = find_game_executables(dir);
    let primary = exes.first()?;
    let exe_path = primary.get("path")?.as_str()?.to_string();
    let binary_dir = Path::new(&exe_path)
        .parent()
        .map(|p| p.to_string_lossy().to_string())
        .unwrap_or_else(|| dir.to_string_lossy().to_string());
    let folder_name = dir
        .file_name()
        .map(|n| n.to_string_lossy().to_string())
        .unwrap_or_else(|| "Game".to_string());
    let title = clean_game_title(&folder_name);
    let (engine, engine_ver) = detect_engine(dir);
    let appid = extract_steam_appid(dir);
    let slug = slugify_title(&title);

    Some(json!({
        "title": title,
        "exe_path": exe_path,
        "install_dir": dir.to_string_lossy(),
        "binary_dir": binary_dir,
        "engine": engine,
        "engine_version": engine_ver,
        "steam_appid": appid,
        "nexus_slug": slug,
        "candidate_count": exes.len()
    }))
}

pub fn scan_library_root(root: &Path) -> Vec<Value> {
    if !root.is_dir() {
        return Vec::new();
    }
    let subdirs: Vec<PathBuf> = fs::read_dir(root)
        .ok()
        .map(|rd| {
            rd.filter_map(|e| e.ok())
                .map(|e| e.path())
                .filter(|p| {
                    if !p.is_dir() {
                        return false;
                    }
                    let n = p.file_name().map(|x| x.to_string_lossy().to_lowercase()).unwrap_or_default();
                    !IGNORED_DIRS.contains(&n.as_str()) && !n.starts_with('.')
                })
                .collect()
        })
        .unwrap_or_default();

    // Parallel scan across all CPU cores with rayon!
    let mut found: Vec<Value> = subdirs
        .par_iter()
        .filter_map(|d| analyze_game_folder(d))
        .collect();
    found.sort_by(|a, b| {
        let ta = a.get("title").and_then(|v| v.as_str()).unwrap_or("").to_lowercase();
        let tb = b.get("title").and_then(|v| v.as_str()).unwrap_or("").to_lowercase();
        ta.cmp(&tb)
    });
    found
}
