//! Cloud Sync engine (auto-detected Cloud Folder + Google Drive OAuth 2.0 PKCE loopback + SHA-256 bundles).

use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine as _};
use rand::RngCore;
use reqwest::blocking::{multipart, Client};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::HashSet;
use std::env;
use std::fs::{self, File};
use std::io::{self, Read, Write};
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::time::{Duration, UNIX_EPOCH};
use walkdir::WalkDir;
use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, ZipArchive, ZipWriter};

use crate::saves::invalidate_backup_stats_cache;
use crate::storage::{now_unix, AppPaths, Storage, APP_VERSION};

pub const SYNC_FOLDER_NAME: &str = "Kestrel Launcher Sync";
pub const SYNC_BUNDLE_NAME: &str = "Kestrel_CloudSync_v1.zip";
pub const SYNC_MANIFEST_NAME: &str = "Kestrel_CloudSync_manifest.json";
const GDRIVE_SCOPE: &str = "https://www.googleapis.com/auth/drive.file";
const GDRIVE_AUTH_URL: &str = "https://accounts.google.com/o/oauth2/v2/auth";
const GDRIVE_TOKEN_URL: &str = "https://oauth2.googleapis.com/token";
const GDRIVE_API: &str = "https://www.googleapis.com/drive/v3";
const GDRIVE_UPLOAD: &str = "https://www.googleapis.com/upload/drive/v3";

fn sha256_file(path: &Path) -> String {
    let mut h = Sha256::new();
    if let Ok(mut f) = File::open(path) {
        let mut buf = vec![0u8; 65536];
        loop {
            match f.read(&mut buf) {
                Ok(0) | Err(_) => break,
                Ok(n) => h.update(&buf[..n]),
            }
        }
    }
    hex::encode(h.finalize())
}

fn device_name() -> String {
    env::var("COMPUTERNAME").unwrap_or_else(|_| "Windows PC".into())
}

