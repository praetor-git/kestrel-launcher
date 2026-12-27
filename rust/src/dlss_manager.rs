//! DLSS / Streamline DLL scanner, vault manager, swap/revert, preset INI editor, and DLSS Swapper downloader.

use md5::{Digest as Md5Digest, Md5};
use once_cell::sync::Lazy;
use regex::Regex;
use reqwest::blocking::Client;
use serde_json::{json, Value};
use sha2::Sha256;
use std::collections::HashMap;
use std::fs::{self, File};
use std::io::{self, Read};
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use uuid::Uuid;
use walkdir::WalkDir;
use zip::ZipArchive;

use crate::pe_info::get_pe_version;
use crate::storage::{now_unix, Storage};

const MANIFEST_URLS: &[&str] = &[
    "https://raw.githubusercontent.com/beeradmoore/dlss-swapper-manifest-builder/main/manifest.json",
    "https://beeradmoore.github.io/dlss-swapper/manifest.json",
];

fn role_for(name_low: &str) -> Option<(&'static str, &'static str)> {
    match name_low {
        "nvngx_dlss.dll" => Some(("sr", "DLSS Super Resolution")),
        "nvngx_dlssg.dll" => Some(("fg", "DLSS Frame Generation")),
        "nvngx_dlssd.dll" => Some(("rr", "DLSS Ray Reconstruction")),
        "nvngx_dlssnr.dll" | "sl.dlss_nr.dll" => Some(("nr", "DLSS 5 Neural Rendering")),
        "sl.dlss.dll" => Some(("streamline", "Streamline DLSS")),
        "sl.dlss_g.dll" => Some(("streamline_fg", "Streamline Frame Gen")),
        "sl.dlss_d.dll" => Some(("streamline_rr", "Streamline Ray Recon")),
        "sl.interposer.dll" => Some(("streamline", "Streamline Interposer")),
        _ if name_low.starts_with("nvngx_dlss") && name_low.ends_with(".dll") => Some(("other", "Custom NGX DLL")),
        _ => None,
    }
}

fn kind_to_filename(kind: &str) -> Option<&'static str> {
    match kind {
        "sr" => Some("nvngx_dlss.dll"),
        "fg" => Some("nvngx_dlssg.dll"),
        "rr" => Some("nvngx_dlssd.dll"),
        _ => None,
    }
}

pub fn classify_dlss_generation(name: &str, ver: &str) -> &'static str {
    let low = name.to_lowercase();
    if low.contains("dlssnr") || low.contains("dlss_nr") {
        return "DLSS 5 NR";
    }
    let parts: Vec<u32> = ver.split('.').filter_map(|p| p.parse().ok()).collect();
    if parts.is_empty() { return "Unknown"; }
    if parts[0] >= 310 {
        if parts.get(1).copied().unwrap_or(0) >= 5 { "DLSS 4.5" } else { "DLSS 4" }
    } else if parts[0] == 3 {
        if parts.get(1).copied().unwrap_or(0) >= 7 { "DLSS 3.7+" } else { "DLSS 3" }
    } else if parts[0] == 2 {
        "DLSS 2"
    } else {
        "NGX"
    }
}

fn ver_sort_key(ver: &str) -> Vec<u32> {
    static RE: Lazy<Regex> = Lazy::new(|| Regex::new(r"\d+").unwrap());
    RE.find_iter(ver).take(4).filter_map(|m| m.as_str().parse().ok()).collect()
}

fn short_sha256(path: &Path) -> String {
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
    hex::encode(h.finalize())[..16].to_string()
}

fn md5_hex(data: &[u8]) -> String {
    let mut h = Md5::new();
    h.update(data);
    hex::encode(h.finalize()).to_uppercase()
}

