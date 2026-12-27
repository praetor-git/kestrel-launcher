//! Thread-safe atomic JSON storage, separated user data dir, and default configuration.

use parking_lot_stub::Mutex;
use serde_json::{json, Map, Value};
use std::collections::HashSet;
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::time::{SystemTime, UNIX_EPOCH};
use uuid::Uuid;

pub const APP_NAME: &str = "Kestrel";
pub const APP_VERSION: &str = "1.2.1";
pub const APP_REPO_SLUG: &str = "praetor-git/kestrel-launcher";
pub const APP_REPO_URL: &str = "https://github.com/praetor-git/kestrel-launcher";

// Lightweight std::sync::Mutex wrapper to avoid an extra crate dependency
mod parking_lot_stub {
    pub use std::sync::Mutex;
}

pub fn now_unix() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0)
}

pub fn app_root() -> PathBuf {
    env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()))
        .unwrap_or_else(|| env::current_dir().unwrap_or_else(|_| PathBuf::from(".")))
}

pub fn resolve_data_dir() -> PathBuf {
    let root = app_root();
    if root.join("portable.flag").is_file() {
        return root.join("data");
    }
    let is_installed = root.join("installed.flag").is_file();
    let legacy = root.join("data");
    if !is_installed && legacy.join("library.json").is_file() {
        return legacy;
    }
    let target = env::var("LOCALAPPDATA")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .map(|la| PathBuf::from(la).join("Kestrel Launcher").join("data"))
        .unwrap_or_else(|| PathBuf::from(".").join("data"));

    // One-time non-destructive migration from legacy <app>/data/
    if is_installed && legacy.join("library.json").is_file() && !target.join("library.json").is_file() {
        let _ = copy_dir_non_destructive(&legacy, &target);
    }
    target
}

fn copy_dir_non_destructive(src: &Path, dst: &Path) -> std::io::Result<()> {
    fs::create_dir_all(dst)?;
    for entry in walkdir::WalkDir::new(src).into_iter().filter_map(|e| e.ok()) {
        let p = entry.path();
        let rel = match p.strip_prefix(src) {
            Ok(r) => r,
            Err(_) => continue,
        };
        let out = dst.join(rel);
        if p.is_dir() {
            let _ = fs::create_dir_all(&out);
        } else if !out.exists() {
            if let Some(par) = out.parent() {
                let _ = fs::create_dir_all(par);
            }
            let _ = fs::copy(p, &out);
        }
    }
    Ok(())
}

#[derive(Clone)]
pub struct AppPaths {
    pub app_root: PathBuf,
    pub data_dir: PathBuf,
    pub backups_dir: PathBuf,
    pub covers_dir: PathBuf,
    pub vault_dir: PathBuf,
    pub dlss_vault_dir: PathBuf,
    pub optiscaler_vault_dir: PathBuf,
    pub ranking_assets_dir: PathBuf,
    pub achievements_dir: PathBuf,
    pub logs_dir: PathBuf,
    pub sync_snapshots_dir: PathBuf,
    pub media_thumbs_dir: PathBuf,
    pub library_file: PathBuf,
    pub history_file: PathBuf,
    pub cloud_oauth_file: PathBuf,
}

impl AppPaths {
    pub fn new() -> Self {
        let root = app_root();
        let data = resolve_data_dir();
        let vault = data.join("vault");
        let p = Self {
            app_root: root,
            backups_dir: data.join("backups"),
            covers_dir: data.join("covers"),
            dlss_vault_dir: vault.join("dlss"),
            optiscaler_vault_dir: vault.join("optiscaler"),
            ranking_assets_dir: data.join("ranking_assets"),
            achievements_dir: data.join("achievements"),
            logs_dir: data.join("logs"),
            sync_snapshots_dir: data.join("sync_snapshots"),
            media_thumbs_dir: data.join("media_thumbs"),
            library_file: data.join("library.json"),
            history_file: data.join("history.json"),
            cloud_oauth_file: data.join("cloud_oauth.json"),
            vault_dir: vault,
            data_dir: data,
        };
        p.ensure_dirs();
        p
    }

