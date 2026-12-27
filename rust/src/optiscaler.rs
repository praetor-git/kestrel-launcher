//! OptiScaler inspector, manifest-tracked installer/uninstaller (.zip/.7z/folder), unified SR/FG/RR/FSR4 studio, and GitHub updater.

use reqwest::blocking::Client;
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::fs::{self, File};
use std::io::{self, Read, Write};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, SystemTime};
use uuid::Uuid;
use walkdir::WalkDir;
use zip::ZipArchive;

use crate::dlss_manager::set_ini_values_preserving_comments;
use crate::pe_info::get_pe_version;
use crate::storage::{now_unix, AppPaths, Storage};

const CREATE_NO_WINDOW: u32 = 0x08000000;
const OPTI_API: &str = "https://api.github.com/repos/optiscaler/OptiScaler/releases?per_page=15";
const ALLOWED_HOSTS: &[&str] = &["github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"];
pub const PROXY_CHOICES: &[&str] = &["dxgi.dll", "winmm.dll", "version.dll", "dbghelp.dll", "d3d12.dll", "wininet.dll", "winhttp.dll", "nvngx.dll"];

pub fn find_7z_exe(paths: &AppPaths) -> Option<PathBuf> {
    let cands = [
        paths.app_root.join("tools").join("7z.exe"),
        PathBuf::from(r"C:\Program Files\7-Zip\7z.exe"),
        PathBuf::from(r"C:\Program Files (x86)\7-Zip\7z.exe"),
    ];
    for c in cands {
        if c.is_file() { return Some(c); }
    }
    None
}

fn list_7z_members(paths: &AppPaths, archive: &Path) -> Result<Vec<String>, String> {
    let exe = find_7z_exe(paths).ok_or("7-Zip (7z.exe) is required to inspect .7z archives.")?;
    let out = Command::new(exe)
        .args(["l", "-slt", "-ba", &archive.to_string_lossy()])
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .map_err(|e| e.to_string())?;
    if !out.status.success() {
        return Err(String::from_utf8_lossy(&out.stderr).trim().to_string());
    }
    let text = String::from_utf8_lossy(&out.stdout);
    let mut files = Vec::new();
    let mut cur = String::new();
    let mut is_dir = false;
    for line in text.lines() {
        let s = line.trim();
        if s.is_empty() {
            if !cur.is_empty() && !is_dir { files.push(cur.replace('\\', "/")); }
            cur.clear();
            is_dir = false;
        } else if let Some(rest) = s.strip_prefix("Path = ") {
            cur = rest.trim().to_string();
        } else if s.starts_with("Folder = +") || s.starts_with("Attributes = D") {
            is_dir = true;
        }
    }
    if !cur.is_empty() && !is_dir { files.push(cur.replace('\\', "/")); }
    Ok(files)
}

fn extract_7z(paths: &AppPaths, archive: &Path, dest: &Path) -> Result<(), String> {
    let exe = find_7z_exe(paths).ok_or("7-Zip (7z.exe) is required to extract .7z archives.")?;
    let _ = fs::create_dir_all(dest);
    let out = Command::new(exe)
        .args(["x", "-y", &format!("-o{}", dest.to_string_lossy()), &archive.to_string_lossy()])
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .map_err(|e| e.to_string())?;
    if !out.status.success() {
        return Err(String::from_utf8_lossy(&out.stderr).trim().to_string());
    }
    let entries: Vec<PathBuf> = fs::read_dir(dest).ok().map(|r| r.filter_map(|e| e.ok().map(|x| x.path())).collect()).unwrap_or_default();
    if entries.len() == 1 && entries[0].is_dir() {
        let sub = &entries[0];
        if let Ok(rd) = fs::read_dir(sub) {
            for ch in rd.filter_map(|e| e.ok()) {
                let target = dest.join(ch.file_name());
                if !target.exists() { let _ = fs::rename(ch.path(), target); }
            }
        }
        let _ = fs::remove_dir(sub);
    }
    Ok(())
}

fn manifest_file(install_dir: &str) -> PathBuf {
    Path::new(install_dir).join(".antigravity_backup").join("optiscaler").join("manifest.json")
}

fn backup_dir(install_dir: &str) -> PathBuf {
    Path::new(install_dir).join(".antigravity_backup").join("optiscaler").join("replaced")
}

pub fn detect_target_binary_dir(game: &Value) -> String {
    if let Some(b) = game.get("binary_dir").and_then(|v| v.as_str()) {
        if Path::new(b).is_dir() { return b.to_string(); }
    }
    if let Some(e) = game.get("exe_path").and_then(|v| v.as_str()) {
        if let Some(par) = Path::new(e).parent() { return par.to_string_lossy().to_string(); }
    }
    game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("").to_string()
}

