//! Complete JSON RPC bridge matching every window.pywebview.api method expected by the Kestrel UI.

use base64::{engine::general_purpose::STANDARD, Engine as _};
use once_cell::sync::Lazy;
use regex::Regex;
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Instant;
use uuid::Uuid;

use crate::achievements;
use crate::cloud_sync;
use crate::config_fx;
use crate::covers;
use crate::dlss_manager;
use crate::genres;
use crate::hardware;
use crate::hltb;
use crate::launcher::GameLauncher;
use crate::media;
use crate::nexus;
use crate::optiscaler;
use crate::perf_estimator;
use crate::ranking_search;
use crate::saves;
use crate::scanner;
use crate::storage::{now_unix, Storage, APP_NAME, APP_REPO_SLUG, APP_REPO_URL, APP_VERSION};
use crate::ue_tweaker;
use crate::updater;
use crate::win_media;

#[derive(Clone, Debug)]
pub enum WinCmd {
    InitChrome,
    SetTheme(String),
    StartDrag,
    StartResize(String),
    StopDrag,
    ToggleMaximize,
    Minimize,
    HideToTray,
    RestoreFromTray,
    DisposeTray,
    SaveGeometry,
    Close,
    PushEvent(String),
    DestroyAfter(u64),
}

#[derive(Clone)]
pub struct AppState {
    pub storage: Storage,
    pub launcher: GameLauncher,
    pub port: u16,
    pub events: Arc<Mutex<Vec<Value>>>,
    pub win_tx: Arc<Mutex<Option<tao::event_loop::EventLoopProxy<WinCmd>>>>,
    pub is_maximized: Arc<Mutex<bool>>,
    pub file_exists_cache: Arc<Mutex<HashMap<String, (Instant, bool)>>>,
}

impl AppState {
    pub fn invalidate_file_cache(&self) {
        if let Ok(mut c) = self.file_exists_cache.lock() {
            c.clear();
        }
    }

    fn path_is_file_cached(&self, local_path: &str) -> bool {
        if local_path.is_empty() { return false; }
        if let Ok(c) = self.file_exists_cache.lock() {
            if let Some((ts, ok)) = c.get(local_path) {
                if ts.elapsed().as_secs() < 10 {
                    return *ok;
                }
            }
        }
        let ok = Path::new(local_path).is_file();
        if let Ok(mut c) = self.file_exists_cache.lock() {
            if c.len() > 2048 { c.clear(); }
            c.insert(local_path.to_string(), (Instant::now(), ok));
        }
        ok
    }

    pub fn push_event(&self, ev: Value) {
        if let Ok(mut q) = self.events.lock() {
            q.push(ev.clone());
        }
        if let Ok(guard) = self.win_tx.lock() {
            if let Some(proxy) = guard.as_ref() {
                let js = format!("window.__agEvent && window.__agEvent({});", ev);
                let _ = proxy.send_event(WinCmd::PushEvent(js));
            }
        }
    }

    pub fn media_url(&self, local_path: &str) -> String {
        if !self.path_is_file_cached(local_path) { return String::new(); }
        let p = Path::new(local_path);
        let name = p.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
        if let Ok(rel) = p.strip_prefix(&self.storage.paths.covers_dir) {
            return format!("http://127.0.0.1:{}/covers/{}", self.port, rel.to_string_lossy().replace('\\', "/"));
        }
        if let Ok(rel) = p.strip_prefix(&self.storage.paths.ranking_assets_dir) {
            return format!("http://127.0.0.1:{}/ranking_assets/{}", self.port, rel.to_string_lossy().replace('\\', "/"));
        }
        format!("http://127.0.0.1:{}/covers/{}", self.port, name)
    }

    pub fn decorate_game(&self, mut g: Value) -> Value {
        let cp = g.get("cover_path").and_then(|v| v.as_str()).unwrap_or("").to_string();
        let hp = g.get("hero_path").and_then(|v| v.as_str()).unwrap_or("").to_string();
        let gid = g.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string();
        g["cover_url"] = json!(self.media_url(&cp));
        g["hero_url"] = json!(self.media_url(&hp));
        g["is_running"] = json!(self.launcher.is_running(&gid));
        g
    }

    fn send_win(&self, cmd: WinCmd) {
        if let Ok(guard) = self.win_tx.lock() {
            if let Some(p) = guard.as_ref() {
                let _ = p.send_event(cmd);
            }
        }
    }
}

fn s_arg(args: &[Value], i: usize) -> String {
    args.get(i).and_then(|v| match v {
        Value::String(s) => Some(s.clone()),
        Value::Number(n) => Some(n.to_string()),
        _ => None,
    }).unwrap_or_default()
}

fn b_arg(args: &[Value], i: usize, d: bool) -> bool {
    args.get(i).and_then(|v| v.as_bool()).unwrap_or(d)
}

fn i_arg(args: &[Value], i: usize, d: i64) -> i64 {
    args.get(i).and_then(|v| v.as_i64()).unwrap_or(d)
}

fn f_arg(args: &[Value], i: usize, d: f64) -> f64 {
    args.get(i).and_then(|v| match v {
        Value::Number(n) => n.as_f64(),
        Value::String(s) => s.trim().parse::<f64>().ok(),
        _ => None,
    }).unwrap_or(d)
}

fn scrub_usernames(text: &str) -> String {
    static RE_WIN: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)([A-Z]:\\Users\\)[^\\/\s]+").unwrap());
    static RE_NIX: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)(/home/)[^/\s]+").unwrap());
    let s1 = RE_WIN.replace_all(text, "${1}<user>");
    RE_NIX.replace_all(&s1, "${1}<user>").into_owned()
}

fn create_windows_shortcut(lnk_path: &Path, target: &str, args: &str, work_dir: &str, desc: &str) -> bool {
    let ps = format!(
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{}');$s.TargetPath='{}';$s.Arguments='{}';$s.WorkingDirectory='{}';$s.Description='{}';$s.Save()",
        lnk_path.to_string_lossy().replace('\'', "''"),
        target.replace('\'', "''"),
        args.replace('\'', "''"),
        work_dir.replace('\'', "''"),
        desc.replace('\'', "''")
    );
    Command::new("powershell").args(["-NoProfile", "-Command", &ps]).status().map(|s| s.success()).unwrap_or(false)
}

fn parse_rfd_filters(dlg: rfd::FileDialog, file_types: Option<&Vec<Value>>) -> rfd::FileDialog {
    let mut d = dlg;
    if let Some(types) = file_types {
        for ft in types {
            if let Some(s) = ft.as_str() {
                // "Images (*.png;*.jpg)" -> label, ["png", "jpg"]
                if let (Some(lp), Some(rp)) = (s.find('('), s.rfind(')')) {
                    let lbl = s[..lp].trim();
                    let exts: Vec<String> = s[lp + 1..rp]
                        .split(';')
                        .map(|e| e.trim().trim_start_matches("*.").to_string())
                        .filter(|e| !e.is_empty() && e != "*")
                        .collect();
                    if !exts.is_empty() {
                        let refs: Vec<&str> = exts.iter().map(|x| x.as_str()).collect();
                        d = d.add_filter(lbl, &refs);
                    }
                }
            }
        }
    }
    d
}