pub fn set_ini_values_preserving_comments(text: &str, section: &str, updates: &[(String, String)]) -> String {
    let mut lines: Vec<String> = if text.is_empty() { Vec::new() } else { text.lines().map(String::from).collect() };
    let sec_hdr = format!("[{}]", section);
    let mut in_sec = false;
    let mut sec_found = false;
    let mut sec_end = lines.len();
    let mut done_keys: HashMap<String, bool> = HashMap::new();

    for i in 0..lines.len() {
        let t = lines[i].trim();
        if t.starts_with('[') && t.ends_with(']') {
            let cur = &t[1..t.len() - 1];
            if in_sec {
                sec_end = i;
                break;
            }
            if cur.eq_ignore_ascii_case(section) {
                in_sec = true;
                sec_found = true;
            }
            continue;
        }
        if in_sec && !t.is_empty() && !t.starts_with(';') && !t.starts_with('#') {
            let line_owned = lines[i].clone();
            if let Some(eq) = line_owned.find('=') {
                let k = line_owned[..eq].trim();
                for (uk, uv) in updates {
                    if k.eq_ignore_ascii_case(uk) {
                        lines[i] = format!("{}={}", uk, uv);
                        done_keys.insert(uk.to_lowercase(), true);
                    }
                }
            }
        }
    }
    if in_sec {
        sec_end = lines.len();
    }

    let missing: Vec<String> = updates
        .iter()
        .filter(|(k, _)| !done_keys.contains_key(&k.to_lowercase()))
        .map(|(k, v)| format!("{}={}", k, v))
        .collect();

    if sec_found {
        for (offset, ml) in missing.into_iter().enumerate() {
            lines.insert(sec_end + offset, ml);
        }
    } else if !missing.is_empty() {
        if !lines.is_empty() && !lines.last().map(|s| s.trim().is_empty()).unwrap_or(true) {
            lines.push(String::new());
        }
        lines.push(sec_hdr);
        lines.extend(missing);
    }

    let mut out = lines.join("\n");
    if !out.ends_with('\n') { out.push('\n'); }
    out
}

fn backup_root(install_dir: &str) -> PathBuf {
    Path::new(install_dir).join(".antigravity_backup").join("dlss")
}

pub fn scan_game_dlss(game: &Value) -> Value {
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    if install_dir.is_empty() {
        return json!({"dlls": [], "has_dlss": false, "has_optiscaler_ini": false, "has_nvngx_ini": false});
    }
    let root = Path::new(install_dir);
    let mut dlls = Vec::new();
    let mut opti_ini = String::new();
    let mut nvngx_ini = String::new();

    for e in WalkDir::new(root)
        .max_depth(6)
        .into_iter()
        .filter_entry(|ent| ent.file_name().to_string_lossy() != ".antigravity_backup")
        .filter_map(|e| e.ok())
    {
        if !e.file_type().is_file() { continue; }
        let name = e.file_name().to_string_lossy().to_string();
        let low = name.to_lowercase();
        if low == "optiscaler.ini" && opti_ini.is_empty() {
            opti_ini = e.path().to_string_lossy().to_string();
        } else if low == "nvngx.ini" && nvngx_ini.is_empty() {
            nvngx_ini = e.path().to_string_lossy().to_string();
        }
        if let Some((kind, label)) = role_for(&low) {
            let pe = get_pe_version(e.path());
            let fv = pe.get("file_version").and_then(|v| v.as_str()).unwrap_or("");
            let pv = pe.get("product_version").and_then(|v| v.as_str()).unwrap_or("");
            let sz = pe.get("size").and_then(|v| v.as_u64()).unwrap_or(0);
            let rel = e.path().strip_prefix(root).map(|r| r.to_string_lossy().replace('\\', "/")).unwrap_or_default();
            let bdir = backup_root(install_dir).join(&rel);
            let orig_bak = bdir.join(format!("{}.orig", name));
            let has_bak = orig_bak.is_file();
            let orig_ver = if has_bak {
                get_pe_version(&orig_bak).get("file_version").and_then(|v| v.as_str()).unwrap_or("").to_string()
            } else {
                String::new()
            };
            dlls.push(json!({
                "name": name,
                "path": e.path().to_string_lossy(),
                "rel_path": rel,
                "kind": kind,
                "label": label,
                "file_version": fv,
                "product_version": pv,
                "generation": classify_dlss_generation(&name, fv),
                "size_mb": ((sz as f64 / (1024.0 * 1024.0)) * 100.0).round() / 100.0,
                "has_backup": has_bak,
                "original_version": orig_ver
            }));
        }
    }

    json!({
        "dlls": dlls,
        "has_dlss": !dlls.is_empty(),
        "has_optiscaler_ini": !opti_ini.is_empty(),
        "optiscaler_ini": opti_ini,
        "has_nvngx_ini": !nvngx_ini.is_empty(),
        "nvngx_ini": nvngx_ini
    })
}