pub fn inspect_optiscaler_source(paths: &AppPaths, source_path: &str) -> Value {
    if source_path.is_empty() {
        return json!({"ok": false, "error": "No path provided."});
    }
    let src = Path::new(source_path);
    if !src.exists() {
        return json!({"ok": false, "error": format!("Path not found: {}", source_path)});
    }
    let (kind, files): (&str, Vec<String>) = if src.is_file() && src.extension().and_then(|e| e.to_str()).map(|s| s.eq_ignore_ascii_case("zip")).unwrap_or(false) {
        let f = match File::open(src) { Ok(f) => f, Err(e) => return json!({"ok": false, "error": e.to_string()}) };
        let mut za = match ZipArchive::new(f) { Ok(z) => z, Err(e) => return json!({"ok": false, "error": e.to_string()}) };
        let mut list = Vec::new();
        for i in 0..za.len() {
            if let Ok(e) = za.by_index(i) {
                if !e.name().ends_with('/') { list.push(e.name().replace('\\', "/")); }
            }
        }
        ("zip", list)
    } else if src.is_file() && src.extension().and_then(|e| e.to_str()).map(|s| s.eq_ignore_ascii_case("7z")).unwrap_or(false) {
        match list_7z_members(paths, src) {
            Ok(list) => ("7z", list),
            Err(e) => return json!({"ok": false, "error": e}),
        }
    } else if src.is_dir() {
        let mut list = Vec::new();
        for e in WalkDir::new(src).into_iter().filter_map(|e| e.ok()) {
            if e.file_type().is_file() {
                if let Ok(rel) = e.path().strip_prefix(src) {
                    list.push(rel.to_string_lossy().replace('\\', "/"));
                }
            }
        }
        ("folder", list)
    } else {
        return json!({"ok": false, "error": "Select an OptiScaler folder, .zip, or .7z archive."});
    };

    let mut low_map: HashMap<String, String> = HashMap::new();
    for f in &files {
        if let Some(name) = Path::new(f).file_name() {
            low_map.insert(name.to_string_lossy().to_lowercase(), f.clone());
        }
    }
    let wrapper = ["optiscaler.dll", "nvngx.dll", "dxgi.dll", "winmm.dll"]
        .iter()
        .find_map(|c| low_map.get(*c).cloned())
        .unwrap_or_default();
    let has_ini = low_map.contains_key("optiscaler.ini");
    let has_nr = low_map.contains_key("nvngx_dlssnr.dll") || low_map.contains_key("sl.dlss_nr.dll");
    let ok = !wrapper.is_empty() || has_ini;
    json!({
        "ok": ok,
        "kind": kind,
        "name": src.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default(),
        "path": source_path,
        "file_count": files.len(),
        "wrapper_file": wrapper,
        "has_ini": has_ini,
        "has_dlss_nr": has_nr,
        "has_fakenvapi": low_map.contains_key("fakenvapi.dll"),
        "error": if ok { "" } else { "Could not find OptiScaler.dll or OptiScaler.ini inside package." }
    })
}

fn parse_ini_map(raw: &str) -> (HashMap<String, String>, String) {
    let mut map = HashMap::new();
    let mut sec = String::new();
    let mut nr_sec = "DLSSNR".to_string();
    for line in raw.lines() {
        let s = line.trim();
        if s.starts_with('[') && s.ends_with(']') {
            sec = s[1..s.len() - 1].trim().to_string();
            if sec.eq_ignore_ascii_case("dlssnr") { nr_sec = sec.clone(); }
        } else if !s.is_empty() && !s.starts_with(';') && !s.starts_with('#') {
            if let Some((k, v)) = s.split_once('=') {
                map.insert(format!("{}.{}", sec, k.trim()), v.trim().to_string());
            }
        }
    }
    (map, nr_sec)
}

