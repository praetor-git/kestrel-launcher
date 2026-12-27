//! Save path discovery (including C:\Users\Public\Documents!), SHA-256 deduplicated ZIP backups, restore & cached stats.

use once_cell::sync::Lazy;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::HashSet;
use std::env;
use std::fs::{self, File};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::{Instant, UNIX_EPOCH};
use uuid::Uuid;
use walkdir::WalkDir;
use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, ZipArchive, ZipWriter};

use crate::storage::{now_unix, AppPaths};

const SKIP_DIRS: &[&str] = &[
    "temp", "cache", "caches", "shadercache", "shaders", "pipelinecache",
    "logs", "log", "crashes", "crashreport", "crashreports", "crashdumps",
    "webcache", "gpucache", "code cache", "blob_storage", "metrics",
    "microsoft", "google", "mozilla", "nvidia", "nvidia corporation", "amd",
    "intel", "adobe", "packages", "discord", "spotify", "slack", "vscode",
    "antigravity", "kestrel", "edge", "chrome", "brave", "opera", "firefox",
    "pip", "npm", "python", "jetbrains", "windows", "internet explorer", "downloads",
];

const EMU_CONTAINERS: &[&str] = &[
    "steam", "codex", "rune", "empress", "flt", "tenoke", "fairlight", "skidrow",
    "plaza", "goldberg steamemu saves", "gse saves", "cpy_saves", "rld!", "orbit",
    "uplay", "ubisoft", "socialclub", "rockstar games", "epic", "gog", "onlinefix",
    "smartsteamemu", "ali213", "3dmgame", "razor1911", "hoodlum", "reloaded",
];

static STATS_CACHE: Lazy<Mutex<(Option<Instant>, Option<Value>)>> = Lazy::new(|| Mutex::new((None, None)));

pub fn invalidate_backup_stats_cache() {
    if let Ok(mut c) = STATS_CACHE.lock() {
        c.0 = None;
        c.1 = None;
    }
}

fn compact(s: &str) -> String {
    s.chars().filter(|c| c.is_ascii_alphanumeric()).flat_map(|c| c.to_lowercase()).collect()
}

fn tokenize(s: &str) -> Vec<String> {
    s.split(|c: char| !c.is_ascii_alphanumeric())
        .map(|w| w.to_lowercase())
        .filter(|w| w.len() >= 2 && !matches!(w.as_str(), "the" | "of" | "and" | "for" | "to" | "in" | "edition" | "definitive" | "remastered" | "goty"))
        .collect()
}

fn get_search_roots() -> Vec<(&'static str, PathBuf)> {
    let mut roots = Vec::new();
    let home = PathBuf::from(env::var("USERPROFILE").unwrap_or_else(|_| ".".to_string()));
    let pub_docs = PathBuf::from(r"C:\Users\Public\Documents");
    if pub_docs.is_dir() {
        roots.push(("Public Documents", pub_docs));
    }
    if let Ok(p) = env::var("LOCALAPPDATA") {
        let pb = PathBuf::from(p);
        if pb.is_dir() { roots.push(("AppData\\Local", pb)); }
    }
    if let Ok(p) = env::var("APPDATA") {
        let pb = PathBuf::from(p);
        if pb.is_dir() { roots.push(("AppData\\Roaming", pb)); }
    }
    let locallow = home.join("AppData").join("LocalLow");
    if locallow.is_dir() { roots.push(("AppData\\LocalLow", locallow)); }
    let docs = home.join("Documents");
    let my_games = docs.join("My Games");
    if docs.is_dir() { roots.push(("Documents", docs)); }
    if my_games.is_dir() { roots.push(("My Games", my_games)); }
    let saved = home.join("Saved Games");
    if saved.is_dir() { roots.push(("Saved Games", saved)); }
    roots
}

fn dir_stats(dir: &Path) -> (usize, u64, f64) {
    let mut count = 0usize;
    let mut bytes = 0u64;
    let mut newest = 0f64;
    for e in WalkDir::new(dir).max_depth(4).into_iter().filter_map(|e| e.ok()) {
        if e.file_type().is_file() {
            if let Ok(m) = e.metadata() {
                count += 1;
                bytes += m.len();
                if let Ok(mt) = m.modified() {
                    if let Ok(d) = mt.duration_since(UNIX_EPOCH) {
                        newest = newest.max(d.as_secs_f64());
                    }
                }
            }
        }
    }
    (count, bytes, newest)
}

