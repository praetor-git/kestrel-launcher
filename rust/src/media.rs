//! Media scanner for Videos\NVIDIA, Videos\Captures & custom folders (supported formats only, no .jxr).

use once_cell::sync::Lazy;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::UNIX_EPOCH;

use crate::storage::AppPaths;

const IMAGE_EXTS: &[&str] = &["png", "jpg", "jpeg", "webp", "bmp", "gif"];
const VIDEO_EXTS: &[&str] = &["mp4", "mkv", "webm", "mov", "avi", "m4v"];

static MEDIA_TOKENS: Lazy<Mutex<HashMap<String, PathBuf>>> = Lazy::new(|| Mutex::new(HashMap::new()));

fn make_token(path: &Path) -> String {
    let mut h = Sha256::new();
    h.update(path.to_string_lossy().to_lowercase().as_bytes());
    let tok = hex::encode(h.finalize())[..20].to_string();
    if let Ok(mut m) = MEDIA_TOKENS.lock() {
        m.insert(tok.clone(), path.to_path_buf());
    }
    tok
}

pub fn resolve_media_token(tok: &str) -> Option<PathBuf> {
    MEDIA_TOKENS.lock().ok()?.get(tok).cloned()
}

pub fn get_or_build_thumbnail(paths: &AppPaths, tok: &str) -> Option<PathBuf> {
    let src = resolve_media_token(tok)?;
    let ext = src.extension().and_then(|e| e.to_str()).unwrap_or("").to_lowercase();
    if !IMAGE_EXTS.contains(&ext.as_str()) {
        return None;
    }
    let _ = fs::create_dir_all(&paths.media_thumbs_dir);
    let thumb = paths.media_thumbs_dir.join(format!("{}.jpg", tok));
    if thumb.is_file() {
        return Some(thumb);
    }
    let img = image::open(&src).ok()?;
    let small = img.thumbnail(480, 270);
    small.save_with_format(&thumb, image::ImageFormat::Jpeg).ok()?;
    Some(thumb)
}

fn norm_words(s: &str) -> Vec<String> {
    s.split(|c: char| !c.is_ascii_alphanumeric())
        .map(|w| w.to_lowercase())
        .filter(|w| w.len() >= 2 && !matches!(w.as_str(), "the" | "of" | "and" | "for" | "edition" | "game"))
        .collect()
}

pub fn get_media_roots(custom_roots: &[String]) -> Vec<(String, PathBuf)> {
    let home = PathBuf::from(env::var("USERPROFILE").unwrap_or_else(|_| ".".to_string()));
    let videos = home.join("Videos");
    let mut roots = Vec::new();
    for (lbl, sub) in [("NVIDIA", "NVIDIA"), ("Captures", "Captures")] {
        let p = videos.join(sub);
        if p.is_dir() {
            roots.push((lbl.to_string(), p));
        }
    }
    for cr in custom_roots {
        let p = PathBuf::from(cr.trim());
        if p.is_dir() {
            let lbl = p.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_else(|| "Custom".into());
            roots.push((lbl, p));
        }
    }
    roots
}

fn matches_game(folder_name: &str, game_title: &str) -> bool {
    let fw = norm_words(folder_name);
    let gw = norm_words(game_title);
    if fw.is_empty() || gw.is_empty() {
        return false;
    }
    let fc: String = fw.join("");
    let gc: String = gw.join("");
    if fc == gc || (gc.len() >= 4 && fc.contains(&gc)) || (fc.len() >= 5 && gc.contains(&fc)) {
        return true;
    }
    let overlap = gw.iter().filter(|w| fw.contains(w)).count();
    (overlap as f32 / gw.len() as f32) >= 0.7 && overlap >= 1
}

pub fn scan_game_media(game: &Value, port: u16, custom_roots: &[String]) -> Value {
    let title = game.get("title").and_then(|v| v.as_str()).unwrap_or("");
    let roots = get_media_roots(custom_roots);
    let mut matched_folders = Vec::new();
    let mut items = Vec::new();

    for (label, root) in roots {
        let rd = match fs::read_dir(&root) { Ok(r) => r, Err(_) => continue };
        for ent in rd.filter_map(|e| e.ok()) {
            let p = ent.path();
            if p.is_dir() {
                let dname = ent.file_name().to_string_lossy().to_string();
                if matches_game(&dname, title) {
                    matched_folders.push(p.to_string_lossy().to_string());
                    if let Ok(inner) = fs::read_dir(&p) {
                        for fe in inner.filter_map(|e| e.ok()) {
                            let fp = fe.path();
                            if !fp.is_file() { continue; }
                            if let Some(it) = build_item(&fp, &label, port) {
                                items.push(it);
                            }
                        }
                    }
                }
            } else if p.is_file() {
                let fname = ent.file_name().to_string_lossy().to_string();
                if matches_game(&fname, title) {
                    if let Some(it) = build_item(&p, &label, port) {
                        items.push(it);
                    }
                }
            }
        }
    }

    items.sort_by(|a, b| {
        let ma = a.get("mtime").and_then(|v| v.as_f64()).unwrap_or(0.0);
        let mb = b.get("mtime").and_then(|v| v.as_f64()).unwrap_or(0.0);
        mb.partial_cmp(&ma).unwrap_or(std::cmp::Ordering::Equal)
    });

    let screenshots: Vec<Value> = items.iter().filter(|x| x["kind"] == "image").cloned().collect();
    let videos: Vec<Value> = items.iter().filter(|x| x["kind"] == "video").cloned().collect();
    json!({
        "items": items,
        "screenshots": screenshots,
        "videos": videos,
        "counts": {
            "total": items.len(),
            "screenshots": screenshots.len(),
            "videos": videos.len(),
            "hdr": 0
        },
        "matched_folders": matched_folders
    })
}

fn build_item(fp: &Path, source: &str, port: u16) -> Option<Value> {
    let ext = fp.extension().and_then(|e| e.to_str())?.to_lowercase();
    let kind = if IMAGE_EXTS.contains(&ext.as_str()) {
        "image"
    } else if VIDEO_EXTS.contains(&ext.as_str()) {
        "video"
    } else {
        return None; // skips .jxr and all unsupported formats
    };
    let meta = fp.metadata().ok()?;
    let mtime = meta.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs_f64()).unwrap_or(0.0);
    let tok = make_token(fp);
    let url = format!("http://127.0.0.1:{}/media/{}", port, tok);
    let thumb_url = if kind == "image" {
        format!("http://127.0.0.1:{}/media_thumb/{}", port, tok)
    } else {
        String::new()
    };
    Some(json!({
        "name": fp.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default(),
        "path": fp.to_string_lossy(),
        "ext": format!(".{}", ext),
        "kind": kind,
        "source": source,
        "size_bytes": meta.len(),
        "mtime": mtime,
        "token": tok,
        "url": url,
        "thumb_url": thumb_url
    }))
}