pub fn get_optiscaler_status(game: &Value) -> Value {
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    let target_dir = detect_target_binary_dir(game);
    let target = Path::new(&target_dir);
    let mf_path = manifest_file(install_dir);
    let manifest: Option<Value> = if mf_path.is_file() {
        fs::read_to_string(&mf_path).ok().and_then(|t| serde_json::from_str(&t).ok())
    } else {
        None
    };

    let ini_path = target.join("OptiScaler.ini");
    let ini_raw = if ini_path.is_file() { fs::read_to_string(&ini_path).unwrap_or_default() } else { String::new() };
    let (ini_map, nr_sec) = parse_ini_map(&ini_raw);
    let gi = |k: &str, d: &str| ini_map.get(k).filter(|s| !s.is_empty()).map(|s| s.clone()).unwrap_or_else(|| d.to_string());

    let unmanaged = ini_path.is_file() || target.join("OptiScaler.dll").is_file();
    let managed_set: HashSet<String> = manifest
        .as_ref()
        .and_then(|m| m.get("installed_files"))
        .and_then(|v| v.as_array())
        .map(|a| a.iter().filter_map(|x| x.get("dest").and_then(|d| d.as_str()).map(|s| s.to_lowercase())).collect())
        .unwrap_or_default();

    let mut existing_proxies = Vec::new();
    for px in PROXY_CHOICES {
        let fp = target.join(px);
        if fp.is_file() {
            let sz = fp.metadata().map(|m| m.len()).unwrap_or(0);
            existing_proxies.push(json!({
                "name": px,
                "size_mb": ((sz as f64 / (1024.0 * 1024.0)) * 100.0).round() / 100.0,
                "is_managed": managed_set.contains(&fp.to_string_lossy().to_lowercase())
            }));
        }
    }

    let dx12_up = gi("Upscalers.Dx12Upscaler", "auto").to_lowercase();
    let fsr4_upd = gi("FSR.Fsr4Update", "false").eq_ignore_ascii_case("true");
    let fsr4_gpu = gi("Config.Fsr4GpuSupport", "auto");
    let quality_en = gi("QualityOverrides.QualityRatioOverrideEnabled", "false").eq_ignore_ascii_case("true");
    let global_en = gi("UpscaleRatio.UpscaleRatioOverrideEnabled", "false").eq_ignore_ascii_case("true");
    let sr_on = gi("DLSS.RenderPresetOverride", "false").eq_ignore_ascii_case("true");
    let sr_mode = if quality_en { "per_quality" } else if global_en { "global_scale_preset" } else if sr_on { "preset_only" } else { "off" };

    let nr_path = target.join("nvngx_dlssnr.dll");
    let nr_ver = if nr_path.is_file() {
        get_pe_version(&nr_path).get("file_version").and_then(|v| v.as_str()).unwrap_or("").to_string()
    } else { String::new() };

    json!({
        "target_dir": target_dir,
        "installed": manifest.is_some() || unmanaged,
        "managed": manifest.is_some(),
        "manifest": manifest.unwrap_or_else(|| json!({})),
        "ini_path": if ini_path.is_file() { ini_path.to_string_lossy().to_string() } else { String::new() },
        "ini_raw": ini_raw.chars().take(60000).collect::<String>(),
        "nr_section": nr_sec,
        "has_dlss_nr": nr_path.is_file(),
        "dlss_nr_version": nr_ver,
        "existing_proxies": existing_proxies,
        "proxy_choices": PROXY_CHOICES,
        "scale_overrides": {
            "global_enabled": global_en,
            "global_value": gi("UpscaleRatio.UpscaleRatioOverrideValue", "auto"),
            "quality_enabled": quality_en,
            "drs_min_override": gi("QualityOverrides.DrsMinOverrideEnabled", "false").eq_ignore_ascii_case("true"),
            "drs_max_override": gi("QualityOverrides.DrsMaxOverrideEnabled", "false").eq_ignore_ascii_case("true"),
            "dlaa": gi("QualityOverrides.QualityRatioDLAA", "auto"),
            "ultra_quality": gi("QualityOverrides.QualityRatioUltraQuality", "auto"),
            "quality": gi("QualityOverrides.QualityRatioQuality", "auto"),
            "balanced": gi("QualityOverrides.QualityRatioBalanced", "auto"),
            "performance": gi("QualityOverrides.QualityRatioPerformance", "auto"),
            "ultra_performance": gi("QualityOverrides.QualityRatioUltraPerformance", "auto"),
            "output_enabled": gi("OutputScaling.Enabled", "false").eq_ignore_ascii_case("true"),
            "output_multiplier": gi("OutputScaling.Multiplier", "1.0")
        },
        "studio": {
            "sr_mode": sr_mode,
            "sr_override": sr_on,
            "sr_all": gi("DLSS.RenderPresetForAll", "auto"),
            "sr_dlaa": gi("DLSS.RenderPresetDLAA", "auto"),
            "sr_ultra_quality": gi("DLSS.RenderPresetUltraQuality", "auto"),
            "sr_quality": gi("DLSS.RenderPresetQuality", "auto"),
            "sr_balanced": gi("DLSS.RenderPresetBalanced", "auto"),
            "sr_performance": gi("DLSS.RenderPresetPerformance", "auto"),
            "sr_ultra_performance": gi("DLSS.RenderPresetUltraPerformance", "auto"),
            "sharpness_override": gi("Sharpness.OverrideSharpness", "false").eq_ignore_ascii_case("true"),
            "sharpness": gi("Sharpness.Sharpness", "0.3"),
            "dx12_upscaler": dx12_up,
            "vulkan_upscaler": gi("Upscalers.VulkanUpscaler", "auto").to_lowercase(),
            "fsr4_nvidia_enabled": fsr4_upd || fsr4_gpu == "2" || dx12_up == "fsr4",
            "fsr4_mode": if dx12_up == "fsr4" { "fsr4" } else { "fsr31" },
            "fsr4_nonlinear": gi("FSR4.NonLinearColorSpace", "false").eq_ignore_ascii_case("true"),
            "fg_type": gi("FrameGen.FGType", "auto").to_lowercase(),
            "fg_input": gi("FrameGen.FGInput", "auto").to_lowercase(),
            "fg_output": gi("FrameGen.FGOutput", "auto").to_lowercase(),
            "fg_enabled": gi("OptiFG.Enabled", "false").eq_ignore_ascii_case("true"),
            "fg_multiplier": gi("FrameGen.InterpolationCount", &gi("DLSSG.InterpolationCount", "auto")).to_lowercase(),
            "fg_preset": gi("DLSSG.RenderPreset", "auto").to_lowercase(),
            "fg_dynamic_mfg": gi("DLSSG.DynamicMFG", "false").eq_ignore_ascii_case("true"),
            "fg_hudfix": gi("OptiFG.HUDFix", "false").eq_ignore_ascii_case("true"),
            "fg_hudfix_limit": gi("OptiFG.HUDFixLimit", "1"),
            "fg_async": gi("OptiFG.AllowAsync", "false").eq_ignore_ascii_case("true"),
            "fg_scale_depth": gi("OptiFG.ScaleDepth", "false").eq_ignore_ascii_case("true"),
            "fg_resource_flip": gi("OptiFG.ResourceFlip", "false").eq_ignore_ascii_case("true"),
            "framerate_limit": gi("Framerate.FramerateLimit", "auto").to_lowercase(),
            "rr_override": gi("DLSSD.RenderPresetOverride", "false").eq_ignore_ascii_case("true"),
            "rr_all": gi("DLSSD.RenderPresetForAll", "auto"),
            "rr_dlaa": gi("DLSSD.RenderPresetDLAA", "auto"),
            "rr_quality": gi("DLSSD.RenderPresetQuality", "auto"),
            "rr_balanced": gi("DLSSD.RenderPresetBalanced", "auto"),
            "rr_performance": gi("DLSSD.RenderPresetPerformance", "auto"),
            "rr_ultra_performance": gi("DLSSD.RenderPresetUltraPerformance", "auto"),
            "nr_enabled": gi(&format!("{}.Enabled", nr_sec), "false").eq_ignore_ascii_case("true"),
            "nr_scale": gi(&format!("{}.ModelResolutionScale", nr_sec), "1.0"),
            "nr_interval": gi(&format!("{}.IntervalPass", nr_sec), "1"),
            "nr_before_upscaler": gi(&format!("{}.RunBeforeUpscaler", nr_sec), "true").eq_ignore_ascii_case("true"),
            "nr_anti_ghosting": gi(&format!("{}.AntiGhosting", nr_sec), "true").eq_ignore_ascii_case("true"),
            "overlay_key": gi("Menu.ShortcutKey", "0x2D")
        }
    })
}