fn score_candidate(cand: &Path, root: &Path, src_label: &str, title: &str, exe_stem: &str, appid: &str) -> (i32, &'static str) {
    let name = cand.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
    let name_low = name.to_lowercase();
    let name_cmp = compact(&name);
    let title_cmp = compact(title);
    let exe_cmp = compact(exe_stem);
    let rel = cand.strip_prefix(root).map(|r| r.to_string_lossy().replace('\\', "/")).unwrap_or_default();
    let rel_low = rel.to_lowercase();
    let mut score = 0i32;
    let mut reason = "";

    if !appid.is_empty() && name == appid {
        score += 130;
        reason = "Steam AppID match";
    } else if !appid.is_empty() && rel.split('/').any(|p| p == appid) {
        score += 75;
        reason = "Inside Steam AppID folder";
    }

    if title_cmp.len() >= 3 {
        if name_cmp == title_cmp {
            score += 110;
            reason = "Exact title match";
        } else if name_cmp.contains(&title_cmp) || (name_cmp.len() >= 5 && title_cmp.contains(&name_cmp)) {
            score += 75;
            reason = "Title match";
        } else {
            let toks = tokenize(title);
            if !toks.is_empty() {
                let ov = toks.iter().filter(|t| name_low.contains(t.as_str()) || rel_low.contains(t.as_str())).count();
                let ratio = ov as f32 / toks.len() as f32;
                if ratio >= 0.75 && ov >= 1 {
                    score += (60.0 + 25.0 * ratio) as i32;
                    reason = "Strong keyword match";
                } else if ov >= 2 {
                    score += 48;
                    reason = "Keyword match";
                }
            }
        }
    }

    if exe_cmp.len() >= 4 && score < 80 && (name_cmp == exe_cmp || name_cmp.contains(&exe_cmp)) {
        score += 72;
        reason = "Executable name match";
    }

    if score > 0 {
        if cand.join("Saved").join("SaveGames").is_dir() {
            score += 20;
        } else if matches!(name_low.as_str(), "savegames" | "saves" | "save") {
            score += 18;
        }
        if src_label == "Public Documents" {
            score += 20;
            if reason.is_empty() { reason = "Public Documents save"; }
        }
    }
    (score, reason)
}

pub fn discover_save_paths(game: &Value) -> Vec<Value> {
    let title = game.get("title").and_then(|v| v.as_str()).unwrap_or("");
    let exe_path = game.get("exe_path").and_then(|v| v.as_str()).unwrap_or("");
    let exe_stem = Path::new(exe_path).file_stem().and_then(|s| s.to_str()).unwrap_or("");
    let appid = game.get("steam_appid").and_then(|v| v.as_str()).unwrap_or("");
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");

    let mut found = Vec::new();
    let mut seen = HashSet::new();

    for (label, root) in get_search_roots() {
        for e in WalkDir::new(&root)
            .max_depth(3)
            .into_iter()
            .filter_entry(|ent| {
                let n = ent.file_name().to_string_lossy().to_lowercase();
                !SKIP_DIRS.contains(&n.as_str())
            })
            .filter_map(|e| e.ok())
        {
            if !e.file_type().is_dir() || e.depth() == 0 {
                continue;
            }
            let p = e.path();
            let (score, reason) = score_candidate(p, &root, label, title, exe_stem, appid);
            if score >= 55 {
                let key = p.to_string_lossy().to_lowercase();
                if seen.insert(key) {
                    let (fc, sz, mt) = dir_stats(p);
                    if fc > 0 || score >= 100 {
                        found.push(json!({
                            "path": p.to_string_lossy(),
                            "label": format!("{} ({})", reason, label),
                            "source": label,
                            "score": score,
                            "file_count": fc,
                            "size_bytes": sz,
                            "newest_mtime": mt,
                            "enabled": true
                        }));
                    }
                }
            }
        }
    }

    // Also check inside the game folder for SaveGames/Saves
    if !install_dir.is_empty() {
        let gdir = Path::new(install_dir);
        if gdir.is_dir() {
            for e in WalkDir::new(gdir).max_depth(3).into_iter().filter_map(|e| e.ok()) {
                if !e.file_type().is_dir() { continue; }
                let n = e.file_name().to_string_lossy().to_lowercase();
                if matches!(n.as_str(), "savegames" | "saves" | "savedata" | "save_data") {
                    let p = e.path();
                    let key = p.to_string_lossy().to_lowercase();
                    if seen.insert(key) {
                        let (fc, sz, mt) = dir_stats(p);
                        if fc > 0 {
                            found.push(json!({
                                "path": p.to_string_lossy(),
                                "label": "In-game save folder",
                                "source": "Game Folder",
                                "score": 95,
                                "file_count": fc,
                                "size_bytes": sz,
                                "newest_mtime": mt,
                                "enabled": true
                            }));
                        }
                    }
                }
            }
        }
    }

    found.sort_by(|a, b| {
        let sa = a.get("score").and_then(|v| v.as_i64()).unwrap_or(0);
        let sb = b.get("score").and_then(|v| v.as_i64()).unwrap_or(0);
        sb.cmp(&sa)
    });
    found.truncate(20);
    found
}