    pub fn ensure_dirs(&self) {
        for d in [
            &self.data_dir,
            &self.backups_dir,
            &self.covers_dir,
            &self.vault_dir,
            &self.dlss_vault_dir,
            &self.optiscaler_vault_dir,
            &self.ranking_assets_dir,
            &self.achievements_dir,
            &self.logs_dir,
            &self.sync_snapshots_dir,
            &self.media_thumbs_dir,
        ] {
            let _ = fs::create_dir_all(d);
        }
    }
}

pub fn default_settings() -> Value {
    json!({
        "language": "en",
        "ui_mode": "detailed",
        "onboarding_completed": false,
        "theme": "obsidian",
        "custom_accent": "",
        "adaptive_accent": true,
        "motion": "full",
        "smooth_scroll": true,
        "ui_scale": 100,
        "roundness": "balanced",
        "show_hero": true,
        "show_card_badges": true,
        "show_card_playtime": true,
        "keep_sidebar_in_detail": true,
        "startup_view": "library",
        "view_mode": "grid",
        "card_size": "medium",
        "auto_backup_on_launch": true,
        "auto_backup_on_exit": true,
        "backup_retention": 15,
        "minimize_on_launch": false,
        "restore_on_exit": true,
        "close_action": "ask",
        "break_reminder_minutes": 0,
        "auto_fetch_covers": true,
        "auto_fetch_genres": true,
        "steamgriddb_api_key": "",
        "steam_api_key": "",
        "trophy_popups": true,
        "trophy_sound": true,
        "scan_folders": [],
        "media_folders": [],
        "optiscaler_source_path": "",
        "dlss_nr_source_path": "",
        "default_proxy_dll": "dxgi.dll",
        "opti_default_upscaler": "auto",
        "opti_default_enable_nr": true,
        "opti_default_include_fakenvapi": true,
        "opti_default_safe_dlaa": true,
        "opti_default_spoof_gpu": false,
        "opti_default_fsr4_nvidia": false,
        "opti_default_overlay_key": "Insert",
        "opti_auto_backup_before_install": true,
        "dlss_default_preset": 11,
        "dlss_default_backend": "auto",
        "dlss_auto_backup_dll": true,
        "dlss_prefer_latest_vault": true,
        "dlss_auto_rescan_after_swap": true,
        "auto_check_updates": true,
        "update_channel": "stable",
        "update_manifest_url": "",
        "update_github_repo": APP_REPO_SLUG,
        "cloud_sync": {
            "provider": "folder",
            "folder_path": "",
            "auto_sync": false,
            "include_saves": true,
            "include_achievements": true,
            "include_covers": true,
            "include_rankings": true,
            "include_dlss_vault": false,
            "last_sync_at": 0,
            "last_sync_dir": "",
            "last_sync_sha": "",
            "gdrive_client_id": "",
            "gdrive_client_secret": "",
            "gdrive_folder_id": ""
        },
        "window": {
            "width": 1340,
            "height": 840,
            "x": null,
            "y": null,
            "maximized": false
        },
        "sort_by": "last_played",
        "sidebar_collapsed": false
    })
}

pub fn default_rankings() -> Value {
    json!({
        "tier_lists": [{
            "id": "default_tier",
            "title": "My Games Tier List",
            "rows": [
                {"id": "s", "label": "S", "color": "#e05a65", "items": []},
                {"id": "a", "label": "A", "color": "#e68a4c", "items": []},
                {"id": "b", "label": "B", "color": "#d9b44a", "items": []},
                {"id": "c", "label": "C", "color": "#5aa87c", "items": []},
                {"id": "d", "label": "D", "color": "#4f8ec9", "items": []},
                {"id": "f", "label": "F", "color": "#7b6ea8", "items": []}
            ],
            "updated_at": 0
        }],
        "top_lists": [{
            "id": "default_top10",
            "title": "All-Time Top 10",
            "limit": 10,
            "items": [],
            "updated_at": 0
        }]
    })
}