pub fn save_optiscaler_ini(game: &Value, updates: Option<&Vec<(String, Vec<(String, String)>)>>, raw_text: Option<&str>) -> Value {
    let target_dir = PathBuf::from(detect_target_binary_dir(game));
    let _ = fs::create_dir_all(&target_dir);
    let ini_path = target_dir.join("OptiScaler.ini");
    let text = if let Some(rt) = raw_text {
        rt.to_string()
    } else {
        let mut cur = if ini_path.is_file() { fs::read_to_string(&ini_path).unwrap_or_default() } else { String::new() };
        if let Some(secs) = updates {
            for (sec, kvs) in secs {
                cur = set_ini_values_preserving_comments(&cur, sec, kvs);
            }
        }
        cur
    };
    match fs::write(&ini_path, text) {
        Ok(_) => json!({"ok": true, "ini_path": ini_path.to_string_lossy()}),
        Err(e) => json!({"ok": false, "error": e.to_string()}),
    }
}

pub fn install_optiscaler(storage: &Storage, game: &Value, source_path: &str, proxy_dll: &str, dlss_nr_path: &str, options: &Value) -> Value {
    let insp = inspect_optiscaler_source(&storage.paths, source_path);
    if !insp.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
        return json!({"ok": false, "error": insp.get("error").and_then(|v| v.as_str()).unwrap_or("Invalid package.")});
    }
    let proxy = if PROXY_CHOICES.contains(&proxy_dll) { proxy_dll } else { "dxgi.dll" };
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    let target_dir = PathBuf::from(detect_target_binary_dir(game));
    let _ = fs::create_dir_all(&target_dir);
    let mf = manifest_file(install_dir);
    if mf.is_file() {
        return json!({"ok": false, "error": "OptiScaler is already installed via Kestrel. Remove it first."});
    }
    let bdir = backup_dir(install_dir);
    let _ = fs::create_dir_all(&bdir);
    let tmp_ext = Path::new(install_dir).join(".antigravity_backup").join("_opti_tmp");
    let kind = insp.get("kind").and_then(|v| v.as_str()).unwrap_or("folder");
    let work_root = if kind == "zip" {
        let _ = fs::remove_dir_all(&tmp_ext);
        let _ = fs::create_dir_all(&tmp_ext);
        if let Ok(f) = File::open(source_path) {
            if let Ok(mut za) = ZipArchive::new(f) {
                for i in 0..za.len() {
                    if let Ok(mut e) = za.by_index(i) {
                        let name = e.name().replace('\\', "/");
                        if name.ends_with('/') || name.contains("..") { continue; }
                        let out = tmp_ext.join(&name);
                        if let Some(par) = out.parent() { let _ = fs::create_dir_all(par); }
                        if let Ok(mut df) = File::create(&out) { let _ = io::copy(&mut e, &mut df); }
                    }
                }
            }
        }
        // Strip single top dir
        let entries: Vec<PathBuf> = fs::read_dir(&tmp_ext).ok().map(|r| r.filter_map(|e| e.ok().map(|x| x.path())).collect()).unwrap_or_default();
        if entries.len() == 1 && entries[0].is_dir() { entries[0].clone() } else { tmp_ext.clone() }
    } else if kind == "7z" {
        let _ = fs::remove_dir_all(&tmp_ext);
        if let Err(e) = extract_7z(&storage.paths, Path::new(source_path), &tmp_ext) {
            return json!({"ok": false, "error": e});
        }
        tmp_ext.clone()
    } else {
        PathBuf::from(source_path)
    };

    let wrapper_name = Path::new(insp.get("wrapper_file").and_then(|v| v.as_str()).unwrap_or(""))
        .file_name()
        .map(|n| n.to_string_lossy().to_lowercase())
        .unwrap_or_default();
    let skip = ["setup_windows.bat", "setup_linux.sh", "setup.bat", "remove optiscaler.bat", "uninstall.bat"];
    let mut installed = Vec::new();
    let mut stage_copy = |src_f: &Path, dest_rel: &str| {
        let dest = target_dir.join(dest_rel);
        if let Some(par) = dest.parent() { let _ = fs::create_dir_all(par); }
        let mut backed = String::new();
        if dest.is_file() {
            let bp = bdir.join(dest_rel);
            if let Some(par) = bp.parent() { let _ = fs::create_dir_all(par); }
            let _ = fs::copy(&dest, &bp);
            backed = bp.to_string_lossy().to_string();
        }
        if fs::copy(src_f, &dest).is_ok() {
            installed.push(json!({"dest": dest.to_string_lossy(), "rel": dest_rel, "backed_up": backed}));
        }
    };

    for e in WalkDir::new(&work_root).into_iter().filter_map(|e| e.ok()) {
        if !e.file_type().is_file() { continue; }
        let lfn = e.file_name().to_string_lossy().to_lowercase();
        if skip.contains(&lfn.as_str()) || lfn.ends_with(".md") || lfn.ends_with(".reg") { continue; }
        let rel = e.path().strip_prefix(&work_root).map(|r| r.to_string_lossy().replace('\\', "/")).unwrap_or_default();
        if (!wrapper_name.is_empty() && lfn == wrapper_name) || (wrapper_name.is_empty() && lfn == "optiscaler.dll") {
            stage_copy(e.path(), proxy);
        } else {
            stage_copy(e.path(), &rel);
        }
    }

    let mut has_nr = insp.get("has_dlss_nr").and_then(|v| v.as_bool()).unwrap_or(false);
    if !dlss_nr_path.is_empty() && Path::new(dlss_nr_path).is_file() {
        let nr_name = Path::new(dlss_nr_path).file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_else(|| "nvngx_dlssnr.dll".into());
        stage_copy(Path::new(dlss_nr_path), &nr_name);
        has_nr = true;
    }

    let dx12 = options.get("dx12_upscaler").and_then(|v| v.as_str()).unwrap_or("auto");
    let _ = save_optiscaler_ini(game, Some(&vec![("Upscalers".into(), vec![("Dx12Upscaler".into(), dx12.into())])]), None);

    let pkg_name = insp.get("name").and_then(|v| v.as_str()).unwrap_or("OptiScaler").to_string();
    let manifest_obj = json!({
        "package_name": pkg_name,
        "proxy_dll": proxy,
        "installed_at": now_unix(),
        "has_dlss_nr": has_nr,
        "installed_files": installed
    });
    if let Some(par) = mf.parent() { let _ = fs::create_dir_all(par); }
    let _ = fs::write(&mf, serde_json::to_vec_pretty(&manifest_obj).unwrap_or_default());
    let _ = fs::remove_dir_all(&tmp_ext);

    if let Some(gid) = game.get("id").and_then(|v| v.as_str()) {
        storage.update_game(gid, &json!({"optiscaler": {"installed": true, "proxy_dll": proxy, "dlss_nr": has_nr, "package_name": pkg_name, "installed_at": now_unix()}}));
    }
    json!({"ok": true, "file_count": installed.len(), "proxy_dll": proxy})
}