pub fn detect_cloud_folders() -> Vec<Value> {
    let home = PathBuf::from(env::var("USERPROFILE").unwrap_or_else(|_| ".".into()));
    let mut cands: Vec<(&'static str, PathBuf)> = Vec::new();
    for ch in 'D'..='Z' {
        let p = PathBuf::from(format!("{}:\\My Drive", ch));
        if p.is_dir() { cands.push(("Google Drive", p)); }
    }
    cands.push(("Google Drive", home.join("Google Drive")));
    cands.push(("Google Drive", home.join("My Drive")));
    for k in ["OneDriveCommercial", "OneDriveConsumer", "OneDrive"] {
        if let Ok(v) = env::var(k) {
            if !v.trim().is_empty() { cands.push(("OneDrive", PathBuf::from(v))); }
        }
    }
    cands.push(("OneDrive", home.join("OneDrive")));
    cands.push(("Dropbox", home.join("Dropbox")));
    cands.push(("iCloud Drive", home.join("iCloudDrive")));

    let mut seen = HashSet::new();
    let mut out = Vec::new();
    for (lbl, p) in cands {
        if p.is_dir() {
            let key = p.to_string_lossy().to_lowercase();
            if seen.insert(key) {
                out.push(json!({"label": lbl, "path": p.to_string_lossy()}));
            }
        }
    }
    out
}

fn target_sync_dir(folder_path: &str) -> PathBuf {
    let p = Path::new(folder_path);
    if p.file_name().map(|n| n.to_string_lossy().eq_ignore_ascii_case(SYNC_FOLDER_NAME)).unwrap_or(false) {
        p.to_path_buf()
    } else {
        p.join(SYNC_FOLDER_NAME)
    }
}

fn build_sync_bundle(storage: &Storage, out_zip: &Path, cfg: &Value) -> Result<Value, String> {
    let p = &storage.paths;
    if let Some(par) = out_zip.parent() { let _ = fs::create_dir_all(par); }
    let tmp = out_zip.with_extension("zip.kestrel_tmp");
    let file = File::create(&tmp).map_err(|e| e.to_string())?;
    let mut zw = ZipWriter::new(file);
    let opts = SimpleFileOptions::default().compression_method(CompressionMethod::Deflated);

    let mut file_count = 0usize;
    let mut backup_count = 0usize;
    let mut ach_count = 0usize;
    let mut add_file = |arc: &str, fp: &Path| {
        if let Ok(mut src) = File::open(fp) {
            if zw.start_file(arc, opts).is_ok() && io::copy(&mut src, &mut zw).is_ok() {
                file_count += 1;
                if arc.starts_with("backups/") && arc.ends_with(".zip") { backup_count += 1; }
                if arc.starts_with("achievements/") { ach_count += 1; }
            }
        }
    };

    if p.library_file.is_file() { add_file("library.json", &p.library_file); }
    if p.history_file.is_file() { add_file("history.json", &p.history_file); }

    let dirs = [
        (cfg.get("include_saves").and_then(|v| v.as_bool()).unwrap_or(true), "backups", &p.backups_dir),
        (cfg.get("include_achievements").and_then(|v| v.as_bool()).unwrap_or(true), "achievements", &p.achievements_dir),
        (cfg.get("include_covers").and_then(|v| v.as_bool()).unwrap_or(true), "covers", &p.covers_dir),
        (cfg.get("include_rankings").and_then(|v| v.as_bool()).unwrap_or(true), "ranking_assets", &p.ranking_assets_dir),
        (cfg.get("include_dlss_vault").and_then(|v| v.as_bool()).unwrap_or(false), "vault/dlss", &p.dlss_vault_dir),
    ];
    for (enabled, prefix, root) in dirs {
        if !enabled || !root.is_dir() { continue; }
        for e in WalkDir::new(root).into_iter().filter_map(|e| e.ok()) {
            if !e.file_type().is_file() { continue; }
            let fnm = e.file_name().to_string_lossy();
            if fnm.ends_with(".tmp") || fnm == "manifest_cache.json" { continue; }
            if let Ok(rel) = e.path().strip_prefix(root) {
                add_file(&format!("{}/{}", prefix, rel.to_string_lossy().replace('\\', "/")), e.path());
            }
        }
    }

    let now = now_unix();
    let game_count = storage.get_games().len();
    let meta = json!({
        "format": "kestrel_cloud_sync",
        "format_version": 1,
        "app_version": APP_VERSION,
        "updated_at": now,
        "device_name": device_name(),
        "game_count": game_count,
        "backup_count": backup_count,
        "achievement_files": ach_count,
        "file_count": file_count
    });
    let _ = zw.start_file("_kestrel_sync_manifest.json", opts).and_then(|_| zw.write_all(&serde_json::to_vec_pretty(&meta).unwrap_or_default()).map_err(Into::into));
    zw.finish().map_err(|e| e.to_string())?;
    fs::rename(&tmp, out_zip).map_err(|e| e.to_string())?;

    let sha = sha256_file(out_zip);
    let size = out_zip.metadata().map(|m| m.len()).unwrap_or(0);
    Ok(json!({
        "format": "kestrel_cloud_sync",
        "format_version": 1,
        "app_version": APP_VERSION,
        "updated_at": now,
        "device_name": device_name(),
        "game_count": game_count,
        "backup_count": backup_count,
        "achievement_files": ach_count,
        "file_count": file_count,
        "bundle_size": size,
        "bundle_sha256": sha
    }))
}

pub fn create_local_safety_snapshot(storage: &Storage) -> String {
    let _ = fs::create_dir_all(&storage.paths.sync_snapshots_dir);
    let stamp = chrono::Local::now().format("%Y%m%d_%H%M%S");
    let dest = storage.paths.sync_snapshots_dir.join(format!("pre_pull_{}.zip", stamp));
    let _ = build_sync_bundle(storage, &dest, &json!({
        "include_saves": true, "include_achievements": true,
        "include_covers": true, "include_rankings": true, "include_dlss_vault": false
    }));
    // Keep latest 8 snapshots
    if let Ok(rd) = fs::read_dir(&storage.paths.sync_snapshots_dir) {
        let mut snaps: Vec<(u64, PathBuf)> = rd.filter_map(|e| e.ok()).filter_map(|e| {
            let p = e.path();
            if p.extension().and_then(|x| x.to_str()) == Some("zip") {
                let mt = p.metadata().ok()?.modified().ok()?.duration_since(UNIX_EPOCH).ok()?.as_secs();
                Some((mt, p))
            } else { None }
        }).collect();
        snaps.sort_by(|a, b| b.0.cmp(&a.0));
        for (_, old) in snaps.iter().skip(8) { let _ = fs::remove_file(old); }
    }
    dest.to_string_lossy().to_string()
}

pub fn list_sync_snapshots(paths: &AppPaths) -> Vec<Value> {
    let mut out = Vec::new();
    if let Ok(rd) = fs::read_dir(&paths.sync_snapshots_dir) {
        for e in rd.filter_map(|e| e.ok()) {
            let p = e.path();
            if p.extension().and_then(|x| x.to_str()) == Some("zip") {
                if let Ok(m) = p.metadata() {
                    let ct = m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs_f64()).unwrap_or(0.0);
                    out.push(json!({"name": e.file_name().to_string_lossy(), "path": p.to_string_lossy(), "size_bytes": m.len(), "created_at": ct}));
                }
            }
        }
    }
    out.sort_by(|a, b| b["created_at"].as_f64().unwrap_or(0.0).partial_cmp(&a["created_at"].as_f64().unwrap_or(0.0)).unwrap_or(std::cmp::Ordering::Equal));
    out
}