pub fn import_dll_to_vault(storage: &Storage, source_path: &str) -> Value {
    let src = Path::new(source_path);
    if !src.exists() {
        return json!({"ok": false, "error": "Source path does not exist."});
    }
    let mut items = storage.get_dlss_vault();
    let mut existing: HashMap<String, bool> = items
        .iter()
        .filter_map(|i| i.get("sha256").and_then(|v| v.as_str()).map(|s| (s.to_string(), true)))
        .collect();
    let mut added = Vec::new();

    let mut add_one = |fp: &Path, display: Option<&str>| {
        let name = display
            .map(String::from)
            .or_else(|| fp.file_name().map(|n| n.to_string_lossy().to_string()))
            .unwrap_or_default();
        let low = name.to_lowercase();
        if !low.ends_with(".dll") { return; }
        let h = short_sha256(fp);
        if existing.contains_key(&h) { return; }
        let pe = get_pe_version(fp);
        let fv = pe.get("file_version").and_then(|v| v.as_str()).unwrap_or("");
        let pv = pe.get("product_version").and_then(|v| v.as_str()).unwrap_or("");
        let sz = pe.get("size").and_then(|v| v.as_u64()).unwrap_or(0);
        let (kind, label) = role_for(&low).unwrap_or(("other", "Custom NGX/DLSS DLL"));
        let vid = Uuid::new_v4().simple().to_string()[..8].to_string();
        let safe_ver: String = if fv.is_empty() { "unknown".into() } else { fv.chars().filter(|c| c.is_ascii_alphanumeric() || *c == '.').collect() };
        let stem = Path::new(&name).file_stem().and_then(|s| s.to_str()).unwrap_or("dll");
        let dest_dir = storage.paths.dlss_vault_dir.join(format!("{}_{}_{}", stem, safe_ver, vid));
        let _ = fs::create_dir_all(&dest_dir);
        let dest = dest_dir.join(&name);
        if fs::copy(fp, &dest).is_err() { return; }
        let entry = json!({
            "id": vid,
            "name": name,
            "kind": kind,
            "label": label,
            "file_version": fv,
            "product_version": pv,
            "generation": classify_dlss_generation(&name, fv),
            "size_mb": ((sz as f64 / (1024.0 * 1024.0)) * 100.0).round() / 100.0,
            "sha256": h,
            "path": dest.to_string_lossy(),
            "imported_at": now_unix()
        });
        existing.insert(h, true);
        added.push(entry.clone());
        items.push(entry);
    };

    if src.is_file() && src.extension().and_then(|e| e.to_str()).map(|s| s.eq_ignore_ascii_case("zip")).unwrap_or(false) {
        if let Ok(f) = File::open(src) {
            if let Ok(mut za) = ZipArchive::new(f) {
                let tmp = storage.paths.dlss_vault_dir.join(format!("_tmp_{}", &Uuid::new_v4().simple().to_string()[..6]));
                let _ = fs::create_dir_all(&tmp);
                for i in 0..za.len() {
                    if let Ok(mut entry) = za.by_index(i) {
                        let base = Path::new(entry.name()).file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
                        if base.to_lowercase().ends_with(".dll") {
                            let out = tmp.join(&base);
                            if let Ok(mut df) = File::create(&out) {
                                if io::copy(&mut entry, &mut df).is_ok() {
                                    drop(df);
                                    add_one(&out, Some(&base));
                                }
                            }
                        }
                    }
                }
                let _ = fs::remove_dir_all(&tmp);
            }
        }
    } else if src.is_dir() {
        for e in WalkDir::new(src).into_iter().filter_map(|e| e.ok()) {
            if e.file_type().is_file() {
                let low = e.file_name().to_string_lossy().to_lowercase();
                if role_for(&low).is_some() || low.contains("dlss") || low.starts_with("sl.") {
                    add_one(e.path(), None);
                }
            }
        }
    } else if src.is_file() {
        add_one(src, None);
    }

    let total = items.len();
    storage.set_dlss_vault(items);
    json!({"ok": true, "added": added, "total": total})
}