pub fn remove_optiscaler(storage: &Storage, game: &Value) -> Value {
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    let mf = manifest_file(install_dir);
    let mut removed = 0usize;
    let mut restored = 0usize;
    if mf.is_file() {
        if let Ok(txt) = fs::read_to_string(&mf) {
            if let Ok(js) = serde_json::from_str::<Value>(&txt) {
                if let Some(arr) = js.get("installed_files").and_then(|v| v.as_array()) {
                    for ent in arr {
                        let dest = Path::new(ent.get("dest").and_then(|v| v.as_str()).unwrap_or(""));
                        let bak = ent.get("backed_up").and_then(|v| v.as_str()).unwrap_or("");
                        if !bak.is_empty() && Path::new(bak).is_file() {
                            if fs::copy(bak, dest).is_ok() {
                                let _ = fs::remove_file(bak);
                                restored += 1;
                            }
                        } else if dest.is_file() && fs::remove_file(dest).is_ok() {
                            removed += 1;
                        }
                    }
                }
            }
        }
        let _ = fs::remove_file(&mf);
    }
    if let Some(gid) = game.get("id").and_then(|v| v.as_str()) {
        storage.update_game(gid, &json!({"optiscaler": {"installed": false, "proxy_dll": "", "dlss_nr": false, "package_name": "", "installed_at": 0}}));
    }
    json!({"ok": true, "removed": removed, "restored": restored})
}