pub fn default_library() -> Value {
    json!({
        "version": 3,
        "settings": default_settings(),
        "games": [],
        "collections": ["Favorites", "Action", "RPG", "Adventure", "Indie"],
        "collection_colors": {},
        "dlss_vault": [],
        "optiscaler_packages": [],
        "rankings": default_rankings()
    })
}

pub fn default_history() -> Value {
    json!({
        "version": 1,
        "sessions": []
    })
}

pub fn deep_merge(base: &Value, over: &Value) -> Value {
    match (base, over) {
        (Value::Object(bm), Value::Object(om)) => {
            let mut out = bm.clone();
            for (k, v) in om {
                if let Some(bv) = out.get(k) {
                    out.insert(k.clone(), deep_merge(bv, v));
                } else {
                    out.insert(k.clone(), v.clone());
                }
            }
            Value::Object(out)
        }
        (_, v) => v.clone(),
    }
}

fn load_json(path: &Path, default: Value) -> Value {
    if !path.is_file() {
        return default;
    }
    match fs::read_to_string(path) {
        Ok(txt) => match serde_json::from_str::<Value>(&txt) {
            Ok(v) if v.is_object() => v,
            _ => {
                let bak = path.with_extension(format!("corrupt.{}.json", now_unix() as u64));
                let _ = fs::copy(path, bak);
                default
            }
        },
        Err(_) => default,
    }
}

fn save_json_atomic(path: &Path, data: &Value) -> std::io::Result<()> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    let tmp = path.with_extension(format!("tmp.{}.{}", std::process::id(), Uuid::new_v4().simple()));
    let content = serde_json::to_vec_pretty(data).unwrap_or_else(|_| b"{}".to_vec());
    fs::write(&tmp, content)?;
    fs::rename(&tmp, path)?;
    Ok(())
}

struct StorageInner {
    library: Value,
    history: Value,
}

#[derive(Clone)]
pub struct Storage {
    pub paths: AppPaths,
    inner: Arc<Mutex<StorageInner>>,
}

impl Storage {
    pub fn new(paths: AppPaths) -> Self {
        paths.ensure_dirs();
        let lib = deep_merge(&default_library(), &load_json(&paths.library_file, default_library()));
        let hist = deep_merge(&default_history(), &load_json(&paths.history_file, default_history()));
        Self {
            paths,
            inner: Arc::new(Mutex::new(StorageInner {
                library: lib,
                history: hist,
            })),
        }
    }

    pub fn reload_from_disk(&self) {
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        g.library = deep_merge(&default_library(), &load_json(&self.paths.library_file, default_library()));
        g.history = deep_merge(&default_history(), &load_json(&self.paths.history_file, default_history()));
    }

    pub fn get_library(&self) -> Value {
        self.inner.lock().unwrap_or_else(|e| e.into_inner()).library.clone()
    }

    pub fn with_library<R>(&self, f: impl FnOnce(&Value) -> R) -> R {
        let g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        f(&g.library)
    }

    pub fn get_settings(&self) -> Value {
        self.inner
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .library
            .get("settings")
            .cloned()
            .unwrap_or_else(default_settings)
    }

    pub fn update_settings(&self, patch: &Value) -> Value {
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let cur = g.library.get("settings").cloned().unwrap_or_else(default_settings);
        let merged = deep_merge(&cur, patch);
        g.library["settings"] = merged.clone();
        let _ = save_json_atomic(&self.paths.library_file, &g.library);
        merged
    }

    pub fn get_games(&self) -> Vec<Value> {
        self.inner
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .library
            .get("games")
            .and_then(|v| v.as_array())
            .cloned()
            .unwrap_or_default()
    }

    pub fn get_game(&self, game_id: &str) -> Option<Value> {
        let g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        g.library
            .get("games")?
            .as_array()?
            .iter()
            .find(|x| x.get("id").and_then(|v| v.as_str()) == Some(game_id))
            .cloned()
    }