pub fn browse_public_documents_saves() -> Vec<Value> {
    let pub_docs = Path::new(r"C:\Users\Public\Documents");
    if !pub_docs.is_dir() {
        return Vec::new();
    }
    let mut out = Vec::new();
    for e in WalkDir::new(pub_docs)
        .min_depth(1)
        .max_depth(4)
        .into_iter()
        .filter_entry(|ent| {
            let n = ent.file_name().to_string_lossy().to_lowercase();
            !SKIP_DIRS.contains(&n.as_str())
        })
        .filter_map(|e| e.ok())
    {
        if !e.file_type().is_dir() {
            continue;
        }
        let p = e.path();
        let rel = p.strip_prefix(pub_docs).map(|r| r.to_string_lossy().replace('\\', "/")).unwrap_or_default();
        let name_low = e.file_name().to_string_lossy().to_lowercase();
        let is_emu_child = p
            .parent()
            .and_then(|par| par.file_name())
            .map(|n| EMU_CONTAINERS.contains(&n.to_string_lossy().to_lowercase().as_str()))
            .unwrap_or(false);
        let is_digits = name_low.len() >= 4 && name_low.chars().all(|c| c.is_ascii_digit());
        if is_emu_child || is_digits || e.depth() == 1 {
            let (fc, sz, mt) = dir_stats(p);
            if fc > 0 && sz > 0 && sz < 512 * 1024 * 1024 {
                out.push(json!({
                    "path": p.to_string_lossy(),
                    "rel_path": rel,
                    "file_count": fc,
                    "size_bytes": sz,
                    "newest_mtime": mt
                }));
            }
        }
    }
    out.sort_by(|a, b| {
        let ma = a.get("newest_mtime").and_then(|v| v.as_f64()).unwrap_or(0.0);
        let mb = b.get("newest_mtime").and_then(|v| v.as_f64()).unwrap_or(0.0);
        mb.partial_cmp(&ma).unwrap_or(std::cmp::Ordering::Equal)
    });
    out.truncate(120);
    out
}

fn game_backup_dir(paths: &AppPaths, game_id: &str) -> PathBuf {
    let d = paths.backups_dir.join(game_id);
    let _ = fs::create_dir_all(&d);
    d
}

fn load_manifest(paths: &AppPaths, game_id: &str) -> Vec<Value> {
    let mf = game_backup_dir(paths, game_id).join("manifest.json");
    if !mf.is_file() {
        return Vec::new();
    }
    fs::read_to_string(&mf)
        .ok()
        .and_then(|t| serde_json::from_str::<Vec<Value>>(&t).ok())
        .unwrap_or_default()
}

fn save_manifest(paths: &AppPaths, game_id: &str, entries: &[Value]) {
    let mf = game_backup_dir(paths, game_id).join("manifest.json");
    let _ = fs::write(&mf, serde_json::to_vec_pretty(entries).unwrap_or_default());
}

fn compute_fingerprint(save_paths: &[Value]) -> (String, usize, u64) {
    let mut h = Sha256::new();
    let mut count = 0usize;
    let mut total = 0u64;
    let mut files = Vec::new();

    for sp in save_paths {
        let p_str = sp.get("path").and_then(|v| v.as_str()).unwrap_or("");
        let p = Path::new(p_str);
        if p.is_file() {
            files.push((p_str.to_string(), p.to_path_buf()));
        } else if p.is_dir() {
            for e in WalkDir::new(p).into_iter().filter_map(|e| e.ok()) {
                if e.file_type().is_file() {
                    let rel = e.path().strip_prefix(p).map(|r| r.to_string_lossy().replace('\\', "/")).unwrap_or_default();
                    files.push((format!("{}:{}", p_str, rel), e.path().to_path_buf()));
                }
            }
        }
    }
    files.sort_by(|a, b| a.0.cmp(&b.0));

    let mut buf = vec![0u8; 65536];
    for (key, fp) in files {
        h.update(key.as_bytes());
        if let Ok(mut f) = File::open(&fp) {
            if let Ok(m) = f.metadata() {
                total += m.len();
                count += 1;
            }
            loop {
                match f.read(&mut buf) {
                    Ok(0) | Err(_) => break,
                    Ok(n) => h.update(&buf[..n]),
                }
            }
        }
    }
    (hex::encode(h.finalize()), count, total)
}