pub fn apply_unified_studio(_storage: &Storage, game: &Value, cfg: &Value) -> Value {
    let b = |k: &str, d: bool| cfg.get(k).and_then(|v| v.as_bool()).unwrap_or(d);
    let s = |k: &str, d: &str| cfg.get(k).and_then(|v| v.as_str()).map(|x| x.trim().to_string()).filter(|x| !x.is_empty()).unwrap_or_else(|| d.to_string());
    let sr_mode = s("sr_mode", "off").to_lowercase();
    let drs_lock = b("drs_lock", true);
    let fsr4_on = b("fsr4_nvidia_enabled", false);
    let fsr4_mode = s("fsr4_mode", "fsr31").to_lowercase();
    let dx12 = if fsr4_on { if fsr4_mode == "fsr4" { "fsr4".into() } else { "fsr31".into() } } else { s("dx12_upscaler", "auto").to_lowercase() };

    let dlss_kvs = match sr_mode.as_str() {
        "off" => vec![("RenderPresetOverride".into(), "false".into()), ("RenderPresetForAll".into(), "auto".into())],
        "preset_only" | "global_scale_preset" => {
            let gp = s("sr_all", "auto");
            vec![("RenderPresetOverride".into(), if gp != "auto" { "true" } else { "false" }.into()), ("RenderPresetForAll".into(), gp)]
        }
        _ => vec![
            ("RenderPresetOverride".into(), "true".into()),
            ("RenderPresetForAll".into(), "auto".into()),
            ("RenderPresetDLAA".into(), s("sr_dlaa", "auto")),
            ("RenderPresetUltraQuality".into(), s("sr_ultra_quality", "auto")),
            ("RenderPresetQuality".into(), s("sr_quality", "auto")),
            ("RenderPresetBalanced".into(), s("sr_balanced", "auto")),
            ("RenderPresetPerformance".into(), s("sr_performance", "auto")),
            ("RenderPresetUltraPerformance".into(), s("sr_ultra_performance", "auto")),
        ],
    };
    let ratio_kvs = if sr_mode == "global_scale_preset" {
        vec![("UpscaleRatioOverrideEnabled".into(), "true".into()), ("UpscaleRatioOverrideValue".into(), s("global_ratio", "1.5"))]
    } else {
        vec![("UpscaleRatioOverrideEnabled".into(), "false".into()), ("UpscaleRatioOverrideValue".into(), "auto".into())]
    };
    let qual_kvs = if sr_mode == "per_quality" {
        vec![
            ("QualityRatioOverrideEnabled".into(), "true".into()),
            ("DrsMinOverrideEnabled".into(), if drs_lock { "true" } else { "false" }.into()),
            ("DrsMaxOverrideEnabled".into(), if drs_lock { "true" } else { "false" }.into()),
            ("QualityRatioDLAA".into(), s("scale_dlaa", "auto")),
            ("QualityRatioUltraQuality".into(), s("scale_ultra_quality", "auto")),
            ("QualityRatioQuality".into(), s("scale_quality", "auto")),
            ("QualityRatioBalanced".into(), s("scale_balanced", "auto")),
            ("QualityRatioPerformance".into(), s("scale_performance", "auto")),
            ("QualityRatioUltraPerformance".into(), s("scale_ultra_performance", "auto")),
        ]
    } else {
        vec![
            ("QualityRatioOverrideEnabled".into(), "false".into()),
            ("DrsMinOverrideEnabled".into(), if sr_mode == "global_scale_preset" && drs_lock { "true" } else { "false" }.into()),
            ("DrsMaxOverrideEnabled".into(), if sr_mode == "global_scale_preset" && drs_lock { "true" } else { "false" }.into()),
        ]
    };

    let updates = vec![
        ("DLSS".into(), dlss_kvs),
        ("UpscaleRatio".into(), ratio_kvs),
        ("QualityOverrides".into(), qual_kvs),
        ("Sharpness".into(), vec![("OverrideSharpness".into(), if b("sharpness_override", false) { "true" } else { "false" }.into()), ("Sharpness".into(), s("sharpness", "0.30"))]),
        ("Upscalers".into(), vec![("Dx12Upscaler".into(), dx12), ("VulkanUpscaler".into(), s("vulkan_upscaler", "auto"))]),
        ("FSR".into(), vec![("Fsr4Update".into(), if fsr4_on { "true" } else { "false" }.into())]),
        ("Config".into(), vec![("Fsr4GpuSupport".into(), if fsr4_on { "2" } else { "auto" }.into())]),
        ("FSR4".into(), vec![("NonLinearColorSpace".into(), if fsr4_on && b("fsr4_nonlinear", false) { "true" } else { "false" }.into())]),
        ("DLSSD".into(), vec![
            ("RenderPresetOverride".into(), if b("rr_override", false) { "true" } else { "false" }.into()),
            ("RenderPresetForAll".into(), s("rr_all", "auto")),
            ("RenderPresetDLAA".into(), s("rr_dlaa", "auto")),
            ("RenderPresetQuality".into(), s("rr_quality", "auto")),
            ("RenderPresetBalanced".into(), s("rr_balanced", "auto")),
            ("RenderPresetPerformance".into(), s("rr_performance", "auto")),
            ("RenderPresetUltraPerformance".into(), s("rr_ultra_performance", "auto")),
        ]),
        ("FrameGen".into(), vec![
            ("FGType".into(), s("fg_type", "auto")),
            ("FGInput".into(), s("fg_input", "auto")),
            ("FGOutput".into(), s("fg_output", "auto")),
            ("InterpolationCount".into(), s("fg_multiplier", "auto")),
        ]),
        ("OptiFG".into(), vec![
            ("Enabled".into(), if b("fg_enabled", false) { "true" } else { "false" }.into()),
            ("HUDFix".into(), if b("fg_hudfix", false) { "true" } else { "false" }.into()),
            ("HUDFixLimit".into(), s("fg_hudfix_limit", "1")),
            ("AllowAsync".into(), if b("fg_async", false) { "true" } else { "false" }.into()),
            ("ScaleDepth".into(), if b("fg_scale_depth", false) { "true" } else { "false" }.into()),
            ("ResourceFlip".into(), if b("fg_resource_flip", false) { "true" } else { "false" }.into()),
        ]),
        ("DLSSG".into(), vec![
            ("InterpolationCount".into(), s("fg_multiplier", "auto")),
            ("RenderPreset".into(), s("fg_preset", "auto")),
            ("DynamicMFG".into(), if b("fg_dynamic_mfg", false) { "true" } else { "false" }.into()),
        ]),
        ("Framerate".into(), vec![("FramerateLimit".into(), s("framerate_limit", "auto"))]),
        ("DLSSNR".into(), vec![
            ("Enabled".into(), if b("nr_enabled", false) { "true" } else { "false" }.into()),
            ("ModelResolutionScale".into(), s("nr_scale", "1.0")),
            ("IntervalPass".into(), s("nr_interval", "1")),
        ]),
    ];

    let mut res = save_optiscaler_ini(game, Some(&updates), None);
    res["status"] = get_optiscaler_status(game);
    res
}