pub fn apply_sync_bundle(storage: &Storage, zip_path: &Path, expected_sha: &str) -> Value {
    if !zip_path.is_file() { return json!({"ok": false, "error": "Sync archive not found."}); }
    let got_sha = sha256_file(zip_path);
    if !expected_sha.is_empty() && !got_sha.eq_ignore_ascii_case(expected_sha) {
        return json!({"ok": false, "error": "Cloud sync archive SHA-256 mismatch — aborted."});
    }
    let snap = create_local_safety_snapshot(storage);
    let cur_cloud = storage.get_settings().get("cloud_sync").cloned().unwrap_or(json!({}));
    let allowed = ["backups/", "achievements/", "covers/", "ranking_assets/", "vault/dlss/"];

    let f = match File::open(zip_path) { Ok(f) => f, Err(e) => return json!({"ok": false, "error": e.to_string()}) };
    let mut za = match ZipArchive::new(f) { Ok(z) => z, Err(e) => return json!({"ok": false, "error": e.to_string()}) };
    let mut restored = 0usize;
    for i in 0..za.len() {
        if let Ok(mut e) = za.by_index(i) {
            let n = e.name().replace('\\', "/");
            if n.ends_with('/') || n == "_kestrel_sync_manifest.json" || n == "cloud_oauth.json" || n.contains("..") || n.starts_with('/') { continue; }
            if n != "library.json" && n != "history.json" && !allowed.iter().any(|p| n.starts_with(p)) { continue; }
            let dest = storage.paths.data_dir.join(&n);
            if let Some(par) = dest.parent() { let _ = fs::create_dir_all(par); }
            let tmp = dest.with_extension("kestrel_tmp");
            if let Ok(mut out) = File::create(&tmp) {
                if io::copy(&mut e, &mut out).is_ok() {
                    drop(out);
                    let _ = fs::rename(&tmp, &dest);
                    restored += 1;
                }
            }
        }
    }
    storage.reload_from_disk();
    invalidate_backup_stats_cache();
    let mut next_cloud = cur_cloud;
    next_cloud["last_sync_at"] = json!(now_unix());
    next_cloud["last_sync_dir"] = json!("pull");
    next_cloud["last_sync_sha"] = json!(got_sha);
    storage.update_settings(&json!({"cloud_sync": next_cloud}));
    json!({"ok": true, "restored_files": restored, "safety_snapshot": snap, "sha256": got_sha, "games": storage.get_games().len()})
}

fn load_oauth(paths: &AppPaths) -> Value {
    fs::read_to_string(&paths.cloud_oauth_file).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or(json!({}))
}

fn save_oauth(paths: &AppPaths, data: &Value) {
    let _ = fs::write(&paths.cloud_oauth_file, serde_json::to_vec_pretty(data).unwrap_or_default());
}

pub fn gdrive_status(storage: &Storage) -> Value {
    let tok = load_oauth(&storage.paths);
    let cfg = storage.get_settings().get("cloud_sync").cloned().unwrap_or(json!({}));
    json!({
        "connected": tok.get("refresh_token").and_then(|v| v.as_str()).map(|s| !s.is_empty()).unwrap_or(false)
            || tok.get("access_token").and_then(|v| v.as_str()).map(|s| !s.is_empty()).unwrap_or(false),
        "email": tok.get("email").and_then(|v| v.as_str()).unwrap_or(""),
        "has_client_id": !cfg.get("gdrive_client_id").and_then(|v| v.as_str()).unwrap_or("").trim().is_empty()
    })
}