pub fn list_backups(paths: &AppPaths, game_id: &str) -> Vec<Value> {
    let bdir = game_backup_dir(paths, game_id);
    let mut out: Vec<Value> = load_manifest(paths, game_id)
        .into_iter()
        .filter_map(|mut e| {
            let fnm = e.get("filename")?.as_str()?;
            let zp = bdir.join(fnm);
            if !zp.is_file() { return None; }
            e["zip_path"] = json!(zp.to_string_lossy());
            e["zip_size"] = json!(zp.metadata().map(|m| m.len()).unwrap_or(0));
            Some(e)
        })
        .collect();
    out.sort_by(|a, b| {
        let ca = a.get("created_at").and_then(|v| v.as_f64()).unwrap_or(0.0);
        let cb = b.get("created_at").and_then(|v| v.as_f64()).unwrap_or(0.0);
        cb.partial_cmp(&ca).unwrap_or(std::cmp::Ordering::Equal)
    });
    out
}

pub fn create_backup(paths: &AppPaths, game: &Value, trigger: &str, note: &str, force: bool, retention: usize) -> Value {
    let game_id = match game.get("id").and_then(|v| v.as_str()) {
        Some(id) => id,
        None => return json!({"ok": false, "error": "Invalid game record."}),
    };
    let save_paths: Vec<Value> = game
        .get("save_paths")
        .and_then(|v| v.as_array())
        .map(|a| {
            a.iter()
                .filter(|x| {
                    x.get("enabled").and_then(|v| v.as_bool()).unwrap_or(true)
                        && x.get("path").and_then(|v| v.as_str()).map(|s| Path::new(s).exists()).unwrap_or(false)
                })
                .cloned()
                .collect()
        })
        .unwrap_or_default();

    if save_paths.is_empty() {
        return json!({"ok": true, "skipped": true, "reason": "No save paths configured."});
    }

    let (fp_hash, file_count, total_bytes) = compute_fingerprint(&save_paths);
    let mut entries = load_manifest(paths, game_id);
    if !force && !entries.is_empty() {
        if let Some(last) = entries.iter().max_by(|a, b| {
            a.get("created_at").and_then(|v| v.as_f64()).unwrap_or(0.0)
                .partial_cmp(&b.get("created_at").and_then(|v| v.as_f64()).unwrap_or(0.0))
                .unwrap_or(std::cmp::Ordering::Equal)
        }) {
            if last.get("fingerprint").and_then(|v| v.as_str()) == Some(&fp_hash) {
                return json!({"ok": true, "skipped": true, "reason": "No changes since last backup."});
            }
        }
    }

    let bdir = game_backup_dir(paths, game_id);
    let now = now_unix();
    let stamp = chrono::Local::now().format("%Y%m%d_%H%M%S");
    let bid = Uuid::new_v4().simple().to_string()[..8].to_string();
    let filename = format!("save_{}_{}_{}.zip", stamp, trigger, bid);
    let zip_path = bdir.join(&filename);

    let file = match File::create(&zip_path) {
        Ok(f) => f,
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };
    let mut zw = ZipWriter::new(file);
    let opts = SimpleFileOptions::default().compression_method(CompressionMethod::Deflated);
    let mut meta_roots = Vec::new();

    for (idx, item) in save_paths.iter().enumerate() {
        let orig = item.get("path").and_then(|v| v.as_str()).unwrap_or("");
        let base = Path::new(orig);
        let slot = format!("slot_{}", idx);
        let label = item
            .get("label")
            .or_else(|| item.get("source"))
            .and_then(|v| v.as_str())
            .unwrap_or("Save");
        meta_roots.push(json!({
            "slot": slot,
            "original_path": orig,
            "is_file": base.is_file(),
            "label": label
        }));
        if base.is_file() {
            let fnm = base.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
            if let Ok(mut src) = File::open(base) {
                if zw.start_file(format!("{}/{}", slot, fnm), opts).is_ok() {
                    let _ = io::copy(&mut src, &mut zw);
                }
            }
        } else if base.is_dir() {
            for e in WalkDir::new(base).into_iter().filter_map(|e| e.ok()) {
                if e.file_type().is_file() {
                    let rel = e.path().strip_prefix(base).map(|r| r.to_string_lossy().replace('\\', "/")).unwrap_or_default();
                    if let Ok(mut src) = File::open(e.path()) {
                        if zw.start_file(format!("{}/{}", slot, rel), opts).is_ok() {
                            let _ = io::copy(&mut src, &mut zw);
                        }
                    }
                }
            }
        }
    }

    let meta = json!({
        "game_id": game_id,
        "game_title": game.get("title").and_then(|v| v.as_str()).unwrap_or(""),
        "roots": meta_roots,
        "created_at": now
    });
    if zw.start_file("_antigravity_meta.json", opts).is_ok() {
        let _ = zw.write_all(&serde_json::to_vec_pretty(&meta).unwrap_or_default());
    }
    let _ = zw.finish();

    let zip_size = zip_path.metadata().map(|m| m.len()).unwrap_or(0);
    let entry = json!({
        "id": bid,
        "filename": filename,
        "created_at": now,
        "trigger": trigger,
        "note": note.trim(),
        "pinned": false,
        "fingerprint": fp_hash,
        "file_count": file_count,
        "raw_bytes": total_bytes,
        "zip_size": zip_size,
        "roots": meta_roots
    });
    entries.push(entry.clone());

    if retention > 0 {
        let mut unpinned: Vec<(f64, String, String)> = entries
            .iter()
            .filter(|e| !e.get("pinned").and_then(|v| v.as_bool()).unwrap_or(false))
            .map(|e| {
                (
                    e.get("created_at").and_then(|v| v.as_f64()).unwrap_or(0.0),
                    e.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                    e.get("filename").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                )
            })
            .collect();
        unpinned.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap_or(std::cmp::Ordering::Equal));
        let remove_ids: HashSet<String> = unpinned.iter().skip(retention).map(|x| {
            let _ = fs::remove_file(bdir.join(&x.2));
            x.1.clone()
        }).collect();
        entries.retain(|e| {
            let id = e.get("id").and_then(|v| v.as_str()).unwrap_or("");
            !remove_ids.contains(id)
        });
    }

    save_manifest(paths, game_id, &entries);
    invalidate_backup_stats_cache();
    let mut out = entry;
    out["zip_path"] = json!(zip_path.to_string_lossy());
    json!({"ok": true, "skipped": false, "backup": out})
}