pub fn dispatch(state: &AppState, method: &str, args: &[Value]) -> Value {
    let st = &state.storage;
    let paths = &st.paths;

    match method {
        // ---- Logging ----
        "log_client_error" => {
            let line = format!("[JS {}] {} {}\n", s_arg(args, 0), s_arg(args, 1), s_arg(args, 2));
            let _ = fs::OpenOptions::new().create(true).append(true).open(paths.logs_dir.join("app.log"))
                .and_then(|mut f| std::io::Write::write_all(&mut f, line.as_bytes()));
            json!({"ok": true})
        }

        // ---- Window Controls ----
        "win_init_chrome" => {
            state.send_win(WinCmd::InitChrome);
            let is_max = *state.is_maximized.lock().unwrap_or_else(|e| e.into_inner());
            json!({"maximized": is_max})
        }
        "win_set_theme_chrome" => { state.send_win(WinCmd::SetTheme(s_arg(args, 0))); json!({"ok": true}) }
        "win_start_drag" => { state.send_win(WinCmd::StartDrag); json!({"ok": true}) }
        "win_start_resize" => { state.send_win(WinCmd::StartResize(s_arg(args, 0))); json!({"ok": true}) }
        "win_stop_drag" => { state.send_win(WinCmd::StopDrag); json!({"ok": true}) }
        "win_toggle_maximize" => {
            state.send_win(WinCmd::ToggleMaximize);
            let cur = *state.is_maximized.lock().unwrap_or_else(|e| e.into_inner());
            json!({"maximized": !cur})
        }
        "win_minimize" => { state.send_win(WinCmd::Minimize); json!({"ok": true}) }
        "win_hide_to_tray" => { state.send_win(WinCmd::HideToTray); json!({"ok": true, "tray": true}) }
        "win_restore_from_tray" => { state.send_win(WinCmd::RestoreFromTray); json!({"ok": true}) }
        "win_dispose_tray" => { state.send_win(WinCmd::DisposeTray); json!({"ok": true}) }
        "win_save_geometry" => { state.send_win(WinCmd::SaveGeometry); json!({"ok": true}) }
        "win_close" => { state.send_win(WinCmd::Close); json!({"ok": true}) }

        // ---- Native File/Folder Dialogs & OS ----
        "pick_file" => {
            let title = { let t = s_arg(args, 0); if t.is_empty() { "Select file".into() } else { t } };
            let dlg = parse_rfd_filters(rfd::FileDialog::new().set_title(&title), args.get(1).and_then(|v| v.as_array()));
            dlg.pick_file().map(|p| json!(p.to_string_lossy())).unwrap_or(json!(""))
        }
        "pick_folder" => {
            let title = { let t = s_arg(args, 0); if t.is_empty() { "Select folder".into() } else { t } };
            rfd::FileDialog::new().set_title(&title).pick_folder().map(|p| json!(p.to_string_lossy())).unwrap_or(json!(""))
        }
        "pick_save_file" => {
            let dname = { let t = s_arg(args, 0); if t.is_empty() { "export.json".into() } else { t } };
            let dlg = parse_rfd_filters(rfd::FileDialog::new().set_file_name(&dname), args.get(1).and_then(|v| v.as_array()));
            dlg.save_file().map(|p| json!(p.to_string_lossy())).unwrap_or(json!(""))
        }
        "open_in_explorer" => {
            let p = s_arg(args, 0);
            if p.is_empty() { return json!({"ok": false, "error": "Empty path."}); }
            let path = Path::new(&p);
            if path.is_file() {
                let _ = Command::new("explorer.exe").args(["/select,", &p]).spawn();
                json!({"ok": true})
            } else if path.exists() {
                let _ = open::that(&p);
                json!({"ok": true})
            } else {
                json!({"ok": false, "error": "Path does not exist."})
            }
        }
        "open_url" => {
            let u = s_arg(args, 0);
            if u.starts_with("http://") || u.starts_with("https://") {
                let _ = open::that(&u);
                json!({"ok": true})
            } else { json!({"ok": false, "error": "Invalid URL."}) }
        }
        "copy_to_clipboard" => {
            let t = s_arg(args, 0);
            match arboard::Clipboard::new().and_then(|mut c| c.set_text(t)) {
                Ok(_) => json!({"ok": true}),
                Err(e) => json!({"ok": false, "error": e.to_string()}),
            }
        }

        // ---- Bootstrap / State / Rankings ----
        "get_bootstrap" => {
            let (settings, games, collections, col_colors, dlss_vault, opti_pkgs) = st.with_library(|lib| {
                let gs: Vec<Value> = lib.get("games").and_then(|v| v.as_array()).map(|arr| {
                    arr.iter().map(|g| state.decorate_game(g.clone())).collect()
                }).unwrap_or_default();
                (
                    lib.get("settings").cloned().unwrap_or(json!({})),
                    gs,
                    lib.get("collections").cloned().unwrap_or(json!([])),
                    lib.get("collection_colors").cloned().unwrap_or(json!({})),
                    lib.get("dlss_vault").cloned().unwrap_or(json!([])),
                    lib.get("optiscaler_packages").cloned().unwrap_or(json!([])),
                )
            });
            json!({
                "app_name": APP_NAME,
                "app_version": APP_VERSION,
                "runtime": "rust",
                "repo_slug": APP_REPO_SLUG,
                "repo_url": APP_REPO_URL,
                "settings": settings,
                "games": games,
                "collections": collections,
                "collection_colors": col_colors,
                "running": state.launcher.get_running_games(),
                "backup_stats": saves::get_total_backup_stats(paths, false),
                "dlss_vault": dlss_vault,
                "optiscaler_packages": opti_pkgs,
                "rankings": st.get_rankings()
            })
        }
        "get_game_record" => st.get_game(&s_arg(args, 0)).map(|g| state.decorate_game(g)).unwrap_or(Value::Null),
        "get_dlss_vault" => Value::Array(st.get_dlss_vault()),
        "get_rankings" => st.get_rankings(),
        "save_rankings" => json!({"ok": true, "rankings": st.set_rankings(args.first().cloned().unwrap_or(json!({})))}),
        "search_ranking_catalog" => ranking_search::search_ranking_catalog(&s_arg(args, 0), &s_arg(args, 1), &s_arg(args, 2)),
        "pick_custom_ranking_image" => {
            let p = match rfd::FileDialog::new().add_filter("Images", &["png","jpg","jpeg","webp"]).pick_file() {
                Some(p) => p,
                None => return json!({"ok": false, "cancelled": true}),
            };
            let ext = p.extension().and_then(|e| e.to_str()).unwrap_or("png").to_lowercase();
            let fname = format!("item_{}.{}", &Uuid::new_v4().simple().to_string()[..10], ext);
            let dest = paths.ranking_assets_dir.join(&fname);
            let _ = fs::create_dir_all(&paths.ranking_assets_dir);
            if let Err(e) = fs::copy(&p, &dest) { return json!({"ok": false, "error": e.to_string()}); }
            json!({"ok": true, "image_url": format!("http://127.0.0.1:{}/ranking_assets/{}", state.port, fname)})
        }
        "save_png_export" => {
            let data_url = s_arg(args, 0);
            let dname = { let s = s_arg(args, 1); if s.is_empty() { "kestrel_ranking.png".into() } else { s } };
            let b64 = match data_url.split_once(',') { Some((_, b)) => b, None => return json!({"ok": false, "error": "Invalid image data."}) };
            let raw = match STANDARD.decode(b64) { Ok(b) => b, Err(e) => return json!({"ok": false, "error": e.to_string()}) };
            let dest = match rfd::FileDialog::new().set_file_name(&dname).add_filter("PNG Image", &["png"]).save_file() {
                Some(d) => d,
                None => return json!({"ok": false, "cancelled": true}),
            };
            match fs::write(&dest, raw) {
                Ok(_) => json!({"ok": true, "path": dest.to_string_lossy()}),
                Err(e) => json!({"ok": false, "error": e.to_string()}),
            }
        }
        "get_hardware" => hardware::get_hardware_info(b_arg(args, 0, false)),
        "rate_hardware" => {
            let hw = hardware::get_hardware_info(false);
            perf_estimator::rate_hardware(paths, &hw, b_arg(args, 0, false))
        }
        "search_perf_titles" => Value::Array(perf_estimator::search_online_titles(&s_arg(args, 0), 10)),
        "estimate_game_perf" => {
            let gid = s_arg(args, 0);
            let mut title = s_arg(args, 1);
            let mut appid = s_arg(args, 2);
            let force = b_arg(args, 3, false);
            let mut eng = String::new();
            let mut installed = false;
            if !gid.is_empty() {
                if let Some(g) = st.get_game(&gid) {
                    if title.is_empty() { title = g.get("title").and_then(|v| v.as_str()).unwrap_or("").to_string(); }
                    if appid.is_empty() { appid = g.get("steam_appid").and_then(|v| v.as_str()).unwrap_or("").to_string(); }
                    eng = g.get("engine").and_then(|v| v.as_str()).unwrap_or("").to_string();
                    installed = true;
                }
            }
            if title.is_empty() && appid.is_empty() {
                return json!({"ok": false, "error": "Enter a game title or select an installed game."});
            }
            let hw = hardware::get_hardware_info(false);
            perf_estimator::estimate_game_performance(paths, &hw, &title, &appid, &eng, installed, force)
        }
        "build_bug_report" => {
            let kind = s_arg(args, 0).to_lowercase();
            let is_feedback = kind == "feedback";
            let label = if is_feedback { "feedback" } else { "bug" };
            let raw_sum = s_arg(args, 1);
            let clean_title = if raw_sum.trim().is_empty() {
                if is_feedback { "Feature idea / feedback" } else { "Bug report" }
            } else {
                raw_sum.trim()
            };
            let full_title = format!("{}{}", if is_feedback { "[Feedback] " } else { "[Bug] " }, clean_title);
            let details_raw = s_arg(args, 2);
            let details_clean = if details_raw.trim().is_empty() {
                "(Describe what happened or what you'd like to see.)".to_string()
            } else {
                scrub_usernames(details_raw.trim())
            };
            let include_hw = b_arg(args, 3, true);
            let include_logs = b_arg(args, 4, true);
            let mode = if paths.app_root.join("installed.flag").is_file() { "installed" } else { "source/portable" };

            let mut sections = vec![
                format!("### {}", if is_feedback { "Feedback / Suggestion" } else { "Description" }),
                details_clean,
                String::new(),
                "### App Info".to_string(),
                format!("- **Version:** `v{}` (Rust beta)", APP_VERSION),
                format!("- **Mode:** `{}`", mode),
            ];
            if include_hw {
                let hw = hardware::get_hardware_info(false);
                let gpu = hw.get("gpu").cloned().unwrap_or(json!({}));
                let disp = hw.get("display").cloned().unwrap_or(json!({}));
                sections.push(format!("- **OS:** {}", hw.get("os").and_then(|v| v.as_str()).unwrap_or("Unknown")));
                sections.push(format!(
                    "- **GPU:** {} ({} GB VRAM, Driver {})",
                    gpu.get("name").and_then(|v| v.as_str()).unwrap_or("Unknown"),
                    gpu.get("vram_gb").map(|v| v.to_string()).unwrap_or_else(|| "?".into()),
                    gpu.get("driver_version").and_then(|v| v.as_str()).filter(|s| !s.is_empty()).unwrap_or("n/a")
                ));
                sections.push(format!(
                    "- **CPU:** {} ({}C/{}T)",
                    hw.get("cpu").and_then(|v| v.as_str()).unwrap_or("Unknown"),
                    hw.get("cpu_cores").map(|v| v.to_string()).unwrap_or_else(|| "?".into()),
                    hw.get("cpu_threads").map(|v| v.to_string()).unwrap_or_else(|| "?".into())
                ));
                sections.push(format!("- **RAM:** {} GB", hw.get("ram_gb").map(|v| v.to_string()).unwrap_or_else(|| "?".into())));
                if let Some(res) = disp.get("resolution").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
                    let hz = disp.get("refresh_hz").and_then(|v| v.as_i64()).filter(|&n| n > 0).map(|n| format!(" @ {}Hz", n)).unwrap_or_default();
                    sections.push(format!("- **Display:** {}{}", res, hz));
                }
            }
            if include_logs && !is_feedback {
                let log_path = paths.logs_dir.join("app.log");
                if let Ok(txt) = fs::read_to_string(&log_path) {
                    let lines: Vec<&str> = txt.lines().collect();
                    let start = lines.len().saturating_sub(25);
                    if start < lines.len() {
                        let tail = scrub_usernames(&lines[start..].join("\n"));
                        let tail_cut = if tail.len() > 1600 { &tail[tail.len() - 1600..] } else { &tail };
                        sections.push(String::new());
                        sections.push("### Recent Log Excerpt (sanitized)".to_string());
                        sections.push("```text".to_string());
                        sections.push(tail_cut.to_string());
                        sections.push("```".to_string());
                    }
                }
            }
            let body_md = sections.join("\n");
            let url_title = &full_title.chars().take(180).collect::<String>();
            let url_body = &body_md.chars().take(4500).collect::<String>();
            let issue_url = format!(
                "{}/issues/new?title={}&body={}&labels={}",
                APP_REPO_URL,
                urlencoding::encode(url_title),
                urlencoding::encode(url_body),
                urlencoding::encode(label)
            );
            json!({"ok": true, "title": full_title, "body": body_md, "issue_url": issue_url})
        }
        "update_settings" => {
            let patch = args.first().cloned().unwrap_or(json!({}));
            let upd = st.update_settings(&patch);
            if let Some(t) = patch.get("theme").and_then(|v| v.as_str()) {
                state.send_win(WinCmd::SetTheme(t.to_string()));
            }
            upd
        }
        "get_running_games" => Value::Array(state.launcher.get_running_games()),
        "poll_events" => {
            let mut q = state.events.lock().unwrap_or_else(|e| e.into_inner());
            let out = q.clone();
            q.clear();
            Value::Array(out)
        }

        // ---- Games CRUD & Scanning ----
        "add_game_from_exe" => {
            let raw = s_arg(args, 0);
            let p_str = if raw.is_empty() {
                match rfd::FileDialog::new().set_title("Select game executable").add_filter("Executables", &["exe"]).pick_file() {
                    Some(p) => p.to_string_lossy().to_string(),
                    None => return json!({"ok": false, "cancelled": true}),
                }
            } else { raw };
            let ep = Path::new(&p_str);
            if !ep.is_file() { return json!({"ok": false, "error": "Executable not found."}); }
            if let Some(ex) = st.find_game_by_exe(&p_str) {
                return json!({"ok": false, "error": "Game already in library.", "game": state.decorate_game(ex)});
            }
            let dir = ep.parent().unwrap_or_else(|| Path::new("."));
            let title = scanner::clean_game_title(dir.file_name().and_then(|n| n.to_str()).unwrap_or(ep.file_stem().and_then(|n| n.to_str()).unwrap_or("Game")));
            let (eng, ever) = scanner::detect_engine(dir);
            let appid = scanner::extract_steam_appid(dir);
            let slug = nexus::slugify_title(&title);
            let mut g = Storage::make_game_record(&title, &p_str, &dir.to_string_lossy(), &eng, &ever, &appid, &slug, &dir.to_string_lossy());
            let sp = saves::discover_save_paths(&g);
            if let Some(first) = sp.first() { g["save_paths"] = json!([first]); }
            let saved = st.add_game(g);
            let gid = saved["id"].as_str().unwrap_or("").to_string();
            let state_bg = state.clone();
            let settings = st.get_settings();
            thread::spawn(move || {
                if settings.get("auto_fetch_covers").and_then(|v| v.as_bool()).unwrap_or(true) {
                    let sgdb = settings.get("steamgriddb_api_key").and_then(|v| v.as_str()).unwrap_or("");
                    if let Some(gm) = state_bg.storage.get_game(&gid) {
                        let r = covers::fetch_cover_art(&state_bg.storage.paths, &gm, sgdb);
                        if let Some(patch) = r.get("patch") {
                            if let Some(ug) = state_bg.storage.update_game(&gid, patch) {
                                state_bg.push_event(json!({"type": "game_updated", "game": state_bg.decorate_game(ug)}));
                            }
                        }
                    }
                }
            });
            json!({"ok": true, "game": state.decorate_game(saved)})
        }
        "add_game_from_folder" => {
            let raw = s_arg(args, 0);
            let fp = if raw.is_empty() {
                match rfd::FileDialog::new().set_title("Select game folder").pick_folder() {
                    Some(p) => p.to_string_lossy().to_string(),
                    None => return json!({"ok": false, "cancelled": true}),
                }
            } else { raw };
            let info = match scanner::analyze_game_folder(Path::new(&fp)) {
                Some(i) => i,
                None => return json!({"ok": false, "error": "No valid game executable found inside that folder."}),
            };
            let exe = info.get("exe_path").and_then(|v| v.as_str()).unwrap_or("");
            if st.find_game_by_exe(exe).is_some() { return json!({"ok": false, "error": "Game already in library."}); }
            let mut g = Storage::make_game_record(
                info["title"].as_str().unwrap_or("Game"),
                exe,
                info["install_dir"].as_str().unwrap_or(&fp),
                info["engine"].as_str().unwrap_or("Unknown"),
                info["engine_version"].as_str().unwrap_or(""),
                info["steam_appid"].as_str().unwrap_or(""),
                info["nexus_slug"].as_str().unwrap_or(""),
                info["binary_dir"].as_str().unwrap_or(""),
            );
            let sp = saves::discover_save_paths(&g);
            if let Some(first) = sp.first() { g["save_paths"] = json!([first]); }
            let saved = st.add_game(g);
            json!({"ok": true, "game": state.decorate_game(saved)})
        }
        "scan_folder_for_games" => {
            let raw = s_arg(args, 0);
            let fp = if raw.is_empty() {
                match rfd::FileDialog::new().set_title("Select Games Root Folder").pick_folder() {
                    Some(p) => p.to_string_lossy().to_string(),
                    None => return json!({"ok": false, "cancelled": true}),
                }
            } else { raw };
            let found: Vec<Value> = scanner::scan_library_root(Path::new(&fp))
                .into_iter()
                .map(|mut it| {
                    let exe = it.get("exe_path").and_then(|v| v.as_str()).unwrap_or("");
                    it["already_added"] = json!(st.find_game_by_exe(exe).is_some());
                    it
                })
                .collect();
            json!({"ok": true, "root": fp, "candidates": found})
        }
        "add_scanned_games" => {
            let arr = args.first().and_then(|v| v.as_array()).cloned().unwrap_or_default();
            let mut added = Vec::new();
            for it in arr {
                let exe = it.get("exe_path").and_then(|v| v.as_str()).unwrap_or("");
                if exe.is_empty() || st.find_game_by_exe(exe).is_some() { continue; }
                let g = Storage::make_game_record(
                    it.get("title").and_then(|v| v.as_str()).unwrap_or("Game"),
                    exe,
                    it.get("install_dir").and_then(|v| v.as_str()).unwrap_or(""),
                    it.get("engine").and_then(|v| v.as_str()).unwrap_or("Unknown"),
                    it.get("engine_version").and_then(|v| v.as_str()).unwrap_or(""),
                    it.get("steam_appid").and_then(|v| v.as_str()).unwrap_or(""),
                    it.get("nexus_slug").and_then(|v| v.as_str()).unwrap_or(""),
                    it.get("binary_dir").and_then(|v| v.as_str()).unwrap_or(""),
                );
                added.push(state.decorate_game(st.add_game(g)));
            }
            json!({"ok": true, "added": added, "count": added.len()})
        }
        "fetch_single_game_genres" => {
            let gid = s_arg(args, 0);
            let g = match st.get_game(&gid) { Some(g) => g, None => return json!({"ok": false, "error": "Game not found."}) };
            let r = genres::fetch_game_genres(g["title"].as_str().unwrap_or(""), g["steam_appid"].as_str().unwrap_or(""));
            if r.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
                let gs = r.get("genres").and_then(|v| v.as_array()).cloned().unwrap_or_default();
                let mut cols: Vec<String> = g.get("collections").and_then(|v| v.as_array()).map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default();
                for gv in &gs {
                    if let Some(gn) = gv.as_str() {
                        st.add_collection(gn, "");
                        if !cols.iter().any(|c| c == gn) { cols.push(gn.to_string()); }
                    }
                }
                let patch = json!({
                    "genres": gs,
                    "collections": cols,
                    "developer": r.get("developer").cloned().unwrap_or(json!("")),
                    "release_year": r.get("release_year").cloned().unwrap_or(json!("")),
                    "description": r.get("description").cloned().unwrap_or(json!("")),
                    "steam_appid": if g["steam_appid"].as_str().unwrap_or("").is_empty() { r.get("appid").cloned().unwrap_or(json!("")) } else { g["steam_appid"].clone() }
                });
                let ug = st.update_game(&gid, &patch).map(|x| state.decorate_game(x)).unwrap_or(Value::Null);
                json!({"ok": true, "genres": gs, "game": ug, "collections": st.get_collections()})
            } else { r }
        }
        "auto_sort_all_genres" => {
            let force = b_arg(args, 0, false);
            let games: Vec<Value> = st.get_games().into_iter().filter(|g| {
                force || g.get("genres").and_then(|v| v.as_array()).map(|a| a.is_empty()).unwrap_or(true)
            }).collect();
            if games.is_empty() { return json!({"ok": true, "queued": 0, "message": "All games already sorted!"}); }
            let count = games.len();
            let sb = state.clone();
            thread::spawn(move || {
                for g in games {
                    let gid = g["id"].as_str().unwrap_or("").to_string();
                    let r = genres::fetch_game_genres(g["title"].as_str().unwrap_or(""), g["steam_appid"].as_str().unwrap_or(""));
                    if r.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
                        let gs = r.get("genres").and_then(|v| v.as_array()).cloned().unwrap_or_default();
                        let mut cols: Vec<String> = g.get("collections").and_then(|v| v.as_array()).map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default();
                        for gv in &gs {
                            if let Some(gn) = gv.as_str() {
                                sb.storage.add_collection(gn, "");
                                if !cols.iter().any(|c| c == gn) { cols.push(gn.to_string()); }
                            }
                        }
                        if let Some(ug) = sb.storage.update_game(&gid, &json!({"genres": gs, "collections": cols, "developer": r["developer"], "release_year": r["release_year"], "description": r["description"]})) {
                            sb.push_event(json!({"type": "game_updated", "game": sb.decorate_game(ug)}));
                        }
                    }
                }
                sb.push_event(json!({"type": "genres_sorted", "collections": sb.storage.get_collections()}));
                sb.push_event(json!({"type": "toast", "level": "success", "message": "Finished fetching genres & sorting folders!"}));
            });
            json!({"ok": true, "queued": count})
        }
        "update_game" => {
            let gid = s_arg(args, 0);
            let patch = args.get(1).cloned().unwrap_or(json!({}));
            match st.update_game(&gid, &patch) {
                Some(g) => json!({"ok": true, "game": state.decorate_game(g)}),
                None => json!({"ok": false, "error": "Game not found."}),
            }
        }
        "delete_game" => json!({"ok": st.delete_game(&s_arg(args, 0))}),
        "list_game_executables" => {
            st.get_game(&s_arg(args, 0))
                .map(|g| Value::Array(scanner::find_game_executables(Path::new(g["install_dir"].as_str().unwrap_or("")))))
                .unwrap_or(json!([]))
        }

        // ---- Collections ----
        "add_collection" => Value::Array(st.add_collection(&s_arg(args, 0), &s_arg(args, 1)).into_iter().map(Value::String).collect()),
        "rename_collection" => st.rename_collection(&s_arg(args, 0), &s_arg(args, 1), args.get(2).and_then(|v| v.as_str())),
        "delete_collection" => st.delete_collection(&s_arg(args, 0)),
        "set_collection_games" => {
            let ids: Vec<String> = args.get(1).and_then(|v| v.as_array()).map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default();
            st.set_collection_games(&s_arg(args, 0), &ids)
        }
        "create_desktop_shortcut" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false, "error": "Game not found."}) };
            let desk = PathBuf::from(std::env::var("USERPROFILE").unwrap_or_default()).join("Desktop").join(format!("{}.lnk", g["title"].as_str().unwrap_or("Game")));
            let ok = create_windows_shortcut(&desk, g["exe_path"].as_str().unwrap_or(""), g["launch_args"].as_str().unwrap_or(""), g["working_dir"].as_str().unwrap_or(""), g["title"].as_str().unwrap_or("Game"));
            json!({"ok": ok, "path": desk.to_string_lossy()})
        }

        // ---- Launch / Stop / Profiles ----
        "launch_game" => state.launcher.launch(&s_arg(args, 0), &s_arg(args, 1)),
        "stop_game" => state.launcher.stop_game(&s_arg(args, 0)),
        "save_launch_profile" => {
            let gid = s_arg(args, 0);
            let prof = args.get(1).cloned().unwrap_or(json!({}));
            let g = match st.get_game(&gid) { Some(g) => g, None => return json!({"ok": false, "error": "Game not found."}) };
            let name = prof.get("name").and_then(|v| v.as_str()).unwrap_or("").trim().to_string();
            if name.is_empty() { return json!({"ok": false, "error": "Profile name is required."}); }
            let pid = prof.get("id").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty())
                .map(|s| s.trim().to_string())
                .unwrap_or_else(|| Uuid::new_v4().simple().to_string()[..8].to_string());
            let exe_path = prof.get("exe_path").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty())
                .or_else(|| g.get("exe_path").and_then(|v| v.as_str()))
                .unwrap_or("").trim().to_string();
            let entry = json!({
                "id": pid,
                "name": name.chars().take(48).collect::<String>(),
                "exe_path": exe_path,
                "launch_args": prof.get("launch_args").and_then(|v| v.as_str()).unwrap_or(""),
                "working_dir": prof.get("working_dir").and_then(|v| v.as_str()).unwrap_or(""),
                "run_as_admin": prof.get("run_as_admin").and_then(|v| v.as_bool()).unwrap_or(false)
            });
            let mut list: Vec<Value> = g.get("launch_profiles").and_then(|v| v.as_array()).cloned().unwrap_or_default();
            let mut replaced = false;
            for item in list.iter_mut() {
                if item.get("id").and_then(|v| v.as_str()) == Some(&pid) {
                    *item = entry.clone();
                    replaced = true;
                }
            }
            if !replaced { list.push(entry.clone()); }
            let ug = st.update_game(&gid, &json!({"launch_profiles": list})).map(|x| state.decorate_game(x));
            json!({"ok": true, "profile": entry, "game": ug})
        }
        "delete_launch_profile" => {
            let gid = s_arg(args, 0);
            let pid = s_arg(args, 1);
            let g = match st.get_game(&gid) { Some(g) => g, None => return json!({"ok": false, "error": "Game not found."}) };
            let list: Vec<Value> = g.get("launch_profiles").and_then(|v| v.as_array()).cloned().unwrap_or_default()
                .into_iter().filter(|p| p.get("id").and_then(|v| v.as_str()) != Some(&pid)).collect();
            let ug = st.update_game(&gid, &json!({"launch_profiles": list})).map(|x| state.decorate_game(x));
            json!({"ok": true, "game": ug})
        }

        // ---- Covers ----
        "fetch_game_cover" => {
            let gid = s_arg(args, 0);
            let g = match st.get_game(&gid) { Some(g) => g, None => return json!({"ok": false, "error": "Game not found."}) };
            let sgdb = st.get_settings().get("steamgriddb_api_key").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let r = covers::fetch_cover_art(paths, &g, &sgdb);
            if let Some(patch) = r.get("patch") {
                state.invalidate_file_cache();
                if let Some(ug) = st.update_game(&gid, patch) {
                    return json!({"ok": true, "game": state.decorate_game(ug)});
                }
            }
            r
        }
        "fetch_all_missing_covers" => {
            let missing: Vec<Value> = st.get_games().into_iter().filter(|g| {
                let cp = g.get("cover_path").and_then(|v| v.as_str()).unwrap_or("");
                cp.is_empty() || !Path::new(cp).is_file()
            }).collect();
            let q = missing.len();
            if q == 0 { return json!({"ok": true, "queued": 0}); }
            let sb = state.clone();
            let sgdb = st.get_settings().get("steamgriddb_api_key").and_then(|v| v.as_str()).unwrap_or("").to_string();
            thread::spawn(move || {
                for g in missing {
                    let gid = g["id"].as_str().unwrap_or("").to_string();
                    let r = covers::fetch_cover_art(&sb.storage.paths, &g, &sgdb);
                    if let Some(patch) = r.get("patch") {
                        sb.invalidate_file_cache();
                        if let Some(ug) = sb.storage.update_game(&gid, patch) {
                            sb.push_event(json!({"type": "game_updated", "game": sb.decorate_game(ug)}));
                        }
                    }
                }
                sb.push_event(json!({"type": "toast", "level": "success", "message": "Finished fetching cover art!"}));
            });
            json!({"ok": true, "queued": q})
        }
        "search_covers" => Value::Array(covers::search_cover_candidates(&s_arg(args, 0), st.get_settings().get("steamgriddb_api_key").and_then(|v| v.as_str()).unwrap_or(""))),
        "apply_cover_candidate" => {
            let gid = s_arg(args, 0);
            let cand = args.get(1).cloned().unwrap_or(json!({}));
            let r = covers::apply_cover_candidate(paths, &gid, &cand);
            if let Some(patch) = r.get("patch") {
                state.invalidate_file_cache();
                if let Some(ug) = st.update_game(&gid, patch) { return json!({"ok": true, "game": state.decorate_game(ug)}); }
            }
            r
        }
        "pick_local_cover" => {
            let gid = s_arg(args, 0);
            let kind = { let k = s_arg(args, 1); if k.is_empty() { "cover".into() } else { k } };
            let p = match rfd::FileDialog::new().add_filter("Images", &["png","jpg","jpeg","webp"]).pick_file() {
                Some(p) => p,
                None => return json!({"ok": false, "cancelled": true}),
            };
            let r = covers::set_local_cover(paths, &gid, &p.to_string_lossy(), &kind);
            if let Some(patch) = r.get("patch") {
                state.invalidate_file_cache();
                if let Some(ug) = st.update_game(&gid, patch) { return json!({"ok": true, "game": state.decorate_game(ug)}); }
            }
            r
        }
        "set_url_cover" => {
            let gid = s_arg(args, 0);
            let r = covers::set_url_cover(paths, &gid, &s_arg(args, 1), &s_arg(args, 2));
            if let Some(patch) = r.get("patch") {
                state.invalidate_file_cache();
                if let Some(ug) = st.update_game(&gid, patch) { return json!({"ok": true, "game": state.decorate_game(ug)}); }
            }
            r
        }

        // ---- Nexus Mods ----
        "open_nexus_mods" => {
            let gid = s_arg(args, 0);
            let g = match st.get_game(&gid) { Some(g) => g, None => return json!({"ok": false}) };
            let mut url = g.get("nexus_url").and_then(|v| v.as_str()).unwrap_or("").to_string();
            if url.is_empty() {
                let nx = nexus::resolve_nexus_url(g["title"].as_str().unwrap_or(""), true);
                url = nx["url"].as_str().unwrap_or("").to_string();
                st.update_game(&gid, &json!({"nexus_slug": nx["slug"], "nexus_url": url}));
            }
            let _ = open::that(&url);
            json!({"ok": true, "url": url})
        }
        "resolve_nexus" => {
            let gid = s_arg(args, 0);
            let g = match st.get_game(&gid) { Some(g) => g, None => return json!({"ok": false}) };
            let nx = nexus::resolve_nexus_url(g["title"].as_str().unwrap_or(""), true);
            let ug = st.update_game(&gid, &json!({"nexus_slug": nx["slug"], "nexus_url": nx["url"]})).map(|x| state.decorate_game(x));
            json!({"ok": true, "slug": nx["slug"], "url": nx["url"], "verified": nx["verified"], "game": ug})
        }

        // ---- Saves & Backups ----
        "discover_saves" => st.get_game(&s_arg(args, 0)).map(|g| Value::Array(saves::discover_save_paths(&g))).unwrap_or(json!([])),
        "browse_public_saves" => Value::Array(saves::browse_public_documents_saves()),
        "get_game_backups" => Value::Array(saves::list_backups(paths, &s_arg(args, 0))),
        "backup_game_now" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false, "error": "Game not found."}) };
            let ret = st.get_settings().get("backup_retention").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
            saves::create_backup(paths, &g, "manual", &s_arg(args, 1), b_arg(args, 2, true), ret)
        }
        "backup_all_games" => {
            let ret = st.get_settings().get("backup_retention").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
            let (mut created, mut skipped) = (0, 0);
            for g in st.get_games() {
                if g.get("save_paths").and_then(|v| v.as_array()).map(|a| !a.is_empty()).unwrap_or(false) {
                    let r = saves::create_backup(paths, &g, "batch", "", false, ret);
                    if r.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) && !r.get("skipped").and_then(|v| v.as_bool()).unwrap_or(false) {
                        created += 1;
                    } else { skipped += 1; }
                }
            }
            json!({"ok": true, "created": created, "skipped": skipped, "stats": saves::get_total_backup_stats(paths, true)})
        }
        "restore_game_backup" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false}) };
            saves::restore_backup(paths, &g, &s_arg(args, 1))
        }
        "pin_game_backup" => saves::toggle_pin_backup(paths, &s_arg(args, 0), &s_arg(args, 1)),
        "note_game_backup" => saves::update_backup_note(paths, &s_arg(args, 0), &s_arg(args, 1), &s_arg(args, 2)),
        "delete_game_backup" => saves::delete_backup(paths, &s_arg(args, 0), &s_arg(args, 1)),

        // ---- History & Analytics ----
        "get_history" => {
            let gid = s_arg(args, 0);
            let lim = i_arg(args, 1, 300) as usize;
            Value::Array(st.get_history(if gid.is_empty() { None } else { Some(&gid) }, lim))
        }
        "get_analytics" => {
            let games = st.get_games();
            let sessions = st.get_history(None, 2000);
            let total_sec: i64 = games.iter().map(|g| g.get("playtime_sec").and_then(|v| v.as_i64()).unwrap_or(0)).sum();
            let longest: i64 = sessions.iter().map(|s| s.get("duration_sec").and_then(|v| v.as_i64()).unwrap_or(0)).max().unwrap_or(0);
            let avg: i64 = if !sessions.is_empty() {
                sessions.iter().map(|s| s.get("duration_sec").and_then(|v| v.as_i64()).unwrap_or(0)).sum::<i64>() / sessions.len() as i64
            } else { 0 };
            let mut day_totals: BTreeMap<String, i64> = BTreeMap::new();
            for s in &sessions {
                let ts = s.get("started_at").and_then(|v| v.as_f64()).unwrap_or(0.0) as i64;
                if let Some(dt) = chrono::DateTime::from_timestamp(ts, 0) {
                    let key = dt.with_timezone(&chrono::Local).format("%Y-%m-%d").to_string();
                    *day_totals.entry(key).or_insert(0) += s.get("duration_sec").and_then(|v| v.as_i64()).unwrap_or(0);
                }
            }
            let today = chrono::Local::now().date_naive();
            let week_bars: Vec<Value> = (0..7).rev().map(|i| {
                let d = today - chrono::Duration::days(i);
                let key = d.format("%Y-%m-%d").to_string();
                json!({"date": key, "label": d.format("%a").to_string(), "seconds": day_totals.get(&key).copied().unwrap_or(0)})
            }).collect();
            let heatmap: Vec<Value> = (0..84).rev().map(|i| {
                let d = today - chrono::Duration::days(i);
                let key = d.format("%Y-%m-%d").to_string();
                json!({"date": key, "seconds": day_totals.get(&key).copied().unwrap_or(0)})
            }).collect();
            let mut top_games: Vec<Value> = games.iter().map(|g| json!({
                "id": g["id"], "title": g["title"],
                "playtime_sec": g.get("playtime_sec").and_then(|v| v.as_i64()).unwrap_or(0),
                "play_count": g.get("play_count").and_then(|v| v.as_i64()).unwrap_or(0),
                "accent_color": g.get("accent_color").cloned().unwrap_or(json!("#58a6ff")),
                "cover_url": state.media_url(g.get("cover_path").and_then(|v| v.as_str()).unwrap_or(""))
            })).collect();
            top_games.sort_by(|a, b| b["playtime_sec"].as_i64().unwrap_or(0).cmp(&a["playtime_sec"].as_i64().unwrap_or(0)));
            top_games.truncate(8);
            json!({
                "total_games": games.len(),
                "total_playtime_sec": total_sec,
                "total_sessions": sessions.len(),
                "longest_session_sec": longest,
                "avg_session_sec": avg,
                "week_bars": week_bars,
                "heatmap": heatmap,
                "top_games": top_games,
                "recent_sessions": sessions.into_iter().take(25).collect::<Vec<_>>(),
                "backup_stats": saves::get_total_backup_stats(paths, false)
            })
        }

        // ---- DLSS & Vault ----
        "scan_dlss" => st.get_game(&s_arg(args, 0)).map(|g| dlss_manager::scan_game_dlss(&g)).unwrap_or(json!({"dlls":[]})),
        "import_dlss_vault" => {
            let raw = s_arg(args, 0);
            let mode = s_arg(args, 1);
            let src = if raw.is_empty() {
                let pick = if mode == "folder" { rfd::FileDialog::new().pick_folder() } else { rfd::FileDialog::new().add_filter("DLL or ZIP", &["dll","zip"]).pick_file() };
                match pick { Some(p) => p.to_string_lossy().to_string(), None => return json!({"ok": false, "cancelled": true}) }
            } else { raw };
            dlss_manager::import_dll_to_vault(st, &src)
        }
        "remove_dlss_vault" => dlss_manager::remove_from_vault(st, &s_arg(args, 0)),
        "replace_dlss_dll" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false}) };
            let target = s_arg(args, 1);
            let src_raw = s_arg(args, 2);
            let src = if src_raw.is_empty() {
                match rfd::FileDialog::new().add_filter("DLL files", &["dll"]).pick_file() {
                    Some(p) => p.to_string_lossy().to_string(),
                    None => return json!({"ok": false, "cancelled": true}),
                }
            } else { src_raw };
            let ab = st.get_settings().get("dlss_auto_backup_dll").and_then(|v| v.as_bool()).unwrap_or(true);
            dlss_manager::replace_game_dll(st, &g, &target, &src, ab)
        }
        "revert_dlss_dll" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false}) };
            dlss_manager::revert_game_dll(st, &g, &s_arg(args, 1))
        }
        "apply_dlss_presets" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false}) };
            dlss_manager::apply_game_presets(st, &g, args.get(1).unwrap_or(&json!({})), &s_arg(args, 2))
        }
        "rescan_all_dlss" => {
            let games = st.get_games();
            let q = games.len();
            let sb = state.clone();
            thread::spawn(move || {
                for g in games {
                    let s = dlss_manager::scan_game_dlss(&g);
                    if let Some(first) = s.get("dlls").and_then(|v| v.as_array()).and_then(|a| a.iter().find(|d| d["kind"] == "sr")) {
                        sb.storage.update_game(g["id"].as_str().unwrap_or(""), &json!({"dlss_info": {"version": first["file_version"], "product_version": first["product_version"]}}));
                    }
                }
                sb.push_event(json!({"type": "dlss_rescanned"}));
            });
            json!({"ok": true, "queued": q})
        }
        "open_vault_folder" => {
            let k = s_arg(args, 0);
            let dir = if k == "optiscaler" { &paths.optiscaler_vault_dir } else { &paths.dlss_vault_dir };
            let _ = open::that(dir);
            json!({"ok": true})
        }
        "export_dlss_indicator" => {
            let en = b_arg(args, 0, true);
            let fname = if en { "Enable_DLSS_Indicator.reg" } else { "Disable_DLSS_Indicator.reg" };
            match rfd::FileDialog::new().set_file_name(fname).add_filter("Registry file", &["reg"]).save_file() {
                Some(d) => dlss_manager::export_dlss_indicator_reg(en, &d),
                None => json!({"ok": false, "cancelled": true}),
            }
        }
        "get_dlss_swapper_manifest" => dlss_manager::fetch_dlss_swapper_manifest(st, b_arg(args, 0, false)),
        "download_dlss_from_swapper" => dlss_manager::download_dlss_swapper_dll(
            st, &s_arg(args, 0), &s_arg(args, 1), &s_arg(args, 2), &s_arg(args, 3), &s_arg(args, 4), b_arg(args, 5, false)
        ),

        // ---- OptiScaler ----
        "inspect_optiscaler" => {
            let raw = s_arg(args, 0);
            let mode = s_arg(args, 1);
            let src = if raw.is_empty() {
                let p = if mode == "folder" { rfd::FileDialog::new().pick_folder() } else { rfd::FileDialog::new().add_filter("OptiScaler Archive", &["zip","7z"]).pick_file() };
                match p { Some(x) => x.to_string_lossy().to_string(), None => return json!({"ok": false, "cancelled": true}) }
            } else { raw };
            let insp = optiscaler::inspect_optiscaler_source(paths, &src);
            if insp.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
                st.update_settings(&json!({"optiscaler_source_path": src}));
            }
            insp
        }
        "get_optiscaler_releases" => optiscaler::fetch_optiscaler_releases(st, b_arg(args, 0, false), b_arg(args, 1, false)),
        "download_optiscaler_release" => optiscaler::download_optiscaler_release(st, &s_arg(args, 0), &s_arg(args, 1), &s_arg(args, 2)),
        "get_optiscaler_status" => st.get_game(&s_arg(args, 0)).map(|g| optiscaler::get_optiscaler_status(&g)).unwrap_or(json!({"installed": false})),
        "install_optiscaler" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false}) };
            let pl = args.get(1).cloned().unwrap_or(json!({}));
            let sets = st.get_settings();
            let src = pl.get("source_path").and_then(|v| v.as_str()).filter(|s| !s.is_empty()).unwrap_or_else(|| sets.get("optiscaler_source_path").and_then(|v| v.as_str()).unwrap_or("")).to_string();
            let nr = pl.get("dlss_nr_path").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let proxy = pl.get("proxy_dll").and_then(|v| v.as_str()).unwrap_or("dxgi.dll").to_string();
            optiscaler::install_optiscaler(st, &g, &src, &proxy, &nr, pl.get("options").unwrap_or(&json!({})))
        }
        "remove_optiscaler" => st.get_game(&s_arg(args, 0)).map(|g| optiscaler::remove_optiscaler(st, &g)).unwrap_or(json!({"ok": false})),
        "save_optiscaler_ini" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false}) };
            optiscaler::save_optiscaler_ini(&g, None, args.get(2).and_then(|v| v.as_str()))
        }
        "apply_optiscaler_scale" | "apply_unified_opti_dlss" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false}) };
            optiscaler::apply_unified_studio(st, &g, args.get(1).unwrap_or(&json!({})))
        }

        // ---- UE Tweaker & Post-FX ----
        "get_ue_info" => st.get_game(&s_arg(args, 0)).map(|g| ue_tweaker::find_ue_config_info(&g)).unwrap_or(json!({"found": false})),
        "apply_ue_tweaks" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false}) };
            let pl = args.get(1).cloned().unwrap_or(json!({}));
            ue_tweaker::apply_ue_tweaks(st, &g, pl.get("values").unwrap_or(&json!({})), pl.get("engine_ini_path").and_then(|v| v.as_str()).unwrap_or(""), pl.get("read_only").and_then(|v| v.as_bool()).unwrap_or(false))
        }
        "restore_ue_tweaks" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false}) };
            ue_tweaker::restore_ue_engine_ini(st, &g, &s_arg(args, 1))
        }
        "toggle_ue_readonly" => ue_tweaker::toggle_ue_readonly(&s_arg(args, 0), b_arg(args, 1, false)),
        "scan_configs_fx" => st.get_game(&s_arg(args, 0)).map(|g| config_fx::scan_post_processing(&g)).unwrap_or(json!({"files":[], "effects":[]})),
        "apply_post_fx" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false}) };
            let ids: Vec<String> = args.get(1).and_then(|v| v.as_array()).map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default();
            config_fx::apply_post_fx_changes(st, &g, &ids, b_arg(args, 2, true), b_arg(args, 3, true))
        }
        "read_config_file" => config_fx::read_raw_config(&s_arg(args, 0)),
        "save_config_file" => st.get_game(&s_arg(args, 0)).map(|g| config_fx::save_raw_config(&g, &s_arg(args, 1), &s_arg(args, 2))).unwrap_or(json!({"ok": false})),
        "restore_config_file" => st.get_game(&s_arg(args, 0)).map(|g| config_fx::restore_config_backup(&g, &s_arg(args, 1))).unwrap_or(json!({"ok": false})),

        // ---- Captures & Media ----
        "get_game_media" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"items":[], "counts":{"total":0,"screenshots":0,"videos":0,"hdr":0}}) };
            let cr: Vec<String> = st.get_settings().get("media_folders").and_then(|v| v.as_array()).map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default();
            media::scan_game_media(&g, state.port, &cr)
        }
        "delete_media_file" => {
            let p_str = s_arg(args, 0);
            let p = Path::new(&p_str);
            if !p.is_file() { return json!({"ok": false, "error": "File not found."}); }
            match fs::remove_file(p) { Ok(_) => json!({"ok": true}), Err(e) => json!({"ok": false, "error": e.to_string()}) }
        }
        "copy_image_clipboard" => win_media::copy_image_to_clipboard(&s_arg(args, 0)),
        "open_file_with_chooser" => win_media::open_with_chooser(&s_arg(args, 0)),

        // ---- Trophies / Achievements ----
        "link_achievement_file" => {
            let gid = s_arg(args, 0);
            match rfd::FileDialog::new().add_filter("Achievement files", &["json","ini","txt"]).pick_file() {
                Some(p) => achievements::link_progress_file(paths, &gid, &p.to_string_lossy()),
                None => json!({"ok": false, "cancelled": true}),
            }
        }
        "get_achievements" => st.get_game(&s_arg(args, 0)).map(|g| achievements::get_game_achievements(paths, &g)).unwrap_or(json!({"ok": false, "items":[]})),
        "sync_achievements" => {
            let gid = s_arg(args, 0);
            let g = match st.get_game(&gid) { Some(g) => g, None => return json!({"ok": false}) };
            let api_key = st.get_settings().get("steam_api_key").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let r = achievements::sync_achievements_for_game(paths, &g, &api_key, &s_arg(args, 1));
            if r.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
                achievements::invalidate_trophy_profile_cache();
                if let Some(aid) = r.get("appid").and_then(|v| v.as_str()) {
                    if !aid.is_empty() && g.get("steam_appid").and_then(|v| v.as_str()).unwrap_or("").is_empty() {
                        st.update_game(&gid, &json!({"steam_appid": aid}));
                    }
                }
            }
            r
        }
        "sync_all_trophies" => {
            let games = st.get_games();
            let q = games.len();
            let sb = state.clone();
            thread::spawn(move || {
                let mut synced = 0;
                for g in games {
                    let r = achievements::sync_achievements_for_game(&sb.storage.paths, &g, "", "");
                    if r.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) { synced += 1; }
                }
                achievements::invalidate_trophy_profile_cache();
                sb.push_event(json!({"type": "trophies_synced", "count": synced}));
                sb.push_event(json!({"type": "toast", "level": if synced > 0 { "success" } else { "info" }, "message": format!("Synced trophies for {} game(s)!", synced)}));
            });
            json!({"ok": true, "queued": q})
        }
        "import_trophies_json" => {
            let g = match st.get_game(&s_arg(args, 0)) { Some(g) => g, None => return json!({"ok": false}) };
            match rfd::FileDialog::new().add_filter("JSON files", &["json"]).pick_file() {
                Some(p) => achievements::import_trophy_json(paths, &g, &p.to_string_lossy()),
                None => json!({"ok": false, "cancelled": true}),
            }
        }
        "toggle_achievement" => {
            let r = achievements::toggle_manual_achievement(paths, &s_arg(args, 0), &s_arg(args, 1), b_arg(args, 2, false));
            achievements::invalidate_trophy_profile_cache();
            r
        }
        "add_custom_achievement" => {
            let r = achievements::add_custom_goal(paths, &s_arg(args, 0), &s_arg(args, 1), &s_arg(args, 2), &s_arg(args, 3));
            achievements::invalidate_trophy_profile_cache();
            r
        }
        "toggle_custom_achievement" => {
            let r = achievements::toggle_custom_goal(paths, &s_arg(args, 0), &s_arg(args, 1));
            achievements::invalidate_trophy_profile_cache();
            r
        }
        "delete_custom_achievement" => {
            let r = achievements::delete_custom_goal(paths, &s_arg(args, 0), &s_arg(args, 1));
            achievements::invalidate_trophy_profile_cache();
            r
        }
        "get_trophy_profile" => achievements::get_trophy_profile(paths, &st.get_games(), |lp| state.media_url(lp)),

        // ---- Safety Center & Export/Import ----
        "get_safety_center" => {
            let mut entries = Vec::new();
            for g in st.get_games() {
                let raw_dir = g.get("install_dir").and_then(|v| v.as_str()).unwrap_or("").trim();
                if raw_dir.is_empty() { continue; }
                let bak = Path::new(raw_dir).join(".antigravity_backup");
                if !bak.is_dir() { continue; }
                for cat in ["optiscaler", "dlss", "ue_config", "configs", "keybinds"] {
                    let cd = bak.join(cat);
                    if !cd.is_dir() { continue; }
                    let (mut fc, mut sz) = (0usize, 0u64);
                    for e in walkdir::WalkDir::new(&cd).into_iter().filter_map(|e| e.ok()) {
                        if e.file_type().is_file() {
                            if let Ok(m) = e.metadata() { fc += 1; sz += m.len(); }
                        }
                    }
                    if fc > 0 {
                        entries.push(json!({"game_id": g["id"], "game_title": g["title"], "category": cat, "path": cd.to_string_lossy(), "file_count": fc, "size_bytes": sz}));
                    }
                }
            }
            Value::Array(entries)
        }
        "export_library_bundle" => {
            let dname = format!("kestrel_backup_{}.json", chrono::Local::now().format("%Y%m%d"));
            match rfd::FileDialog::new().set_file_name(&dname).add_filter("JSON", &["json"]).save_file() {
                Some(d) => st.export_bundle(&d),
                None => json!({"ok": false, "cancelled": true}),
            }
        }
        "import_library_bundle" => {
            match rfd::FileDialog::new().add_filter("JSON", &["json"]).pick_file() {
                Some(s) => st.import_bundle(&s),
                None => json!({"ok": false, "cancelled": true}),
            }
        }

        // ---- Cloud Sync ----
        "get_cloud_sync_status" => cloud_sync::get_cloud_status(st),
        "update_cloud_sync_config" => {
            st.update_settings(&json!({"cloud_sync": args.first().cloned().unwrap_or(json!({}))}));
            cloud_sync::get_cloud_status(st)
        }
        "pick_cloud_folder" => match rfd::FileDialog::new().set_title("Select Cloud Sync Folder").pick_folder() {
            Some(p) => {
                let ps = p.to_string_lossy().to_string();
                st.update_settings(&json!({"cloud_sync": {"provider": "folder", "folder_path": ps}}));
                json!({"ok": true, "path": ps, "status": cloud_sync::get_cloud_status(st)})
            }
            None => json!({"ok": false, "cancelled": true}),
        },
        "open_cloud_folder" => {
            let fp = st.get_settings().pointer("/cloud_sync/folder_path").and_then(|v| v.as_str()).unwrap_or("").to_string();
            if !fp.is_empty() && Path::new(&fp).is_dir() {
                let sub = Path::new(&fp).join(cloud_sync::SYNC_FOLDER_NAME);
                let _ = open::that(if sub.is_dir() { sub } else { PathBuf::from(fp) });
                json!({"ok": true})
            } else { json!({"ok": false, "error": "No cloud folder configured."}) }
        }
        "cloud_sync_push" => cloud_sync::cloud_push(st),
        "cloud_sync_pull" => cloud_sync::cloud_pull(st),
        "cloud_sync_smart" => cloud_sync::cloud_smart_sync(st),
        "cloud_gdrive_sign_in" => cloud_sync::gdrive_sign_in(st, &s_arg(args, 0), &s_arg(args, 1)),
        "cloud_gdrive_sign_out" => cloud_sync::gdrive_sign_out(st),
        "cloud_gdrive_pick_secrets" => match rfd::FileDialog::new().add_filter("JSON", &["json"]).pick_file() {
            Some(p) => {
                if let Ok(t) = fs::read_to_string(&p) {
                    if let Ok(js) = serde_json::from_str::<Value>(&t) {
                        let blk = js.get("installed").or_else(|| js.get("web")).unwrap_or(&Value::Null);
                        let cid = blk.get("client_id").and_then(|v| v.as_str()).unwrap_or("");
                        let csec = blk.get("client_secret").and_then(|v| v.as_str()).unwrap_or("");
                        if !cid.is_empty() {
                            st.update_settings(&json!({"cloud_sync": {"gdrive_client_id": cid, "gdrive_client_secret": csec}}));
                            return json!({"ok": true, "client_id": cid, "has_secret": !csec.is_empty()});
                        }
                    }
                }
                json!({"ok": false, "error": "No client_id found inside that JSON file."})
            }
            None => json!({"ok": false, "cancelled": true}),
        },
        "cloud_restore_snapshot" => cloud_sync::apply_sync_bundle(st, Path::new(&s_arg(args, 0)), ""),

        // ---- Seamless Updates & App Info ----
        "get_app_info" => json!({
            "app_name": APP_NAME,
            "app_version": APP_VERSION,
            "repo_slug": APP_REPO_SLUG,
            "repo_url": APP_REPO_URL,
            "install_dir": paths.app_root.to_string_lossy(),
            "data_dir": paths.data_dir.to_string_lossy(),
            "is_installed": paths.app_root.join("installed.flag").is_file(),
            "is_standalone": true,
            "runtime": "rust",
            "has_7z": optiscaler::find_7z_exe(paths).is_some()
        }),
        "check_app_updates" => updater::check_for_updates(st),
        "install_app_update" => {
            let r = updater::download_and_apply_update(st, &s_arg(args, 0), &s_arg(args, 1), &s_arg(args, 2));
            if r.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) && r.get("restart_required").and_then(|v| v.as_bool()).unwrap_or(false) {
                state.send_win(WinCmd::DestroyAfter(500));
            }
            r
        }
        "apply_local_update" => match rfd::FileDialog::new().add_filter("Update Package", &["exe","zip"]).pick_file() {
            Some(p) => {
                let r = updater::apply_local_update_package(st, &p.to_string_lossy());
                if r.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) && r.get("restart_required").and_then(|v| v.as_bool()).unwrap_or(false) {
                    state.send_win(WinCmd::DestroyAfter(500));
                }
                r
            }
            None => json!({"ok": false, "cancelled": true}),
        },
        "open_data_folder" => { let _ = open::that(&paths.data_dir); json!({"ok": true}) }
        "open_app_log" => {
            let log_p = paths.logs_dir.join("app.log");
            if log_p.is_file() {
                let _ = Command::new("explorer.exe").args(["/select,", &log_p.to_string_lossy()]).spawn();
            } else {
                let _ = fs::create_dir_all(&paths.logs_dir);
                let _ = open::that(&paths.logs_dir);
            }
            json!({"ok": true})
        }

        // ---- HowLongToBeat Estimates ----
        "fetch_game_hltb" => {
            let gid = s_arg(args, 0);
            let g = match st.get_game(&gid) { Some(g) => g, None => return json!({"ok": false, "error": "Game not found."}) };
            let r = hltb::fetch_hltb_estimate(paths, g["title"].as_str().unwrap_or(""), b_arg(args, 1, false));
            if r.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
                let ug = st.update_game(&gid, &json!({"hltb": r})).map(|x| state.decorate_game(x));
                return json!({"ok": true, "hltb": r, "game": ug});
            }
            r
        }
        "save_game_hltb" => {
            let gid = s_arg(args, 0);
            let g = match st.get_game(&gid) { Some(g) => g, None => return json!({"ok": false, "error": "Game not found."}) };
            let main_h = (f_arg(args, 1, 0.0).max(0.0) * 10.0).round() / 10.0;
            let extra_h = (f_arg(args, 2, 0.0).max(0.0) * 10.0).round() / 10.0;
            let comp_h = (f_arg(args, 3, 0.0).max(0.0) * 10.0).round() / 10.0;
            let entry = json!({
                "ok": true,
                "source": "Manual",
                "matched_name": g.get("title").cloned().unwrap_or(json!("")),
                "main_hrs": main_h,
                "extra_hrs": extra_h,
                "comp_hrs": comp_h,
                "fetched_at": now_unix() as i64,
                "manual": true
            });
            let ug = st.update_game(&gid, &json!({"hltb": entry})).map(|x| state.decorate_game(x));
            json!({"ok": true, "hltb": entry, "game": ug})
        }

        _ => json!({"ok": false, "error": format!("Unknown API method: {}", method)}),
    }
}