pub fn gdrive_sign_out(storage: &Storage) -> Value {
    let _ = fs::remove_file(&storage.paths.cloud_oauth_file);
    storage.update_settings(&json!({"cloud_sync": {"gdrive_folder_id": ""}}));
    json!({"ok": true})
}

pub fn gdrive_sign_in(storage: &Storage, client_id: &str, client_secret: &str) -> Value {
    let cid = client_id.trim();
    if cid.is_empty() { return json!({"ok": false, "error": "Enter your Google Cloud OAuth Client ID first."}); }
    let mut verifier_bytes = [0u8; 32];
    rand::thread_rng().fill_bytes(&mut verifier_bytes);
    let verifier = URL_SAFE_NO_PAD.encode(verifier_bytes);
    let mut ch = Sha256::new();
    ch.update(verifier.as_bytes());
    let challenge = URL_SAFE_NO_PAD.encode(ch.finalize());
    let mut st_bytes = [0u8; 16];
    rand::thread_rng().fill_bytes(&mut st_bytes);
    let state = URL_SAFE_NO_PAD.encode(st_bytes);

    let listener = match TcpListener::bind("127.0.0.1:0") { Ok(l) => l, Err(e) => return json!({"ok": false, "error": e.to_string()}) };
    let port = listener.local_addr().map(|a| a.port()).unwrap_or(0);
    let redirect = format!("http://127.0.0.1:{}/callback", port);
    let auth_url = format!(
        "{}?client_id={}&redirect_uri={}&response_type=code&scope={}&code_challenge={}&code_challenge_method=S256&access_type=offline&prompt=consent&state={}",
        GDRIVE_AUTH_URL,
        urlencoding::encode(cid),
        urlencoding::encode(&redirect),
        urlencoding::encode(&format!("{} email", GDRIVE_SCOPE)),
        urlencoding::encode(&challenge),
        urlencoding::encode(&state)
    );
    let _ = open::that(&auth_url);

    let mut code = String::new();
    if let Ok((mut stream, _)) = listener.accept() {
        let mut buf = [0u8; 4096];
        if let Ok(n) = stream.read(&mut buf) {
            let req = String::from_utf8_lossy(&buf[..n]);
            if let Some(first) = req.lines().next() {
                if let Some(path) = first.split_whitespace().nth(1) {
                    if let Ok(u) = url::Url::parse(&format!("http://127.0.0.1{}", path)) {
                        let pairs: std::collections::HashMap<_, _> = u.query_pairs().into_owned().collect();
                        if pairs.get("state").map(String::as_str) == Some(&state) {
                            code = pairs.get("code").cloned().unwrap_or_default();
                        }
                    }
                }
            }
        }
        let body = if !code.is_empty() { "<h2>Connected!</h2><p>Kestrel Launcher is now connected to Google Drive. You may close this tab.</p>" } else { "<h2>Sign-In Error</h2><p>Authorization failed.</p>" };
        let resp = format!("HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\n\r\n{}", body.len(), body);
        let _ = stream.write_all(resp.as_bytes());
    }
    if code.is_empty() { return json!({"ok": false, "error": "Google sign-in was cancelled or failed."}); }

    let client = match Client::builder().timeout(Duration::from_secs(20)).build() { Ok(c) => c, Err(e) => return json!({"ok": false, "error": e.to_string()}) };
    let mut form = vec![
        ("client_id", cid.to_string()),
        ("code", code),
        ("code_verifier", verifier),
        ("redirect_uri", redirect),
        ("grant_type", "authorization_code".to_string()),
    ];
    if !client_secret.trim().is_empty() { form.push(("client_secret", client_secret.trim().to_string())); }
    let js: Value = match client.post(GDRIVE_TOKEN_URL).form(&form).send().and_then(|r| r.json()) {
        Ok(v) => v,
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };
    let access = js.get("access_token").and_then(|v| v.as_str()).unwrap_or("");
    if access.is_empty() { return json!({"ok": false, "error": js.get("error_description").and_then(|v| v.as_str()).unwrap_or("Token exchange failed.")}); }
    save_oauth(&storage.paths, &json!({
        "access_token": access,
        "refresh_token": js.get("refresh_token").and_then(|v| v.as_str()).unwrap_or(""),
        "expires_at": now_unix() + js.get("expires_in").and_then(|v| v.as_f64()).unwrap_or(3600.0) - 60.0,
        "email": ""
    }));
    storage.update_settings(&json!({"cloud_sync": {"provider": "gdrive", "gdrive_client_id": cid, "gdrive_client_secret": client_secret.trim()}}));
    json!({"ok": true, "email": ""})
}

