//! Multi-engine config scanner and post-processing override center (spotlights Chromatic Aberration!).

use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};
use walkdir::WalkDir;

use crate::storage::Storage;

const CFG_EXTS: &[&str] = &["ini", "cfg", "xml", "json"];

struct FxSpec {
    id: &'static str,
    title: &'static str,
    desc: &'static str,
    highlight: bool,
    keys: &'static [&'static str],
    ue_cvar: &'static str,
}

const FX_SPECS: &[FxSpec] = &[
    FxSpec {
        id: "chromatic_aberration",
        title: "Chromatic Aberration",
        desc: "RGB color-fringing on screen edges — often hidden with no in-game toggle.",
        highlight: true,
        keys: &["chromaticaberration", "r.scenecolorfringequality", "r.scenecolorfringe.max", "bchromaticaberration", "chromatic_aberration"],
        ue_cvar: "r.SceneColorFringeQuality",
    },
    FxSpec {
        id: "film_grain",
        title: "Film Grain",
        desc: "Synthetic noise overlay reducing clarity and increasing compression artifacts.",
        highlight: false,
        keys: &["filmgrain", "r.tonemapper.grainquantization", "r.filmgrain", "grainamount"],
        ue_cvar: "r.Tonemapper.GrainQuantization",
    },
    FxSpec {
        id: "motion_blur",
        title: "Motion Blur",
        desc: "Camera/object blur smear during fast turns.",
        highlight: false,
        keys: &["motionblur", "r.motionblurquality", "bmotionblur"],
        ue_cvar: "r.MotionBlurQuality",
    },
    FxSpec {
        id: "lens_flare",
        title: "Lens Flare",
        desc: "Screen glare rings and bloom streaks from bright light sources.",
        highlight: false,
        keys: &["lensflare", "r.defaultfeature.lensflare", "blensflare"],
        ue_cvar: "r.DefaultFeature.LensFlare",
    },
    FxSpec {
        id: "vignette",
        title: "Vignette",
        desc: "Darkened corner shading around the screen border.",
        highlight: false,
        keys: &["vignette", "r.tonemapper.quality", "bvignette"],
        ue_cvar: "r.Tonemapper.Quality",
    },
    FxSpec {
        id: "depth_of_field",
        title: "Depth of Field",
        desc: "Background blur simulating shallow camera focus.",
        highlight: false,
        keys: &["depthoffield", "r.depthoffieldquality", "bdepthoffield"],
        ue_cvar: "r.DepthOfFieldQuality",
    },
];

pub fn discover_config_files(game: &Value) -> Vec<Value> {
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    if install_dir.is_empty() { return Vec::new(); }
    let mut files = Vec::new();
    let skip = [".antigravity_backup", "logs", "log", "crashes", "cache", "shadercache"];

    for e in WalkDir::new(install_dir)
        .max_depth(5)
        .into_iter()
        .filter_entry(|ent| !skip.contains(&ent.file_name().to_string_lossy().to_lowercase().as_str()))
        .filter_map(|e| e.ok())
    {
        if !e.file_type().is_file() { continue; }
        let ext = e.path().extension().and_then(|x| x.to_str()).unwrap_or("").to_lowercase();
        if !CFG_EXTS.contains(&ext.as_str()) { continue; }
        let sz = e.metadata().map(|m| m.len()).unwrap_or(0);
        if sz == 0 || sz > 2 * 1024 * 1024 { continue; }
        let name = e.file_name().to_string_lossy().to_string();
        let low = name.to_lowercase();
        if low.contains("manifest") || low.contains("package") || low.contains("steam") { continue; }
        files.push(json!({
            "name": name,
            "path": e.path().to_string_lossy(),
            "source": "Game Folder",
            "size_kb": ((sz as f64 / 1024.0) * 10.0).round() / 10.0
        }));
    }
    files.truncate(60);
    files
}

pub fn scan_post_processing(game: &Value) -> Value {
    let files = discover_config_files(game);
    let is_ue = game.get("engine").and_then(|v| v.as_str()).map(|s| s.to_lowercase().contains("unreal")).unwrap_or(false);
    let mut effects = Vec::new();

    for spec in FX_SPECS {
        let mut matches = Vec::new();
        let mut state = "unknown";
        for f in &files {
            let p_str = f.get("path").and_then(|v| v.as_str()).unwrap_or("");
            let fnm = f.get("name").and_then(|v| v.as_str()).unwrap_or("");
            if let Ok(txt) = fs::read_to_string(p_str) {
                for (li, line) in txt.lines().enumerate() {
                    let s = line.trim();
                    if s.is_empty() || s.starts_with(';') || s.starts_with('#') { continue; }
                    if let Some((k, v)) = s.split_once('=').or_else(|| s.split_once(':')) {
                        let kl = k.trim().trim_matches('"').to_lowercase();
                        let vl = v.trim().trim_matches(&['"', ',', ' '][..]).to_lowercase();
                        if spec.keys.iter().any(|sk| kl == *sk) {
                            let is_off = matches!(vl.as_str(), "0" | "0.0" | "false" | "off");
                            state = if is_off { "off" } else { "on" };
                            matches.push(json!({
                                "file": p_str,
                                "file_name": fnm,
                                "line": li + 1,
                                "key": k.trim(),
                                "value": v.trim()
                            }));
                        }
                    }
                }
            }
        }
        effects.push(json!({
            "id": spec.id,
            "title": spec.title,
            "desc": spec.desc,
            "highlight": spec.highlight,
            "state": state,
            "can_inject_ue": is_ue,
            "matches": matches
        }));
    }

    json!({
        "files": files,
        "effects": effects,
        "is_ue": is_ue
    })
}