pub fn remove_from_vault(storage: &Storage, vault_id: &str) -> Value {
    let mut items = storage.get_dlss_vault();
    if let Some(pos) = items.iter().position(|i| i.get("id").and_then(|v| v.as_str()) == Some(vault_id)) {
        if let Some(p_str) = items[pos].get("path").and_then(|v| v.as_str()) {
            let p = Path::new(p_str);
            if let Some(par) = p.parent() {
                if par.parent() == Some(storage.paths.dlss_vault_dir.as_path()) {
                    let _ = fs::remove_dir_all(par);
                } else {
                    let _ = fs::remove_file(p);
                }
            }
        }
        items.remove(pos);
        let total = items.len();
        storage.set_dlss_vault(items);
        return json!({"ok": true, "total": total});
    }
    json!({"ok": false, "error": "Vault item not found."})
}

pub fn replace_game_dll(storage: &Storage, game: &Value, target_dll: &str, source_dll: &str, auto_backup: bool) -> Value {
    let target = Path::new(target_dll);
    let source = Path::new(source_dll);
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    if !target.is_file() {
        return json!({"ok": false, "error": "Target DLL not found in game folder."});
    }
    if !source.is_file() {
        return json!({"ok": false, "error": "Source DLL not found."});
    }
    let rel = target.strip_prefix(Path::new(install_dir)).unwrap_or(target);
    let bdir = backup_root(install_dir).join(rel);
    let orig_bak = bdir.join(format!("{}.orig", target.file_name().unwrap_or_default().to_string_lossy()));
    if auto_backup && !orig_bak.is_file() {
        let _ = fs::create_dir_all(&bdir);
        let _ = fs::copy(target, &orig_bak);
    }
    if let Err(e) = fs::copy(source, target) {
        return json!({"ok": false, "error": format!("Failed to swap DLL: {}", e)});
    }
    let pe = get_pe_version(target);
    let new_ver = pe.get("file_version").and_then(|v| v.as_str()).unwrap_or("").to_string();
    let prod_ver = pe.get("product_version").and_then(|v| v.as_str()).unwrap_or("").to_string();
    if let Some(gid) = game.get("id").and_then(|v| v.as_str()) {
        if target.file_name().map(|n| n.to_string_lossy().eq_ignore_ascii_case("nvngx_dlss.dll")).unwrap_or(false) {
            storage.update_game(gid, &json!({"dlss_info": {"version": new_ver, "product_version": prod_ver}}));
        }
    }
    json!({"ok": true, "new_version": new_ver})
}

pub fn revert_game_dll(storage: &Storage, game: &Value, target_dll: &str) -> Value {
    let target = Path::new(target_dll);
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    let rel = target.strip_prefix(Path::new(install_dir)).unwrap_or(target);
    let bdir = backup_root(install_dir).join(rel);
    let orig_bak = bdir.join(format!("{}.orig", target.file_name().unwrap_or_default().to_string_lossy()));
    if !orig_bak.is_file() {
        return json!({"ok": false, "error": "No original backup found for this DLL."});
    }
    if let Err(e) = fs::copy(&orig_bak, target) {
        return json!({"ok": false, "error": e.to_string()});
    }
    let pe = get_pe_version(target);
    let ver = pe.get("file_version").and_then(|v| v.as_str()).unwrap_or("").to_string();
    let _ = fs::remove_file(&orig_bak);
    if let Some(gid) = game.get("id").and_then(|v| v.as_str()) {
        if target.file_name().map(|n| n.to_string_lossy().eq_ignore_ascii_case("nvngx_dlss.dll")).unwrap_or(false) {
            storage.update_game(gid, &json!({"dlss_info": {"version": ver}}));
        }
    }
    json!({"ok": true, "restored_version": ver})
}