    pub fn find_game_by_exe(&self, exe_path: &str) -> Option<Value> {
        let target = exe_path.replace('/', "\\").to_lowercase();
        let g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        g.library
            .get("games")?
            .as_array()?
            .iter()
            .find(|x| {
                x.get("exe_path")
                    .and_then(|v| v.as_str())
                    .map(|p| p.replace('/', "\\").to_lowercase() == target)
                    .unwrap_or(false)
            })
            .cloned()
    }

    pub fn make_game_record(
        title: &str,
        exe_path: &str,
        install_dir: &str,
        engine: &str,
        engine_version: &str,
        steam_appid: &str,
        nexus_slug: &str,
        binary_dir: &str,
    ) -> Value {
        let id = Uuid::new_v4().simple().to_string()[..12].to_string();
        let parent = Path::new(exe_path)
            .parent()
            .map(|p| p.to_string_lossy().to_string())
            .unwrap_or_else(|| install_dir.to_string());
        let bin = if binary_dir.is_empty() { parent.clone() } else { binary_dir.to_string() };
        let nexus_url = if nexus_slug.is_empty() {
            String::new()
        } else {
            format!("https://www.nexusmods.com/{}/mods/", nexus_slug)
        };
        json!({
            "id": id,
            "title": title.trim(),
            "exe_path": exe_path,
            "install_dir": install_dir,
            "binary_dir": bin,
            "working_dir": parent,
            "launch_args": "",
            "run_as_admin": false,
            "engine": if engine.is_empty() { "Unknown" } else { engine },
            "engine_version": engine_version,
            "steam_appid": steam_appid,
            "nexus_slug": nexus_slug,
            "nexus_url": nexus_url,
            "favorite": false,
            "hidden": false,
            "collections": [],
            "genres": [],
            "developer": "",
            "release_year": "",
            "description": "",
            "tags": [],
            "notes": "",
            "rating": 0,
            "added_at": now_unix(),
            "last_played": 0,
            "playtime_sec": 0,
            "play_count": 0,
            "status": "Backlog",
            "save_paths": [],
            "auto_backup": true,
            "cover_path": "",
            "hero_path": "",
            "logo_path": "",
            "accent_color": "#58a6ff",
            "optiscaler": {
                "installed": false,
                "proxy_dll": "",
                "dlss_nr": false,
                "package_name": "",
                "installed_at": 0
            },
            "dlss_info": {
                "version": "",
                "product_version": "",
                "preset": ""
            },
            "flags": {
                "ca_disabled": false,
                "ue_tweaked": false
            }
        })
    }

    pub fn add_game(&self, game: Value) -> Value {
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(arr) = g.library.get_mut("games").and_then(|v| v.as_array_mut()) {
            arr.push(game.clone());
        }
        let _ = save_json_atomic(&self.paths.library_file, &g.library);
        game
    }

    pub fn update_game(&self, game_id: &str, patch: &Value) -> Option<Value> {
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let mut updated = None;
        if let Some(arr) = g.library.get_mut("games").and_then(|v| v.as_array_mut()) {
            for item in arr.iter_mut() {
                if item.get("id").and_then(|v| v.as_str()) == Some(game_id) {
                    let merged = deep_merge(item, patch);
                    *item = merged.clone();
                    updated = Some(merged);
                    break;
                }
            }
        }
        if updated.is_some() {
            let _ = save_json_atomic(&self.paths.library_file, &g.library);
        }
        updated
    }

    pub fn delete_game(&self, game_id: &str) -> bool {
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let mut removed = false;
        if let Some(arr) = g.library.get_mut("games").and_then(|v| v.as_array_mut()) {
            let before = arr.len();
            arr.retain(|x| x.get("id").and_then(|v| v.as_str()) != Some(game_id));
            removed = arr.len() != before;
        }
        if removed {
            let _ = save_json_atomic(&self.paths.library_file, &g.library);
        }
        removed
    }