pub fn restore_backup(paths: &AppPaths, game: &Value, backup_id: &str) -> Value {
    let game_id = match game.get("id").and_then(|v| v.as_str()) {
        Some(id) => id,
        None => return json!({"ok": false, "error": "Invalid game."}),
    };
    let entries = load_manifest(paths, game_id);
    let target = match entries.iter().find(|e| e.get("id").and_then(|v| v.as_str()) == Some(backup_id)) {
        Some(e) => e,
        None => return json!({"ok": false, "error": "Backup not found."}),
    };
    let fnm = target.get("filename").and_then(|v| v.as_str()).unwrap_or("");
    let zp = game_backup_dir(paths, game_id).join(fnm);
    if !zp.is_file() {
        return json!({"ok": false, "error": "Backup archive missing on disk."});
    }

    let safety = create_backup(paths, game, "pre_restore", "Safety snapshot before restore", true, 30);
    let file = match File::open(&zp) {
        Ok(f) => f,
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };
    let mut za = match ZipArchive::new(file) {
        Ok(z) => z,
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };
    let meta: Value = match za.by_name("_antigravity_meta.json") {
        Ok(mut f) => {
            let mut s = String::new();
            let _ = f.read_to_string(&mut s);
            serde_json::from_str(&s).unwrap_or_else(|_| json!({}))
        }
        Err(_) => return json!({"ok": false, "error": "Backup metadata missing."}),
    };

    let mut restored_files = 0usize;
    let roots = meta.get("roots").and_then(|v| v.as_array()).cloned().unwrap_or_default();
    for root in roots {
        let slot = root.get("slot").and_then(|v| v.as_str()).unwrap_or("");
        let orig = root.get("original_path").and_then(|v| v.as_str()).unwrap_or("");
        let is_file = root.get("is_file").and_then(|v| v.as_bool()).unwrap_or(false);
        if slot.is_empty() || orig.is_empty() { continue; }
        let prefix = format!("{}/", slot);
        let dest = PathBuf::from(orig);
        for i in 0..za.len() {
            if let Ok(mut entry) = za.by_index(i) {
                let name = entry.name().replace('\\', "/");
                if !name.starts_with(&prefix) || name.ends_with('/') { continue; }
                let rel = &name[prefix.len()..];
                if rel.contains("..") { continue; }
                let out_path = if is_file { dest.clone() } else { dest.join(rel) };
                if let Some(par) = out_path.parent() {
                    let _ = fs::create_dir_all(par);
                }
                if let Ok(mut out_f) = File::create(&out_path) {
                    if io::copy(&mut entry, &mut out_f).is_ok() {
                        restored_files += 1;
                    }
                }
            }
        }
    }

    json!({
        "ok": true,
        "restored_files": restored_files,
        "safety_backup": safety.pointer("/backup/filename").and_then(|v| v.as_str()).unwrap_or("")
    })
}

