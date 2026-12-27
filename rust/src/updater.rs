//! Seamless in-app updater (manifest JSON, GitHub Releases, and local .exe/.zip packages).

use once_cell::sync::Lazy;
use regex::Regex;
use reqwest::blocking::Client;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::env;
use std::fs::{self, File};
use std::io::{self, Read, Write};
use std::path::Path;
use std::process::Command;
use std::time::Duration;
use zip::ZipArchive;

use crate::cloud_sync::create_local_safety_snapshot;
use crate::storage::{APP_VERSION, Storage};

static DIGITS: Lazy<Regex> = Lazy::new(|| Regex::new(r"\d+").unwrap());
const MAX_UPDATE_BYTES: u64 = 250 * 1024 * 1024;

pub fn parse_version(v: &str) -> Vec<u64> {
    let vals: Vec<u64> = DIGITS
        .find_iter(v)
        .take(4)
        .filter_map(|m| m.as_str().parse::<u64>().ok())
        .collect();
    if vals.is_empty() { vec![0] } else { vals }
}

pub fn is_newer_version(cand: &str, cur: &str) -> bool {
    let a = parse_version(cand);
    let b = parse_version(cur);
    let w = a.len().max(b.len());
    for i in 0..w {
        let av = *a.get(i).unwrap_or(&0);
        let bv = *b.get(i).unwrap_or(&0);
        if av != bv {
            return av > bv;
        }
    }
    false
}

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

pub fn check_for_updates(storage: &Storage) -> Value {
    let s = storage.get_settings();
    let manifest_url = s.get("update_manifest_url").and_then(|v| v.as_str()).unwrap_or("").trim().to_string();
    let gh_repo = s.get("update_github_repo").and_then(|v| v.as_str()).unwrap_or("").trim().trim_matches('/').to_string();
    let channel = s.get("update_channel").and_then(|v| v.as_str()).unwrap_or("stable").to_lowercase();

    if manifest_url.is_empty() && gh_repo.is_empty() {
        return json!({
            "ok": true,
            "configured": false,
            "current_version": APP_VERSION,
            "update_available": false,
            "message": "No update server configured yet. Add a manifest URL or GitHub repo (owner/repo), or install a local update package (.exe / .zip)."
        });
    }

    let client = match Client::builder().user_agent(format!("KestrelLauncher/{}", APP_VERSION)).timeout(Duration::from_secs(12)).build() {
        Ok(c) => c,
        Err(e) => return json!({"ok": false, "configured": true, "current_version": APP_VERSION, "error": e.to_string()}),
    };

    if !manifest_url.is_empty() {
        if !manifest_url.starts_with("https://") {
            return json!({"ok": false, "configured": true, "current_version": APP_VERSION, "error": "Update manifest URL must use https://."});
        }
        let data: Value = match client.get(&manifest_url).send().and_then(|r| r.json()) {
            Ok(v) => v,
            Err(e) => return json!({"ok": false, "configured": true, "current_version": APP_VERSION, "error": e.to_string()}),
        };
        let ver = data.get("version").and_then(|v| v.as_str()).unwrap_or("");
        let dl = data.get("download_url").and_then(|v| v.as_str()).unwrap_or("");
        if ver.is_empty() || !dl.starts_with("https://") {
            return json!({"ok": false, "configured": true, "current_version": APP_VERSION, "error": "Invalid update manifest format."});
        }
        return json!({
            "ok": true,
            "configured": true,
            "source": "manifest",
            "current_version": APP_VERSION,
            "latest_version": ver,
            "update_available": is_newer_version(ver, APP_VERSION),
            "download_url": dl,
            "sha256": data.get("sha256").and_then(|v| v.as_str()).unwrap_or("").to_lowercase(),
            "notes": data.get("notes").and_then(|v| v.as_str()).unwrap_or(""),
            "published_at": data.get("published_at").and_then(|v| v.as_str()).unwrap_or(""),
            "kind": if dl.to_lowercase().ends_with(".exe") { "exe" } else { "zip" }
        });
    }

    let ep = if channel == "beta" {
        format!("https://api.github.com/repos/{}/releases", gh_repo)
    } else {
        format!("https://api.github.com/repos/{}/releases/latest", gh_repo)
    };
    let raw: Value = match client.get(&ep).header("Accept", "application/vnd.github+json").send().and_then(|r| r.json()) {
        Ok(v) => v,
        Err(e) => return json!({"ok": false, "configured": true, "current_version": APP_VERSION, "error": e.to_string()}),
    };
    let rel = if let Some(arr) = raw.as_array() { arr.first() } else { Some(&raw) };
    let rel = match rel { Some(r) => r, None => return json!({"ok": true, "configured": true, "current_version": APP_VERSION, "update_available": false}) };
    let tag = rel.get("tag_name").and_then(|v| v.as_str()).unwrap_or("");
    let chosen = rel.get("assets").and_then(|v| v.as_array()).and_then(|arr| {
        arr.iter().find(|a| {
            let n = a.get("name").and_then(|v| v.as_str()).unwrap_or("").to_lowercase();
            n.ends_with(".exe") && n.contains("setup")
        }).or_else(|| {
            arr.iter().find(|a| a.get("name").and_then(|v| v.as_str()).unwrap_or("").to_lowercase().ends_with(".zip"))
        })
    });
    if let Some(a) = chosen {
        let dl = a.get("browser_download_url").and_then(|v| v.as_str()).unwrap_or("");
        return json!({
            "ok": true,
            "configured": true,
            "source": "github",
            "current_version": APP_VERSION,
            "latest_version": tag,
            "update_available": is_newer_version(tag, APP_VERSION),
            "download_url": dl,
            "sha256": "",
            "notes": rel.get("body").and_then(|v| v.as_str()).unwrap_or(""),
            "published_at": rel.get("published_at").and_then(|v| v.as_str()).unwrap_or("").chars().take(10).collect::<String>(),
            "kind": if dl.to_lowercase().ends_with(".exe") { "exe" } else { "zip" }
        });
    }
    json!({"ok": true, "configured": true, "current_version": APP_VERSION, "latest_version": tag, "update_available": false})
}