    pub fn get_collections(&self) -> Vec<String> {
        self.inner
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .library
            .get("collections")
            .and_then(|v| v.as_array())
            .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
            .unwrap_or_default()
    }

    #[allow(dead_code)]
    pub fn get_collection_colors(&self) -> Value {
        self.inner
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .library
            .get("collection_colors")
            .cloned()
            .unwrap_or_else(|| json!({}))
    }

    pub fn add_collection(&self, name: &str, color: &str) -> Vec<String> {
        let clean = name.trim();
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        if !clean.is_empty() {
            let mut changed = false;
            if let Some(arr) = g.library.get_mut("collections").and_then(|v| v.as_array_mut()) {
                if !arr.iter().any(|x| x.as_str() == Some(clean)) {
                    arr.push(Value::String(clean.to_string()));
                    changed = true;
                }
            }
            if !color.is_empty() {
                if !g.library.get("collection_colors").map(|v| v.is_object()).unwrap_or(false) {
                    g.library["collection_colors"] = Value::Object(Map::new());
                }
                if let Some(m) = g.library.get_mut("collection_colors").and_then(|v| v.as_object_mut()) {
                    if m.get(clean).and_then(|v| v.as_str()) != Some(color) {
                        m.insert(clean.to_string(), Value::String(color.to_string()));
                        changed = true;
                    }
                }
            }
            if changed {
                let _ = save_json_atomic(&self.paths.library_file, &g.library);
            }
        }
        g.library
            .get("collections")
            .and_then(|v| v.as_array())
            .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
            .unwrap_or_default()
    }

    pub fn rename_collection(&self, old_name: &str, new_name: &str, color: Option<&str>) -> Value {
        let old_c = old_name.trim();
        let new_c = new_name.trim();
        if old_c.is_empty() || new_c.is_empty() {
            return json!({"ok": false, "error": "Folder name cannot be empty."});
        }
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let cols = match g.library.get_mut("collections").and_then(|v| v.as_array_mut()) {
            Some(c) => c,
            None => return json!({"ok": false, "error": "Collections missing."}),
        };
        let pos = match cols.iter().position(|x| x.as_str() == Some(old_c)) {
            Some(i) => i,
            None => return json!({"ok": false, "error": "Folder not found."}),
        };
        if new_c != old_c && cols.iter().any(|x| x.as_str() == Some(new_c)) {
            return json!({"ok": false, "error": format!("A folder named \"{}\" already exists.", new_c)});
        }
        cols[pos] = Value::String(new_c.to_string());
        let cols_out = cols.clone();

        if !g.library.get("collection_colors").map(|v| v.is_object()).unwrap_or(false) {
            g.library["collection_colors"] = Value::Object(Map::new());
        }
        let colors_out = if let Some(m) = g.library.get_mut("collection_colors").and_then(|v| v.as_object_mut()) {
            if new_c != old_c {
                if let Some(prev) = m.remove(old_c) {
                    m.insert(new_c.to_string(), prev);
                }
            }
            if let Some(c) = color {
                if c.is_empty() {
                    m.remove(new_c);
                } else {
                    m.insert(new_c.to_string(), Value::String(c.to_string()));
                }
            }
            Value::Object(m.clone())
        } else {
            json!({})
        };

        if new_c != old_c {
            if let Some(games) = g.library.get_mut("games").and_then(|v| v.as_array_mut()) {
                for gm in games.iter_mut() {
                    if let Some(gc) = gm.get_mut("collections").and_then(|v| v.as_array_mut()) {
                        let mut seen = HashSet::new();
                        let mut next = Vec::new();
                        for x in gc.iter() {
                            if let Some(s) = x.as_str() {
                                let mapped = if s == old_c { new_c } else { s };
                                if seen.insert(mapped.to_string()) {
                                    next.push(Value::String(mapped.to_string()));
                                }
                            }
                        }
                        *gc = next;
                    }
                }
            }
        }
        let _ = save_json_atomic(&self.paths.library_file, &g.library);
        json!({"ok": true, "collections": cols_out, "collection_colors": colors_out})
    }