fn backup_config_file(game: &Value, file_path: &Path) {
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    if install_dir.is_empty() { return; }
    let bdir = Path::new(install_dir).join(".antigravity_backup").join("configs");
    let _ = fs::create_dir_all(&bdir);
    let fname = file_path.file_name().unwrap_or_default().to_string_lossy();
    let dst = bdir.join(format!("{}.orig", fname));
    if !dst.is_file() && file_path.is_file() {
        let _ = fs::copy(file_path, dst);
    }
}

pub fn apply_post_fx_changes(storage: &Storage, game: &Value, effect_ids: &[String], disable: bool, inject_ue: bool) -> Value {
    let scan = scan_post_processing(game);
    let mut changed = 0usize;
    let target_val = if disable { "0" } else { "1" };

    if let Some(effects) = scan.get("effects").and_then(|v| v.as_array()) {
        for eff in effects {
            let eid = eff.get("id").and_then(|v| v.as_str()).unwrap_or("");
            if !effect_ids.iter().any(|x| x == eid) { continue; }
            if let Some(matches) = eff.get("matches").and_then(|v| v.as_array()) {
                for m in matches {
                    let fp = Path::new(m.get("file").and_then(|v| v.as_str()).unwrap_or(""));
                    let key = m.get("key").and_then(|v| v.as_str()).unwrap_or("");
                    if !fp.is_file() || key.is_empty() { continue; }
                    backup_config_file(game, fp);
                    if let Ok(txt) = fs::read_to_string(fp) {
                        let new_lines: Vec<String> = txt.lines().map(|ln| {
                            if let Some((k, v)) = ln.split_once('=') {
                                if k.trim().eq_ignore_ascii_case(key) {
                                    changed += 1;
                                    let vl = v.trim().to_lowercase();
                                    let rep = if vl == "true" || vl == "false" {
                                        if disable { "false" } else { "true" }
                                    } else { target_val };
                                    return format!("{}={}", k.trim(), rep);
                                }
                            }
                            ln.to_string()
                        }).collect();
                        let _ = fs::write(fp, new_lines.join("\n"));
                    }
                }
            }
        }
    }

    if changed == 0 && inject_ue && scan.get("is_ue").and_then(|v| v.as_bool()).unwrap_or(false) {
        let mut vals = serde_json::Map::new();
        for spec in FX_SPECS {
            if effect_ids.iter().any(|x| x == spec.id) {
                vals.insert(spec.ue_cvar.into(), json!(target_val));
                changed += 1;
            }
        }
        if !vals.is_empty() {
            let _ = crate::ue_tweaker::apply_ue_tweaks(storage, game, &Value::Object(vals), "", false);
        }
    }

    if effect_ids.iter().any(|x| x == "chromatic_aberration") {
        if let Some(gid) = game.get("id").and_then(|v| v.as_str()) {
            storage.update_game(gid, &json!({"flags": {"ca_disabled": disable && changed > 0}}));
        }
    }
    json!({"ok": true, "count": changed})
}

pub fn read_raw_config(file_path: &str) -> Value {
    let p = Path::new(file_path);
    if !p.is_file() { return json!({"ok": false, "error": "Config file not found."}); }
    match fs::read_to_string(p) {
        Ok(c) => json!({"ok": true, "path": file_path, "content": c}),
        Err(e) => json!({"ok": false, "error": e.to_string()}),
    }
}

pub fn save_raw_config(game: &Value, file_path: &str, content: &str) -> Value {
    let p = Path::new(file_path);
    backup_config_file(game, p);
    match fs::write(p, content) {
        Ok(_) => json!({"ok": true}),
        Err(e) => json!({"ok": false, "error": e.to_string()}),
    }
}

pub fn restore_config_backup(game: &Value, file_path: &str) -> Value {
    let p = PathBuf::from(file_path);
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    let fname = p.file_name().unwrap_or_default().to_string_lossy();
    let bak = Path::new(install_dir).join(".antigravity_backup").join("configs").join(format!("{}.orig", fname));
    if !bak.is_file() { return json!({"ok": false, "error": "No original backup found for this config file."}); }
    match fs::copy(&bak, &p) {
        Ok(_) => json!({"ok": true}),
        Err(e) => json!({"ok": false, "error": e.to_string()}),
    }
}