pub fn apply_game_presets(storage: &Storage, game: &Value, cfg: &Value, target: &str) -> Value {
    let scan = scan_game_dlss(game);
    let override_on = cfg.get("override_enabled").and_then(|v| v.as_bool()).unwrap_or(true);
    let preset_all = cfg.get("preset_all").and_then(|v| v.as_i64()).unwrap_or(0);
    let fmt_opti = |n: i64| if n <= 0 { "auto".to_string() } else { n.to_string() };
    let opti_path = scan.get("optiscaler_ini").and_then(|v| v.as_str()).unwrap_or("");
    let use_opti = target == "optiscaler" || (target == "auto" && !opti_path.is_empty());

    let dest = if use_opti && !opti_path.is_empty() {
        PathBuf::from(opti_path)
    } else {
        let bin = game.get("binary_dir").and_then(|v| v.as_str()).unwrap_or("");
        Path::new(bin).join("OptiScaler.ini")
    };
    let txt = fs::read_to_string(&dest).unwrap_or_default();
    let updates = vec![
        ("RenderPresetOverride".into(), if override_on { "true" } else { "false" }.into()),
        ("RenderPresetForAll".into(), fmt_opti(preset_all)),
    ];
    let out = set_ini_values_preserving_comments(&txt, "DLSS", &updates);
    if let Err(e) = fs::write(&dest, out) {
        return json!({"ok": false, "error": e.to_string()});
    }
    if let Some(gid) = game.get("id").and_then(|v| v.as_str()) {
        let lbl = match preset_all { 1=>"A",2=>"B",3=>"C",4=>"D",5=>"E",6=>"F",10=>"J",11=>"K",12=>"L",13=>"M",_=>"" };
        storage.update_game(gid, &json!({"dlss_info": {"preset": lbl}}));
    }
    json!({"ok": true, "file": dest.to_string_lossy()})
}

pub fn export_dlss_indicator_reg(enable: bool, dest_path: &Path) -> Value {
    let val = if enable { "dword:00000400" } else { "dword:00000000" };
    let content = format!(
        "Windows Registry Editor Version 5.00\r\n\r\n[HKEY_LOCAL_MACHINE\\SOFTWARE\\NVIDIA Corporation\\Global\\NGXCore]\r\n\"ShowDLSSIndicator\"={}\r\n",
        val
    );
    match fs::write(dest_path, content) {
        Ok(_) => json!({"ok": true, "path": dest_path.to_string_lossy(), "enabled": enable}),
        Err(e) => json!({"ok": false, "error": e.to_string()}),
    }
}