pub fn apply_local_update_package(storage: &Storage, pkg_path: &str) -> Value {
    let p = Path::new(pkg_path);
    if !p.is_file() {
        return json!({"ok": false, "error": "Update file not found."});
    }
    let ext = p.extension().and_then(|e| e.to_str()).unwrap_or("").to_lowercase();
    if ext != "exe" && ext != "zip" {
        return json!({"ok": false, "error": "Select a Kestrel Setup (.exe) or update archive (.zip)."});
    }
    let _ = create_local_safety_snapshot(storage);

    if ext == "exe" {
        let dir_arg = format!("--dir={}", storage.paths.app_root.to_string_lossy());
        return match Command::new(p).args(["--silent", "--upgrade", &dir_arg, "--relaunch"]).spawn() {
            Ok(_) => json!({"ok": true, "mode": "exe", "restart_required": true, "message": "Launching silent updater — Kestrel will restart automatically."}),
            Err(e) => json!({"ok": false, "error": e.to_string()}),
        };
    }

    // Validate zip contains no data/ overwrite
    if let Ok(f) = File::open(p) {
        if let Ok(mut za) = ZipArchive::new(f) {
            for i in 0..za.len() {
                if let Ok(e) = za.by_index(i) {
                    let n = e.name().replace('\\', "/").to_lowercase();
                    if n.contains("..") || n.starts_with("data/") {
                        return json!({"ok": false, "error": format!("Unsafe entry in update archive: {}", e.name())});
                    }
                }
            }
        }
    }

    let pid = std::process::id();
    let app_root = storage.paths.app_root.to_string_lossy().to_string();
    let exe_path = env::current_exe().map(|x| x.to_string_lossy().to_string()).unwrap_or_default();
    let ps1 = env::temp_dir().join("kestrel_rust_update.ps1");
    let script = format!(
        r#"$ErrorActionPreference="SilentlyContinue"
for($i=0;$i -lt 40;$i++){{ if(-not (Get-Process -Id {pid} -EA SilentlyContinue)){{break}}; Start-Sleep -Milliseconds 300 }}
$stage=Join-Path $env:TEMP "kestrel_patch_stage"
if(Test-Path $stage){{ Remove-Item $stage -Recurse -Force }}
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::ExtractToDirectory("{zip}",$stage)
Get-ChildItem $stage -Recurse -File | ForEach-Object {{
  $rel=$_.FullName.Substring($stage.Length).TrimStart('\','/')
  if($rel.ToLower().StartsWith("data")){{ return }}
  $dst=Join-Path "{root}" $rel
  $par=Split-Path -Parent $dst
  if(-not (Test-Path $par)){{ New-Item -ItemType Directory -Path $par -Force | Out-Null }}
  Copy-Item -LiteralPath $_.FullName -Destination $dst -Force
}}
Remove-Item $stage -Recurse -Force
Start-Process -FilePath "{exe}" -WorkingDirectory "{root}"
"#,
        pid = pid,
        zip = pkg_path.replace('"', "`\""),
        root = app_root.replace('"', "`\""),
        exe = exe_path.replace('"', "`\"")
    );
    let _ = fs::write(&ps1, script);
    let _ = Command::new("powershell")
        .args(["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", &ps1.to_string_lossy()])
        .spawn();
    json!({"ok": true, "mode": "zip", "restart_required": true, "message": "Applying update — Kestrel will restart automatically."})
}

pub fn download_and_apply_update(storage: &Storage, download_url: &str, expected_sha: &str, version: &str) -> Value {
    if !download_url.starts_with("https://") {
        return json!({"ok": false, "error": "Update download URL must use https://."});
    }
    let client = match Client::builder().user_agent(format!("KestrelLauncher/{}", APP_VERSION)).timeout(Duration::from_secs(180)).build() {
        Ok(c) => c,
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };
    let mut resp = match client.get(download_url).send() {
        Ok(r) if r.status().is_success() => r,
        Ok(r) => return json!({"ok": false, "error": format!("Download failed (HTTP {}).", r.status().as_u16())}),
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };
    let ext = if download_url.to_lowercase().contains(".exe") { "exe" } else { "zip" };
    let dl_dir = storage.paths.data_dir.join("_updates");
    let _ = fs::create_dir_all(&dl_dir);
    let safe_ver: String = version.chars().filter(|c| c.is_ascii_alphanumeric() || *c == '.' || *c == '-' || *c == '_').collect();
    let dest = dl_dir.join(format!("Kestrel_Update_{}.{}", if safe_ver.is_empty() { "latest" } else { &safe_ver }, ext));
    let mut out = match File::create(&dest) {
        Ok(f) => f,
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };
    let mut total = 0u64;
    let mut buf = vec![0u8; 65536];
    loop {
        match resp.read(&mut buf) {
            Ok(0) => break,
            Ok(n) => {
                total += n as u64;
                if total > MAX_UPDATE_BYTES {
                    let _ = fs::remove_file(&dest);
                    return json!({"ok": false, "error": "Update exceeded 250 MB safety limit."});
                }
                if out.write_all(&buf[..n]).is_err() {
                    return json!({"ok": false, "error": "Disk write failed."});
                }
            }
            Err(e) => {
                let _ = fs::remove_file(&dest);
                return json!({"ok": false, "error": e.to_string()});
            }
        }
    }
    drop(out);
    if !expected_sha.trim().is_empty() && sha256_file(&dest) != expected_sha.trim().to_lowercase() {
        let _ = fs::remove_file(&dest);
        return json!({"ok": false, "error": "SHA-256 checksum mismatch — update aborted."});
    }
    let _ = io::stdout().flush();
    apply_local_update_package(storage, &dest.to_string_lossy())
}