pub fn fetch_optiscaler_releases(storage: &Storage, force: bool, include_pre: bool) -> Value {
    let cache = storage.paths.optiscaler_vault_dir.join("releases_cache.json");
    let _ = fs::create_dir_all(&storage.paths.optiscaler_vault_dir);
    let mut raw: Option<Vec<Value>> = None;
    let mut src = "cache";
    let mut err_note = String::new();
    let has_7z = find_7z_exe(&storage.paths).is_some();

    if !force && cache.is_file() {
        if let Ok(m) = cache.metadata().and_then(|m| m.modified()) {
            if SystemTime::now().duration_since(m).map(|d| d.as_secs() < 6 * 3600).unwrap_or(false) {
                raw = fs::read_to_string(&cache).ok().and_then(|t| serde_json::from_str(&t).ok());
            }
        }
    }
    if raw.is_none() {
        if let Ok(c) = Client::builder().user_agent("KestrelLauncher/1.0").timeout(Duration::from_secs(12)).build() {
            match c.get(OPTI_API).header("Accept", "application/vnd.github+json").send() {
                Ok(r) if r.status().is_success() => {
                    if let Ok(v) = r.json::<Vec<Value>>() {
                        let _ = fs::write(&cache, serde_json::to_vec(&v).unwrap_or_default());
                        raw = Some(v);
                        src = "github";
                    }
                }
                Ok(r) => err_note = format!("HTTP {}", r.status().as_u16()),
                Err(e) => err_note = e.to_string(),
            }
        }
    }
    if raw.is_none() && cache.is_file() {
        raw = fs::read_to_string(&cache).ok().and_then(|t| serde_json::from_str(&t).ok());
        src = "offline-cache";
    }
    let raw = match raw {
        Some(v) => v,
        None => return json!({"ok": false, "error": format!("Could not reach OptiScaler releases ({}).", err_note), "releases": [], "has_7z": has_7z}),
    };

    let mut releases = Vec::new();
    for rel in raw {
        if rel.get("draft").and_then(|v| v.as_bool()).unwrap_or(false) { continue; }
        let is_pre = rel.get("prerelease").and_then(|v| v.as_bool()).unwrap_or(false);
        if is_pre && !include_pre { continue; }
        let tag = rel.get("tag_name").and_then(|v| v.as_str()).unwrap_or("");
        if tag.is_empty() { continue; }
        let best = rel.get("assets").and_then(|v| v.as_array()).and_then(|arr| {
            arr.iter().find(|a| {
                let n = a.get("name").and_then(|v| v.as_str()).unwrap_or("").to_lowercase();
                (n.ends_with(".7z") || n.ends_with(".zip")) && !n.contains("source")
            })
        });
        if let Some(a) = best {
            let aname = a.get("name").and_then(|v| v.as_str()).unwrap_or("");
            let dl = a.get("browser_download_url").and_then(|v| v.as_str()).unwrap_or("");
            if !dl.starts_with("https://") { continue; }
            let sz = a.get("size").and_then(|v| v.as_u64()).unwrap_or(0);
            let safe_tag: String = tag.chars().filter(|c| c.is_ascii_alphanumeric() || *c == '.' || *c == '-' || *c == '_').collect();
            let lf = storage.paths.optiscaler_vault_dir.join(format!("OptiScaler_{}", safe_tag)).join(aname);
            releases.push(json!({
                "tag": tag,
                "name": rel.get("name").and_then(|v| v.as_str()).unwrap_or(tag),
                "prerelease": is_pre,
                "published_at": rel.get("published_at").and_then(|v| v.as_str()).unwrap_or("").chars().take(10).collect::<String>(),
                "html_url": rel.get("html_url").and_then(|v| v.as_str()).unwrap_or(""),
                "notes": rel.get("body").and_then(|v| v.as_str()).unwrap_or("").chars().take(450).collect::<String>(),
                "asset_name": aname,
                "download_url": dl,
                "size_bytes": sz,
                "size_mb": ((sz as f64 / (1024.0 * 1024.0)) * 100.0).round() / 100.0,
                "downloaded": lf.is_file(),
                "local_path": if lf.is_file() { lf.to_string_lossy().to_string() } else { String::new() }
            }));
        }
    }
    json!({
        "ok": true,
        "source": src,
        "has_7z": has_7z,
        "latest": releases.first().cloned().unwrap_or(Value::Null),
        "releases": releases
    })
}