fn gdrive_access_token(storage: &Storage) -> Result<String, String> {
    let mut tok = load_oauth(&storage.paths);
    if tok.get("access_token").and_then(|v| v.as_str()).map(|s| !s.is_empty()).unwrap_or(false)
        && tok.get("expires_at").and_then(|v| v.as_f64()).unwrap_or(0.0) > now_unix()
    {
        return Ok(tok["access_token"].as_str().unwrap_or("").to_string());
    }
    let rt = tok.get("refresh_token").and_then(|v| v.as_str()).unwrap_or("").to_string();
    let cfg = storage.get_settings().get("cloud_sync").cloned().unwrap_or(json!({}));
    let cid = cfg.get("gdrive_client_id").and_then(|v| v.as_str()).unwrap_or("").to_string();
    if rt.is_empty() || cid.is_empty() { return Err("Not signed in to Google Drive.".into()); }
    let mut form = vec![("client_id", cid), ("refresh_token", rt), ("grant_type", "refresh_token".into())];
    let csec = cfg.get("gdrive_client_secret").and_then(|v| v.as_str()).unwrap_or("");
    if !csec.is_empty() { form.push(("client_secret", csec.to_string())); }
    let c = Client::builder().timeout(Duration::from_secs(20)).build().map_err(|e| e.to_string())?;
    let js: Value = c.post(GDRIVE_TOKEN_URL).form(&form).send().and_then(|r| r.json()).map_err(|e| e.to_string())?;
    let access = js.get("access_token").and_then(|v| v.as_str()).ok_or("Could not refresh Google token.")?.to_string();
    tok["access_token"] = json!(access);
    tok["expires_at"] = json!(now_unix() + js.get("expires_in").and_then(|v| v.as_f64()).unwrap_or(3600.0) - 60.0);
    save_oauth(&storage.paths, &tok);
    Ok(access)
}

fn gdrive_ensure_folder(storage: &Storage, token: &str) -> Result<String, String> {
    let c = Client::builder().timeout(Duration::from_secs(20)).build().map_err(|e| e.to_string())?;
    let q = format!("name = '{}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false", SYNC_FOLDER_NAME);
    if let Ok(js) = c.get(format!("{}/files", GDRIVE_API)).bearer_auth(token).query(&[("q", q.as_str()), ("fields", "files(id)")]).send().and_then(|r| r.json::<Value>()) {
        if let Some(id) = js.pointer("/files/0/id").and_then(|v| v.as_str()) {
            storage.update_settings(&json!({"cloud_sync": {"gdrive_folder_id": id}}));
            return Ok(id.to_string());
        }
    }
    let cr: Value = c.post(format!("{}/files", GDRIVE_API)).bearer_auth(token)
        .json(&json!({"name": SYNC_FOLDER_NAME, "mimeType": "application/vnd.google-apps.folder"}))
        .send().and_then(|r| r.json()).map_err(|e| e.to_string())?;
    let id = cr.get("id").and_then(|v| v.as_str()).ok_or("Could not create Drive folder.")?.to_string();
    storage.update_settings(&json!({"cloud_sync": {"gdrive_folder_id": id}}));
    Ok(id)
}

fn gdrive_find_file(token: &str, folder_id: &str, name: &str) -> Option<String> {
    let c = Client::builder().timeout(Duration::from_secs(15)).build().ok()?;
    let q = format!("name = '{}' and '{}' in parents and trashed = false", name, folder_id);
    let js: Value = c.get(format!("{}/files", GDRIVE_API)).bearer_auth(token).query(&[("q", q.as_str()), ("fields", "files(id)")]).send().ok()?.json().ok()?;
    js.pointer("/files/0/id").and_then(|v| v.as_str()).map(String::from)
}