    pub fn delete_collection(&self, name: &str) -> Value {
        let clean = name.trim();
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let cols_out = if let Some(cols) = g.library.get_mut("collections").and_then(|v| v.as_array_mut()) {
            if !cols.iter().any(|x| x.as_str() == Some(clean)) {
                return json!({"ok": false, "error": "Folder not found."});
            }
            cols.retain(|x| x.as_str() != Some(clean));
            cols.clone()
        } else {
            return json!({"ok": false, "error": "Folder not found."});
        };
        let colors_out = if let Some(m) = g.library.get_mut("collection_colors").and_then(|v| v.as_object_mut()) {
            m.remove(clean);
            Value::Object(m.clone())
        } else {
            json!({})
        };
        if let Some(games) = g.library.get_mut("games").and_then(|v| v.as_array_mut()) {
            for gm in games.iter_mut() {
                if let Some(gc) = gm.get_mut("collections").and_then(|v| v.as_array_mut()) {
                    gc.retain(|x| x.as_str() != Some(clean));
                }
            }
        }
        let _ = save_json_atomic(&self.paths.library_file, &g.library);
        json!({"ok": true, "collections": cols_out, "collection_colors": colors_out})
    }

    pub fn set_collection_games(&self, name: &str, game_ids: &[String]) -> Value {
        let clean = name.trim();
        let wanted: HashSet<&str> = game_ids.iter().map(|s| s.as_str()).collect();
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let exists = g
            .library
            .get("collections")
            .and_then(|v| v.as_array())
            .map(|a| a.iter().any(|x| x.as_str() == Some(clean)))
            .unwrap_or(false);
        if !exists {
            return json!({"ok": false, "error": "Folder not found."});
        }
        if let Some(games) = g.library.get_mut("games").and_then(|v| v.as_array_mut()) {
            for gm in games.iter_mut() {
                let id = gm.get("id").and_then(|v| v.as_str()).unwrap_or("");
                let should = wanted.contains(id);
                if !gm.get("collections").map(|v| v.is_array()).unwrap_or(false) {
                    gm["collections"] = Value::Array(Vec::new());
                }
                if let Some(gc) = gm.get_mut("collections").and_then(|v| v.as_array_mut()) {
                    let has = gc.iter().any(|x| x.as_str() == Some(clean));
                    if should && !has {
                        gc.push(Value::String(clean.to_string()));
                    } else if has && !should {
                        gc.retain(|x| x.as_str() != Some(clean));
                    }
                }
            }
        }
        let _ = save_json_atomic(&self.paths.library_file, &g.library);
        json!({"ok": true})
    }

    pub fn get_dlss_vault(&self) -> Vec<Value> {
        self.inner
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .library
            .get("dlss_vault")
            .and_then(|v| v.as_array())
            .cloned()
            .unwrap_or_default()
    }

    pub fn set_dlss_vault(&self, items: Vec<Value>) {
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        g.library["dlss_vault"] = Value::Array(items);
        let _ = save_json_atomic(&self.paths.library_file, &g.library);
    }

    pub fn get_optiscaler_packages(&self) -> Vec<Value> {
        self.inner
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .library
            .get("optiscaler_packages")
            .and_then(|v| v.as_array())
            .cloned()
            .unwrap_or_default()
    }

    pub fn set_optiscaler_packages(&self, items: Vec<Value>) {
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        g.library["optiscaler_packages"] = Value::Array(items);
        let _ = save_json_atomic(&self.paths.library_file, &g.library);
    }

    pub fn get_rankings(&self) -> Value {
        self.inner
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .library
            .get("rankings")
            .cloned()
            .unwrap_or_else(default_rankings)
    }

    pub fn set_rankings(&self, rankings: Value) -> Value {
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        g.library["rankings"] = rankings.clone();
        let _ = save_json_atomic(&self.paths.library_file, &g.library);
        rankings
    }