pub fn fetch_dlss_swapper_manifest(storage: &Storage, force_refresh: bool) -> Value {
    let cache = storage.paths.dlss_vault_dir.join("manifest_cache.json");
    let _ = fs::create_dir_all(&storage.paths.dlss_vault_dir);
    let mut raw: Option<Value> = None;
    let mut src = "cache";
    let mut err_note = String::new();

    if !force_refresh && cache.is_file() {
        if let Ok(m) = cache.metadata().and_then(|m| m.modified()) {
            if let Ok(age) = SystemTime::now().duration_since(m) {
                if age.as_secs() < 6 * 3600 {
                    raw = fs::read_to_string(&cache).ok().and_then(|t| serde_json::from_str(&t).ok());
                }
            }
        }
    }

    if raw.is_none() {
        if let Ok(c) = Client::builder().user_agent("KestrelLauncher/1.0").timeout(Duration::from_secs(15)).build() {
            for url in MANIFEST_URLS {
                match c.get(*url).send() {
                    Ok(r) if r.status().is_success() => {
                        if let Ok(js) = r.json::<Value>() {
                            if js.get("dlss").is_some() || js.get("dlss_g").is_some() || js.get("dlss_d").is_some() {
                                let _ = fs::write(&cache, serde_json::to_vec(&js).unwrap_or_default());
                                raw = Some(js);
                                src = *url;
                                break;
                            }
                        }
                    }
                    Ok(r) => err_note = format!("HTTP {}", r.status().as_u16()),
                    Err(e) => err_note = e.to_string(),
                }
            }
        }
    }

    if raw.is_none() && cache.is_file() {
        raw = fs::read_to_string(&cache).ok().and_then(|t| serde_json::from_str(&t).ok());
        src = "offline-cache";
    }

    let raw = match raw {
        Some(v) => v,
        None => return json!({"ok": false, "error": format!("Could not reach DLSS Swapper manifest ({}).", err_note), "items": {"sr":[],"fg":[],"rr":[]}}),
    };

    let vault = storage.get_dlss_vault();
    let mut vmap: HashMap<(String, String), String> = HashMap::new();
    for v in vault {
        if let Some(p) = v.get("path").and_then(|x| x.as_str()) {
            if Path::new(p).is_file() {
                let k = v.get("kind").and_then(|x| x.as_str()).unwrap_or("").to_lowercase();
                let fv = v.get("file_version").and_then(|x| x.as_str()).unwrap_or("").to_string();
                vmap.insert((k.clone(), fv), p.to_string());
                if let Some(sk) = v.get("swapper_key").and_then(|x| x.as_str()) {
                    vmap.insert((k, sk.to_string()), p.to_string());
                }
            }
        }
    }

    let mut out = HashMap::new();
    for (mkey, kind) in [("dlss", "sr"), ("dlss_g", "fg"), ("dlss_d", "rr")] {
        let mut list: Vec<Value> = raw
            .get(mkey)
            .and_then(|v| v.as_array())
            .map(|arr| {
                arr.iter()
                    .filter_map(|it| {
                        let ver = it.get("version")?.as_str()?.trim();
                        let dl = it.get("download_url")?.as_str()?.trim();
                        if ver.is_empty() || !dl.starts_with("https://") { return None; }
                        let is_dev = it.get("is_dev_file").and_then(|v| v.as_bool()).unwrap_or(false);
                        let fkey = if is_dev { format!("{}_dev", ver) } else { ver.to_string() };
                        let local = vmap.get(&(kind.into(), fkey.clone()))
                            .or_else(|| if !is_dev { vmap.get(&(kind.into(), ver.to_string())) } else { None })
                            .cloned()
                            .unwrap_or_default();
                        Some(json!({
                            "kind": kind,
                            "version": ver,
                            "folder_key": fkey,
                            "additional_label": it.get("additional_label").and_then(|v| v.as_str()).unwrap_or(""),
                            "is_dev_file": is_dev,
                            "is_signature_valid": it.get("is_signature_valid").and_then(|v| v.as_bool()).unwrap_or(true),
                            "file_size_mb": ((it.get("file_size").and_then(|v| v.as_f64()).unwrap_or(0.0) / (1024.0 * 1024.0)) * 100.0).round() / 100.0,
                            "zip_size_mb": ((it.get("zip_file_size").and_then(|v| v.as_f64()).unwrap_or(0.0) / (1024.0 * 1024.0)) * 100.0).round() / 100.0,
                            "md5_hash": it.get("md5_hash").and_then(|v| v.as_str()).unwrap_or("").to_uppercase(),
                            "zip_md5_hash": it.get("zip_md5_hash").and_then(|v| v.as_str()).unwrap_or("").to_uppercase(),
                            "download_url": dl,
                            "signed_datetime": it.get("signed_datetime").and_then(|v| v.as_str()).unwrap_or(""),
                            "downloaded": !local.is_empty(),
                            "local_path": local
                        }))
                    })
                    .collect()
            })
            .unwrap_or_default();
        list.sort_by(|a, b| {
            let ka = ver_sort_key(a.get("version").and_then(|v| v.as_str()).unwrap_or(""));
            let kb = ver_sort_key(b.get("version").and_then(|v| v.as_str()).unwrap_or(""));
            kb.cmp(&ka)
        });
        out.insert(kind, list);
    }

    let _ = UNIX_EPOCH;
    json!({
        "ok": true,
        "source": src,
        "counts": {
            "sr": out["sr"].len(),
            "fg": out["fg"].len(),
            "rr": out["rr"].len()
        },
        "items": out
    })
}