pub fn download_optiscaler_release(storage: &Storage, version: &str, asset_name: &str, download_url: &str) -> Value {
    let parsed = match url::Url::parse(download_url) { Ok(u) => u, Err(_) => return json!({"ok": false, "error": "Invalid URL."}) };
    let host = parsed.host_str().unwrap_or("").to_lowercase();
    if parsed.scheme() != "https" || !ALLOWED_HOSTS.iter().any(|h| host == *h || host.ends_with(&format!(".{}", h))) {
        return json!({"ok": false, "error": "Download URL must be an official GitHub HTTPS release link."});
    }
    let safe_asset = Path::new(asset_name).file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
    let safe_ver: String = version.chars().filter(|c| c.is_ascii_alphanumeric() || *c == '.' || *c == '-' || *c == '_').collect();
    let dest_dir = storage.paths.optiscaler_vault_dir.join(format!("OptiScaler_{}", safe_ver));
    let _ = fs::create_dir_all(&dest_dir);
    let dest = dest_dir.join(&safe_asset);
    let tmp = dest.with_extension("kestrel_tmp");

    let client = match Client::builder().user_agent("KestrelLauncher/1.0").timeout(Duration::from_secs(120)).build() {
        Ok(c) => c,
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };
    let mut resp = match client.get(download_url).send() {
        Ok(r) if r.status().is_success() => r,
        Ok(r) => return json!({"ok": false, "error": format!("HTTP {}", r.status().as_u16())}),
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };
    let mut out = match File::create(&tmp) { Ok(f) => f, Err(e) => return json!({"ok": false, "error": e.to_string()}) };
    let mut total = 0u64;
    let mut buf = vec![0u8; 65536];
    loop {
        match resp.read(&mut buf) {
            Ok(0) => break,
            Ok(n) => {
                total += n as u64;
                if total > 250 * 1024 * 1024 {
                    let _ = fs::remove_file(&tmp);
                    return json!({"ok": false, "error": "Archive exceeded 250 MB safety limit."});
                }
                if out.write_all(&buf[..n]).is_err() { return json!({"ok": false, "error": "Write failed."}); }
            }
            Err(e) => { let _ = fs::remove_file(&tmp); return json!({"ok": false, "error": e.to_string()}); }
        }
    }
    drop(out);
    if let Err(e) = fs::rename(&tmp, &dest) { return json!({"ok": false, "error": e.to_string()}); }
    let insp = inspect_optiscaler_source(&storage.paths, &dest.to_string_lossy());
    if !insp.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
        return json!({"ok": false, "error": insp.get("error").and_then(|v| v.as_str()).unwrap_or("Archive invalid.")});
    }
    storage.update_settings(&json!({"optiscaler_source_path": dest.to_string_lossy()}));
    let mut pkgs: Vec<Value> = storage.get_optiscaler_packages().into_iter().filter(|p| {
        p.get("path").and_then(|x| x.as_str()).map(|s| !s.eq_ignore_ascii_case(&dest.to_string_lossy())).unwrap_or(true)
    }).collect();
    let entry = json!({
        "id": &Uuid::new_v4().simple().to_string()[..8],
        "name": format!("OptiScaler {} ({})", version, safe_asset),
        "path": dest.to_string_lossy(),
        "has_dlss_nr": insp.get("has_dlss_nr").and_then(|v| v.as_bool()).unwrap_or(false),
        "kind": insp.get("kind").and_then(|v| v.as_str()).unwrap_or("7z"),
        "added_at": now_unix()
    });
    pkgs.insert(0, entry.clone());
    storage.set_optiscaler_packages(pkgs);
    json!({"ok": true, "path": dest.to_string_lossy(), "package": entry, "size_mb": ((total as f64 / (1024.0 * 1024.0)) * 100.0).round() / 100.0})
}