    pub fn get_history(&self, game_id: Option<&str>, limit: usize) -> Vec<Value> {
        let g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let sessions = match g.history.get("sessions").and_then(|v| v.as_array()) {
            Some(s) => s,
            None => return Vec::new(),
        };
        sessions
            .iter()
            .rev()
            .filter(|s| match game_id {
                Some(id) if !id.is_empty() => s.get("game_id").and_then(|v| v.as_str()) == Some(id),
                _ => true,
            })
            .take(limit)
            .cloned()
            .collect()
    }

    pub fn add_session(&self, session: Value) {
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let gid = session.get("game_id").and_then(|v| v.as_str()).unwrap_or("").to_string();
        let dur = session.get("duration_sec").and_then(|v| v.as_i64()).unwrap_or(0);
        let ended = session.get("ended_at").cloned().unwrap_or(json!(now_unix()));
        if let Some(arr) = g.history.get_mut("sessions").and_then(|v| v.as_array_mut()) {
            arr.push(session);
        }
        if let Some(games) = g.library.get_mut("games").and_then(|v| v.as_array_mut()) {
            for gm in games.iter_mut() {
                if gm.get("id").and_then(|v| v.as_str()) == Some(&gid) {
                    let pt = gm.get("playtime_sec").and_then(|v| v.as_i64()).unwrap_or(0) + dur;
                    let pc = gm.get("play_count").and_then(|v| v.as_i64()).unwrap_or(0) + 1;
                    gm["playtime_sec"] = json!(pt);
                    gm["play_count"] = json!(pc);
                    gm["last_played"] = ended;
                    if gm.get("status").and_then(|v| v.as_str()) == Some("Backlog") {
                        gm["status"] = json!("Playing");
                    }
                    break;
                }
            }
        }
        let _ = save_json_atomic(&self.paths.history_file, &g.history);
        let _ = save_json_atomic(&self.paths.library_file, &g.library);
    }

    pub fn export_bundle(&self, target_path: &Path) -> Value {
        let g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let count = g.library.get("games").and_then(|v| v.as_array()).map(|a| a.len()).unwrap_or(0);
        let payload = json!({
            "app": "Kestrel Launcher",
            "version": APP_VERSION,
            "exported_at": now_unix(),
            "library": g.library,
            "history": g.history
        });
        match save_json_atomic(target_path, &payload) {
            Ok(_) => json!({"ok": true, "path": target_path.to_string_lossy(), "games": count}),
            Err(e) => json!({"ok": false, "error": e.to_string()}),
        }
    }

    pub fn import_bundle(&self, source_path: &Path) -> Value {
        let txt = match fs::read_to_string(source_path) {
            Ok(t) => t,
            Err(e) => return json!({"ok": false, "error": e.to_string()}),
        };
        let payload: Value = match serde_json::from_str(&txt) {
            Ok(v) => v,
            Err(e) => return json!({"ok": false, "error": e.to_string()}),
        };
        if !payload.get("library").map(|v| v.is_object()).unwrap_or(false) {
            return json!({"ok": false, "error": "Invalid Kestrel export file."});
        }
        let mut g = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        if self.paths.library_file.is_file() {
            let stamp = chrono::Local::now().format("%Y%m%d_%H%M%S");
            let _ = fs::copy(
                &self.paths.library_file,
                self.paths.data_dir.join(format!("library.pre_import_{}.json", stamp)),
            );
        }
        g.library = deep_merge(&default_library(), &payload["library"]);
        if let Some(h) = payload.get("history") {
            if h.is_object() {
                g.history = deep_merge(&default_history(), h);
            }
        }
        let _ = save_json_atomic(&self.paths.library_file, &g.library);
        let _ = save_json_atomic(&self.paths.history_file, &g.history);
        let count = g.library.get("games").and_then(|v| v.as_array()).map(|a| a.len()).unwrap_or(0);
        json!({"ok": true, "games": count})
    }
}