pub fn download_dlss_swapper_dll(
    storage: &Storage,
    kind: &str,
    version: &str,
    download_url: &str,
    expected_zip_md5: &str,
    expected_dll_md5: &str,
    is_dev: bool,
) -> Value {
    let target_filename = match kind_to_filename(kind) {
        Some(f) => f,
        None => return json!({"ok": false, "error": format!("Unsupported DLL category: {}", kind)}),
    };
    if !download_url.starts_with("https://") {
        return json!({"ok": false, "error": "Download URL must use https://."});
    }
    let client = match Client::builder().user_agent("KestrelLauncher/1.0").timeout(Duration::from_secs(60)).build() {
        Ok(c) => c,
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };
    let raw_zip = match client.get(download_url).send() {
        Ok(r) if r.status().is_success() => match r.bytes() {
            Ok(b) if b.len() <= 220 * 1024 * 1024 => b.to_vec(),
            _ => return json!({"ok": false, "error": "Archive download failed or exceeded limit."}),
        },
        Ok(r) => return json!({"ok": false, "error": format!("Download failed with HTTP {}.", r.status().as_u16())}),
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };

    if !expected_zip_md5.trim().is_empty() && md5_hex(&raw_zip) != expected_zip_md5.trim().to_uppercase() {
        return json!({"ok": false, "error": "ZIP MD5 checksum mismatch — download aborted."});
    }

    let cursor = io::Cursor::new(&raw_zip);
    let mut za = match ZipArchive::new(cursor) {
        Ok(z) => z,
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };
    let mut chosen_idx = None;
    for i in 0..za.len() {
        if let Ok(e) = za.by_index(i) {
            let n = e.name().to_lowercase();
            if n.ends_with(".dll") && !n.contains("..") {
                if Path::new(e.name()).file_name().map(|x| x.to_string_lossy().eq_ignore_ascii_case(target_filename)).unwrap_or(false) {
                    chosen_idx = Some(i);
                    break;
                }
                if chosen_idx.is_none() {
                    chosen_idx = Some(i);
                }
            }
        }
    }
    let idx = match chosen_idx {
        Some(i) => i,
        None => return json!({"ok": false, "error": "Archive did not contain a .dll file."}),
    };
    let mut dll_bytes = Vec::new();
    if za.by_index(idx).and_then(|mut f| f.read_to_end(&mut dll_bytes).map_err(Into::into)).is_err() {
        return json!({"ok": false, "error": "Could not extract DLL from archive."});
    }
    let got_md5 = md5_hex(&dll_bytes);
    if !expected_dll_md5.trim().is_empty() && got_md5 != expected_dll_md5.trim().to_uppercase() {
        return json!({"ok": false, "error": "DLL MD5 checksum mismatch — extraction aborted."});
    }

    let safe_ver: String = version.chars().filter(|c| c.is_ascii_alphanumeric() || *c == '.' || *c == '-' || *c == '_').collect();
    let fkey = if is_dev { format!("{}_dev", safe_ver) } else { safe_ver.clone() };
    let dest_dir = storage.paths.dlss_vault_dir.join(format!("swapper_{}_{}", kind, fkey));
    let _ = fs::create_dir_all(&dest_dir);
    let dest_dll = dest_dir.join(target_filename);
    let tmp = dest_dll.with_extension("dll.kestrel_tmp");
    if let Err(e) = fs::write(&tmp, &dll_bytes).and_then(|_| fs::rename(&tmp, &dest_dll)) {
        return json!({"ok": false, "error": e.to_string()});
    }

    let pe = get_pe_version(&dest_dll);
    let ver_final = pe.get("file_version").and_then(|v| v.as_str()).filter(|s| !s.is_empty()).unwrap_or(version).to_string();
    let (_, label) = role_for(&target_filename.to_lowercase()).unwrap_or((kind, target_filename));
    let entry = json!({
        "id": &Uuid::new_v4().simple().to_string()[..10],
        "name": target_filename,
        "path": dest_dll.to_string_lossy(),
        "kind": kind,
        "label": label,
        "file_version": ver_final,
        "product_version": pe.get("product_version").and_then(|v| v.as_str()).unwrap_or(""),
        "generation": classify_dlss_generation(target_filename, &ver_final),
        "size_mb": ((dll_bytes.len() as f64 / (1024.0 * 1024.0)) * 100.0).round() / 100.0,
        "sha256": short_sha256(&dest_dll),
        "md5": got_md5,
        "verified": !expected_dll_md5.is_empty() || !expected_zip_md5.is_empty(),
        "is_dev": is_dev,
        "swapper_key": fkey,
        "added_at": now_unix()
    });

    let mut vault: Vec<Value> = storage
        .get_dlss_vault()
        .into_iter()
        .filter(|v| v.get("path").and_then(|x| x.as_str()).map(|s| !s.eq_ignore_ascii_case(&dest_dll.to_string_lossy())).unwrap_or(true))
        .collect();
    vault.insert(0, entry.clone());
    storage.set_dlss_vault(vault);
    json!({"ok": true, "entry": entry, "path": dest_dll.to_string_lossy(), "version": ver_final, "verified": entry["verified"]})
}