fn gdrive_upload(token: &str, folder_id: &str, name: &str, fp: &Path, mime: &str) -> Result<(), String> {
    let c = Client::builder().timeout(Duration::from_secs(180)).build().map_err(|e| e.to_string())?;
    let existing = gdrive_find_file(token, folder_id, name);
    let meta = if existing.is_some() { json!({"name": name}) } else { json!({"name": name, "parents": [folder_id]}) };
    let bytes = fs::read(fp).map_err(|e| e.to_string())?;
    let form = multipart::Form::new()
        .part("metadata", multipart::Part::text(meta.to_string()).mime_str("application/json; charset=UTF-8").map_err(|e| e.to_string())?)
        .part("file", multipart::Part::bytes(bytes).file_name(name.to_string()).mime_str(mime).map_err(|e| e.to_string())?);
    let req = if let Some(eid) = existing {
        c.patch(format!("{}/files/{}?uploadType=multipart", GDRIVE_UPLOAD, eid))
    } else {
        c.post(format!("{}/files?uploadType=multipart", GDRIVE_UPLOAD))
    };
    let resp = req.bearer_auth(token).multipart(form).send().map_err(|e| e.to_string())?;
    if resp.status().is_success() { Ok(()) } else { Err(format!("Drive upload HTTP {}", resp.status().as_u16())) }
}

pub fn get_cloud_status(storage: &Storage) -> Value {
    let cfg = storage.get_settings().get("cloud_sync").cloned().unwrap_or(json!({}));
    let provider = cfg.get("provider").and_then(|v| v.as_str()).unwrap_or("folder");
    let fp = cfg.get("folder_path").and_then(|v| v.as_str()).unwrap_or("");
    let remote = if provider == "folder" && !fp.is_empty() && Path::new(fp).is_dir() {
        let mp = target_sync_dir(fp).join(SYNC_MANIFEST_NAME);
        fs::read_to_string(mp).ok().and_then(|t| serde_json::from_str::<Value>(&t).ok())
    } else { None };
    json!({
        "ok": true,
        "provider": provider,
        "config": cfg,
        "detected_folders": detect_cloud_folders(),
        "gdrive": gdrive_status(storage),
        "remote_manifest": remote,
        "snapshots": list_sync_snapshots(&storage.paths)
    })
}

pub fn cloud_push(storage: &Storage) -> Value {
    let cfg = storage.get_settings().get("cloud_sync").cloned().unwrap_or(json!({}));
    let provider = cfg.get("provider").and_then(|v| v.as_str()).unwrap_or("folder");
    let tmp_dir = storage.paths.data_dir.join("_sync_tmp");
    let _ = fs::create_dir_all(&tmp_dir);
    let tmp_zip = tmp_dir.join(SYNC_BUNDLE_NAME);
    let tmp_man = tmp_dir.join(SYNC_MANIFEST_NAME);
    let manifest = match build_sync_bundle(storage, &tmp_zip, &cfg) {
        Ok(m) => m,
        Err(e) => { let _ = fs::remove_dir_all(&tmp_dir); return json!({"ok": false, "error": e}); }
    };
    let _ = fs::write(&tmp_man, serde_json::to_vec_pretty(&manifest).unwrap_or_default());

    let res = if provider == "gdrive" {
        gdrive_access_token(storage).and_then(|tok| {
            let fid = gdrive_ensure_folder(storage, &tok)?;
            gdrive_upload(&tok, &fid, SYNC_BUNDLE_NAME, &tmp_zip, "application/zip")?;
            gdrive_upload(&tok, &fid, SYNC_MANIFEST_NAME, &tmp_man, "application/json")
        })
    } else {
        let fp = cfg.get("folder_path").and_then(|v| v.as_str()).unwrap_or("");
        if fp.is_empty() || !Path::new(fp).is_dir() {
            Err("Select a valid Google Drive, OneDrive, Dropbox, or Cloud Sync folder first.".into())
        } else {
            let target = target_sync_dir(fp);
            let _ = fs::create_dir_all(&target);
            fs::copy(&tmp_zip, target.join(SYNC_BUNDLE_NAME)).and_then(|_| fs::copy(&tmp_man, target.join(SYNC_MANIFEST_NAME))).map(|_| ()).map_err(|e| e.to_string())
        }
    };
    let _ = fs::remove_dir_all(&tmp_dir);
    match res {
        Ok(_) => {
            storage.update_settings(&json!({"cloud_sync": {
                "last_sync_at": manifest["updated_at"],
                "last_sync_dir": "push",
                "last_sync_sha": manifest["bundle_sha256"]
            }}));
            json!({"ok": true, "action": "push", "manifest": manifest})
        }
        Err(e) => json!({"ok": false, "error": e}),
    }
}