pub fn toggle_pin_backup(paths: &AppPaths, game_id: &str, backup_id: &str) -> Value {
    let mut entries = load_manifest(paths, game_id);
    for e in entries.iter_mut() {
        if e.get("id").and_then(|v| v.as_str()) == Some(backup_id) {
            let next = !e.get("pinned").and_then(|v| v.as_bool()).unwrap_or(false);
            e["pinned"] = json!(next);
            save_manifest(paths, game_id, &entries);
            return json!({"ok": true, "pinned": next});
        }
    }
    json!({"ok": false, "error": "Backup not found."})
}

pub fn update_backup_note(paths: &AppPaths, game_id: &str, backup_id: &str, note: &str) -> Value {
    let mut entries = load_manifest(paths, game_id);
    for e in entries.iter_mut() {
        if e.get("id").and_then(|v| v.as_str()) == Some(backup_id) {
            e["note"] = json!(note.trim());
            save_manifest(paths, game_id, &entries);
            return json!({"ok": true, "note": note.trim()});
        }
    }
    json!({"ok": false, "error": "Backup not found."})
}

pub fn delete_backup(paths: &AppPaths, game_id: &str, backup_id: &str) -> Value {
    let mut entries = load_manifest(paths, game_id);
    let bdir = game_backup_dir(paths, game_id);
    if let Some(pos) = entries.iter().position(|e| e.get("id").and_then(|v| v.as_str()) == Some(backup_id)) {
        if entries[pos].get("pinned").and_then(|v| v.as_bool()).unwrap_or(false) {
            return json!({"ok": false, "error": "Unpin this backup before deleting it."});
        }
        if let Some(fnm) = entries[pos].get("filename").and_then(|v| v.as_str()) {
            let _ = fs::remove_file(bdir.join(fnm));
        }
        entries.remove(pos);
        save_manifest(paths, game_id, &entries);
        invalidate_backup_stats_cache();
        return json!({"ok": true});
    }
    json!({"ok": false, "error": "Backup not found."})
}

pub fn get_total_backup_stats(paths: &AppPaths, force: bool) -> Value {
    if !force {
        if let Ok(c) = STATS_CACHE.lock() {
            if let (Some(ts), Some(data)) = (&c.0, &c.1) {
                if ts.elapsed().as_secs() < 10 {
                    return data.clone();
                }
            }
        }
    }
    let mut total_bytes = 0u64;
    let mut total_count = 0usize;
    let mut by_game = serde_json::Map::new();
    if paths.backups_dir.is_dir() {
        if let Ok(rd) = fs::read_dir(&paths.backups_dir) {
            for ent in rd.filter_map(|e| e.ok()) {
                let sub = ent.path();
                if !sub.is_dir() { continue; }
                let mut sz = 0u64;
                let mut cnt = 0usize;
                if let Ok(files) = fs::read_dir(&sub) {
                    for f in files.filter_map(|e| e.ok()) {
                        let p = f.path();
                        if p.extension().and_then(|e| e.to_str()).map(|s| s.eq_ignore_ascii_case("zip")).unwrap_or(false) {
                            if let Ok(m) = p.metadata() {
                                sz += m.len();
                                cnt += 1;
                            }
                        }
                    }
                }
                total_bytes += sz;
                total_count += cnt;
                by_game.insert(
                    ent.file_name().to_string_lossy().to_string(),
                    json!({"count": cnt, "bytes": sz}),
                );
            }
        }
    }
    let res = json!({
        "total_bytes": total_bytes,
        "total_count": total_count,
        "by_game": by_game
    });
    if let Ok(mut c) = STATS_CACHE.lock() {
        c.0 = Some(Instant::now());
        c.1 = Some(res.clone());
    }
    res
}