pub fn cloud_pull(storage: &Storage) -> Value {
    let cfg = storage.get_settings().get("cloud_sync").cloned().unwrap_or(json!({}));
    let provider = cfg.get("provider").and_then(|v| v.as_str()).unwrap_or("folder");
    let tmp_dir = storage.paths.data_dir.join("_sync_tmp");
    let _ = fs::create_dir_all(&tmp_dir);
    let tmp_zip = tmp_dir.join(SYNC_BUNDLE_NAME);
    let mut remote_sha = String::new();

    if provider == "gdrive" {
        let tok = match gdrive_access_token(storage) { Ok(t) => t, Err(e) => return json!({"ok": false, "error": e}) };
        let fid = match gdrive_ensure_folder(storage, &tok) { Ok(f) => f, Err(e) => return json!({"ok": false, "error": e}) };
        let zid = match gdrive_find_file(&tok, &fid, SYNC_BUNDLE_NAME) { Some(z) => z, None => return json!({"ok": false, "error": "No Kestrel sync bundle found in Google Drive yet."}) };
        if let Ok(c) = Client::builder().timeout(Duration::from_secs(180)).build() {
            if let Some(mid) = gdrive_find_file(&tok, &fid, SYNC_MANIFEST_NAME) {
                if let Ok(m) = c.get(format!("{}/files/{}?alt=media", GDRIVE_API, mid)).bearer_auth(&tok).send().and_then(|r| r.json::<Value>()) {
                    remote_sha = m.get("bundle_sha256").and_then(|v| v.as_str()).unwrap_or("").to_string();
                }
            }
            if let Ok(mut r) = c.get(format!("{}/files/{}?alt=media", GDRIVE_API, zid)).bearer_auth(&tok).send() {
                if let Ok(mut out) = File::create(&tmp_zip) { let _ = io::copy(&mut r, &mut out); }
            }
        }
    } else {
        let fp = cfg.get("folder_path").and_then(|v| v.as_str()).unwrap_or("");
        if fp.is_empty() || !Path::new(fp).is_dir() { return json!({"ok": false, "error": "Select a valid Cloud Sync folder first."}); }
        let target = target_sync_dir(fp);
        let src_zip = target.join(SYNC_BUNDLE_NAME);
        if !src_zip.is_file() { return json!({"ok": false, "error": format!("No sync bundle found in {}.", target.to_string_lossy())}); }
        if let Ok(t) = fs::read_to_string(target.join(SYNC_MANIFEST_NAME)) {
            if let Ok(m) = serde_json::from_str::<Value>(&t) {
                remote_sha = m.get("bundle_sha256").and_then(|v| v.as_str()).unwrap_or("").to_string();
            }
        }
        if let Err(e) = fs::copy(&src_zip, &tmp_zip) { return json!({"ok": false, "error": e.to_string()}); }
    }

    let mut res = apply_sync_bundle(storage, &tmp_zip, &remote_sha);
    let _ = fs::remove_dir_all(&tmp_dir);
    res["action"] = json!("pull");
    res
}

pub fn cloud_smart_sync(storage: &Storage) -> Value {
    let status = get_cloud_status(storage);
    let cfg = status.get("config").cloned().unwrap_or(json!({}));
    let last_ts = cfg.get("last_sync_at").and_then(|v| v.as_f64()).unwrap_or(0.0);
    let last_sha = cfg.get("last_sync_sha").and_then(|v| v.as_str()).unwrap_or("");
    let rem = status.get("remote_manifest");
    if let Some(rm) = rem.and_then(|v| if v.is_object() { Some(v) } else { None }) {
        let rem_ts = rm.get("updated_at").and_then(|v| v.as_f64()).unwrap_or(0.0);
        let rem_sha = rm.get("bundle_sha256").and_then(|v| v.as_str()).unwrap_or("");
        if !rem_sha.is_empty() && rem_sha == last_sha && last_ts > 0.0 {
            let lm = storage.paths.library_file.metadata().ok().and_then(|m| m.modified().ok()).and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs_f64()).unwrap_or(0.0);
            if lm <= last_ts + 2.0 {
                return json!({"ok": true, "action": "noop", "message": "Already up to date with cloud."});
            }
            return cloud_push(storage);
        }
        if rem_ts > last_ts + 2.0 {
            return cloud_pull(storage);
        }
    }
    cloud_push(storage)
}
