//! Kestrel Launcher — Native Rust Desktop Entry Point (tao + wry WebView2 + tiny_http loopback).
#![windows_subsystem = "windows"]
#![recursion_limit = "256"]

mod achievements;
mod api;
mod assets;
mod cloud_sync;
mod config_fx;
mod covers;
mod dlss_manager;
mod genres;
mod hardware;
mod hltb;
mod launcher;
mod media;
mod nexus;
mod optiscaler;
mod pe_info;
mod perf_estimator;
mod ranking_search;
mod saves;
mod scanner;
mod storage;
mod tray;
mod ue_tweaker;
mod updater;
mod win_media;

use api::{dispatch, AppState, WinCmd};
use launcher::GameLauncher;
use serde_json::{json, Value};
use std::fs::{self, File};
use std::io::{Cursor, Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;
use storage::{AppPaths, Storage};
use tao::dpi::LogicalSize;
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder};
use tao::platform::windows::WindowExtWindows;
use tao::window::{Icon, WindowBuilder};
use tiny_http::{Header, Response, Server, StatusCode};
use windows_sys::Win32::Foundation::{HWND, POINT, RECT};
use windows_sys::Win32::Graphics::Dwm::{
    DwmSetWindowAttribute, DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_WINDOW_CORNER_PREFERENCE,
    DWMWCP_ROUND,
};
use windows_sys::Win32::UI::Input::KeyboardAndMouse::{GetAsyncKeyState, VK_LBUTTON, VK_RBUTTON};
use windows_sys::Win32::UI::WindowsAndMessaging::{
    GetCursorPos, GetSystemMetrics, GetWindowRect, MessageBoxW, SetWindowPos, MB_ICONERROR,
    MB_OK, SM_SWAPBUTTON, SWP_NOACTIVATE, SWP_NOZORDER,
};
use wry::{WebContext, WebViewBuilder};

fn make_bridge_js(port: u16) -> String {
    format!(
        r#"
(() => {{
  const port = {port};
  const callApi = async (method, args) => {{
    const res = await fetch(`http://127.0.0.1:${{port}}/api/${{encodeURIComponent(method)}}`, {{
      method: "POST",
      headers: {{ "Content-Type": "application/json" }},
      body: JSON.stringify(args),
    }});
    if (!res.ok) throw new Error(`API ${{method}} HTTP ${{res.status}}`);
    return await res.json();
  }};
  const api = new Proxy({{}}, {{
    get: (_t, prop) => {{
      if (
        typeof prop !== "string" ||
        prop === "then" ||
        prop === "catch" ||
        prop === "finally" ||
        prop === "toJSON" ||
        prop === "toString" ||
        prop === "valueOf" ||
        prop === "nodeType" ||
        prop === "$$typeof"
      ) {{
        return undefined;
      }}
      return (...args) => callApi(prop, args);
    }}
  }});
  window.pywebview = {{ api }};
  window.dispatchEvent(new Event("pywebviewready"));
}})();
"#,
        port = port
    )
}

fn append_log(logs_dir: &Path, line: &str) {
    let _ = fs::create_dir_all(logs_dir);
    let ts = chrono::Local::now().format("%Y-%m-%d %H:%M:%S");
    let msg = format!("[{}] {}\n", ts, line);
    let _ = fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(logs_dir.join("app.log"))
        .and_then(|mut f| f.write_all(msg.as_bytes()));
}

fn show_fatal_box(title: &str, body: &str) {
    let tw: Vec<u16> = title.encode_utf16().chain(std::iter::once(0)).collect();
    let bw: Vec<u16> = body.encode_utf16().chain(std::iter::once(0)).collect();
    unsafe {
        MessageBoxW(std::ptr::null_mut(), bw.as_ptr(), tw.as_ptr(), MB_OK | MB_ICONERROR);
    }
}

fn safe_join_under(base: &Path, rel: &str) -> Option<PathBuf> {
    if rel.is_empty() || rel.contains('\0') {
        return None;
    }
    let clean = rel.trim_start_matches('/').trim_start_matches('\\');
    let base_canon = base.canonicalize().ok()?;
    let target_canon = base.join(clean).canonicalize().ok()?;
    if target_canon.starts_with(&base_canon) && target_canon.is_file() {
        Some(target_canon)
    } else {
        None
    }
}

fn load_window_icon() -> Option<Icon> {
    let (bytes, _) = assets::get_ui_asset("assets/kestrel_mark.png")?;
    let img = image::load_from_memory(bytes).ok()?.into_rgba8();
    let (w, h) = img.dimensions();
    Icon::from_rgba(img.into_raw(), w, h).ok()
}

fn is_light_theme(theme: &str) -> bool {
    matches!(theme, "arctic" | "paper" | "matcha" | "solarized" | "sakura")
}

fn mime_for(p: &Path) -> &'static str {
    match p.extension().and_then(|e| e.to_str()).unwrap_or("").to_lowercase().as_str() {
        "png" => "image/png",
        "jpg" | "jpeg" => "image/jpeg",
        "webp" => "image/webp",
        "gif" => "image/gif",
        "bmp" => "image/bmp",
        "svg" => "image/svg+xml",
        "ico" => "image/x-icon",
        "mp4" | "m4v" => "video/mp4",
        "webm" => "video/webm",
        "mkv" => "video/x-matroska",
        "mov" => "video/quicktime",
        "avi" => "video/x-msvideo",
        _ => "application/octet-stream",
    }
}

fn serve_file_ranged(req: tiny_http::Request, target: &Path, cache_secs: u32) {
    let meta = match target.metadata() {
        Ok(m) if m.is_file() => m,
        _ => { let _ = req.respond(Response::empty(StatusCode(404))); return; }
    };
    let size = meta.len();
    let ctype = mime_for(target);
    let range_hdr = req.headers().iter().find(|h| h.field.equiv("Range")).map(|h| h.value.as_str().to_string());

    if let Some(rh) = range_hdr {
        if let Some(spec) = rh.strip_prefix("bytes=") {
            if let Some((s_str, e_str)) = spec.split(',').next().unwrap_or("").trim().split_once('-') {
                let start = s_str.parse::<u64>().unwrap_or(0).min(size.saturating_sub(1));
                let end = e_str.parse::<u64>().unwrap_or_else(|_| (start + 4 * 1024 * 1024 - 1).min(size.saturating_sub(1))).min(size.saturating_sub(1));
                let len = end.saturating_sub(start) + 1;
                if let Ok(mut f) = File::open(target) {
                    if f.seek(SeekFrom::Start(start)).is_ok() {
                        let mut buf = vec![0u8; len as usize];
                        if f.read_exact(&mut buf).is_ok() {
                            let resp = Response::new(
                                StatusCode(206),
                                vec![
                                    Header::from_bytes("Content-Type", ctype).unwrap(),
                                    Header::from_bytes("Accept-Ranges", "bytes").unwrap(),
                                    Header::from_bytes("Content-Range", format!("bytes {}-{}/{}", start, end, size)).unwrap(),
                                    Header::from_bytes("Cache-Control", format!("max-age={}", cache_secs)).unwrap(),
                                ],
                                Cursor::new(buf),
                                Some(len as usize),
                                None,
                            );
                            let _ = req.respond(resp);
                            return;
                        }
                    }
                }
            }
        }
    }

    if let Ok(f) = File::open(target) {
        let resp = Response::new(
            StatusCode(200),
            vec![
                Header::from_bytes("Content-Type", ctype).unwrap(),
                Header::from_bytes("Accept-Ranges", "bytes").unwrap(),
                Header::from_bytes("Cache-Control", format!("max-age={}", cache_secs)).unwrap(),
            ],
            f,
            Some(size as usize),
            None,
        );
        let _ = req.respond(resp);
    } else {
        let _ = req.respond(Response::empty(StatusCode(404)));
    }
}

fn is_primary_btn_down() -> bool {
    unsafe {
        let swapped = GetSystemMetrics(SM_SWAPBUTTON) != 0;
        let vk = if swapped { VK_RBUTTON } else { VK_LBUTTON };
        (GetAsyncKeyState(vk as i32) as u16 & 0x8000) != 0
    }
}

fn apply_dwm_chrome(hwnd: HWND, theme: &str) {
    let dark_val: i32 = if is_light_theme(theme) { 0 } else { 1 };
    let round_val: i32 = DWMWCP_ROUND;
    unsafe {
        let _ = DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE as u32, &dark_val as *const _ as *const _, 4);
        let _ = DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE as u32, &round_val as *const _ as *const _, 4);
    }
}

fn main() {
    let paths = AppPaths::new();
    let logs_for_hook = paths.logs_dir.clone();
    std::panic::set_hook(Box::new(move |info| {
        let msg = format!("PANIC: {}", info);
        append_log(&logs_for_hook, &msg);
        show_fatal_box("Kestrel Launcher Error", &format!("Kestrel Launcher encountered a fatal error.\n\n{}\n\nLog saved to: {}", info, logs_for_hook.join("app.log").to_string_lossy()));
    }));
    append_log(&paths.logs_dir, &format!("Starting Kestrel Launcher v{} (Rust beta) | data_dir={}", storage::APP_VERSION, paths.data_dir.to_string_lossy()));

    // Persist embedded kestrel.ico once in data_dir for native tray icon
    let tray_ico_path = paths.data_dir.join("kestrel.ico");
    if !tray_ico_path.is_file() {
        if let Some((ico_bytes, _)) = assets::get_ui_asset("assets/kestrel.ico") {
            let _ = fs::write(&tray_ico_path, ico_bytes);
        }
    }

    let storage = Storage::new(paths.clone());
    let server = match Server::http("127.0.0.1:0") {
        Ok(s) => Arc::new(s),
        Err(e) => {
            let msg = format!("Could not bind loopback HTTP server: {}", e);
            append_log(&paths.logs_dir, &msg);
            show_fatal_box("Kestrel Launcher Startup Error", &msg);
            return;
        }
    };
    let port = server.server_addr().to_ip().map(|a| a.port()).unwrap_or(0);
    append_log(&paths.logs_dir, &format!("Loopback HTTP server bound on 127.0.0.1:{}", port));

    let event_loop = EventLoopBuilder::<WinCmd>::with_user_event().build();
    let proxy = event_loop.create_proxy();

    let events = Arc::new(Mutex::new(Vec::<Value>::new()));
    let win_tx = Arc::new(Mutex::new(Some(proxy.clone())));
    let settings_init = storage.get_settings();
    let start_max = settings_init.pointer("/window/maximized").and_then(|v| v.as_bool()).unwrap_or(false);
    let is_maximized = Arc::new(Mutex::new(start_max));

    let events_cb = events.clone();
    let win_tx_cb = win_tx.clone();
    let storage_cb = storage.clone();
    let on_event = Arc::new(move |ev: Value| {
        if let Ok(mut q) = events_cb.lock() { q.push(ev.clone()); }
        if let Ok(g) = win_tx_cb.lock() {
            if let Some(p) = g.as_ref() {
                let js = format!("window.__agEvent && window.__agEvent({});", ev);
                let _ = p.send_event(WinCmd::PushEvent(js));
            }
        }
        // Optional background Cloud Sync on game exit
        if ev.get("type").and_then(|v| v.as_str()) == Some("game_exited") {
            let s = storage_cb.get_settings();
            if s.pointer("/cloud_sync/auto_sync").and_then(|v| v.as_bool()).unwrap_or(false) {
                let st2 = storage_cb.clone();
                let ev2 = events_cb.clone();
                let tx2 = win_tx_cb.clone();
                thread::spawn(move || {
                    let r = cloud_sync::cloud_push(&st2);
                    let msg = if r.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
                        json!({"type": "toast", "level": "info", "message": "Auto-synced saves & stats to cloud."})
                    } else {
                        json!({"type": "toast", "level": "error", "message": format!("Cloud auto-sync failed: {}", r.get("error").and_then(|v| v.as_str()).unwrap_or(""))})
                    };
                    if let Ok(mut q) = ev2.lock() { q.push(msg.clone()); }
                    if let Ok(g) = tx2.lock() {
                        if let Some(p) = g.as_ref() { let _ = p.send_event(WinCmd::PushEvent(format!("window.__agEvent && window.__agEvent({});", msg))); }
                    }
                });
            }
        }
    });

    let launcher = GameLauncher::new(storage.clone(), on_event);
    let app_state = AppState {
        storage: storage.clone(),
        launcher,
        port,
        events,
        win_tx,
        is_maximized: is_maximized.clone(),
        file_exists_cache: Arc::new(Mutex::new(std::collections::HashMap::new())),
    };

    // Multi-threaded loopback HTTP + RPC worker pool (8 threads for instant parallel image/API serving!)
    for _ in 0..8 {
        let srv = server.clone();
        let st_req = app_state.clone();
        thread::spawn(move || {
            for mut req in srv.incoming_requests() {
                let raw_url = req.url().to_string();
                let path_only = raw_url.split('?').next().unwrap_or("/");

                if req.method().as_str() == "OPTIONS" {
                    let resp = Response::empty(StatusCode(204))
                        .with_header(Header::from_bytes("Access-Control-Allow-Origin", "*").unwrap())
                        .with_header(Header::from_bytes("Access-Control-Allow-Headers", "Content-Type").unwrap());
                    let _ = req.respond(resp);
                    continue;
                }

                if let Some(method) = path_only.strip_prefix("/api/") {
                    let mut body = String::new();
                    let _ = req.as_reader().read_to_string(&mut body);
                    let args: Vec<Value> = serde_json::from_str(&body).unwrap_or_default();
                    let m_dec = urlencoding::decode(method).map(|c| c.into_owned()).unwrap_or_else(|_| method.to_string());
                    let result = dispatch(&st_req, &m_dec, &args);
                    let payload = serde_json::to_vec(&result).unwrap_or_else(|_| b"{}".to_vec());
                    let resp = Response::from_data(payload)
                        .with_header(Header::from_bytes("Content-Type", "application/json; charset=utf-8").unwrap())
                        .with_header(Header::from_bytes("Access-Control-Allow-Origin", "*").unwrap());
                    let _ = req.respond(resp);
                    continue;
                }

                if let Some(rel) = path_only.strip_prefix("/covers/") {
                    let dec = urlencoding::decode(rel).map(|c| c.into_owned()).unwrap_or_else(|_| rel.to_string());
                    if let Some(target) = safe_join_under(&st_req.storage.paths.covers_dir, &dec) {
                        serve_file_ranged(req, &target, 3600);
                    } else {
                        let _ = req.respond(Response::empty(StatusCode(404)));
                    }
                    continue;
                }
                if let Some(rel) = path_only.strip_prefix("/ranking_assets/") {
                    let dec = urlencoding::decode(rel).map(|c| c.into_owned()).unwrap_or_else(|_| rel.to_string());
                    if let Some(target) = safe_join_under(&st_req.storage.paths.ranking_assets_dir, &dec) {
                        serve_file_ranged(req, &target, 3600);
                    } else {
                        let _ = req.respond(Response::empty(StatusCode(404)));
                    }
                    continue;
                }
                if let Some(tok) = path_only.strip_prefix("/media_thumb/") {
                    if let Some(thumb) = media::get_or_build_thumbnail(&st_req.storage.paths, tok) {
                        serve_file_ranged(req, &thumb, 86400);
                    } else { let _ = req.respond(Response::empty(StatusCode(404))); }
                    continue;
                }
                if let Some(tok) = path_only.strip_prefix("/media/") {
                    if let Some(target) = media::resolve_media_token(tok) {
                        serve_file_ranged(req, &target, 3600);
                    } else { let _ = req.respond(Response::empty(StatusCode(404))); }
                    continue;
                }

                if path_only == "/favicon.ico" {
                    if let Some((bytes, ctype)) = assets::get_ui_asset("assets/kestrel.ico") {
                        let resp = Response::new(
                            StatusCode(200),
                            vec![
                                Header::from_bytes("Content-Type", ctype).unwrap(),
                                Header::from_bytes("Cache-Control", "public, max-age=86400").unwrap(),
                            ],
                            Cursor::new(bytes),
                            Some(bytes.len()),
                            None,
                        );
                        let _ = req.respond(resp);
                    } else {
                        let _ = req.respond(Response::empty(StatusCode(404)));
                    }
                    continue;
                }

                if let Some((bytes, ctype)) = assets::get_ui_asset(path_only) {
                    let is_immutable = path_only.ends_with(".woff2")
                        || path_only.ends_with(".png")
                        || path_only.ends_with(".ico");
                    let cache_hdr = if is_immutable { "public, max-age=86400" } else { "no-cache" };
                    let resp = Response::new(
                        StatusCode(200),
                        vec![
                            Header::from_bytes("Content-Type", ctype).unwrap(),
                            Header::from_bytes("Cache-Control", cache_hdr).unwrap(),
                        ],
                        Cursor::new(bytes),
                        Some(bytes.len()),
                        None,
                    );
                    let _ = req.respond(resp);
                } else {
                    let _ = req.respond(Response::empty(StatusCode(404)));
                }
            }
        });
    }

    let settings = settings_init;
    let w = settings.pointer("/window/width").and_then(|v| v.as_f64()).unwrap_or(1340.0).max(880.0);
    let h = settings.pointer("/window/height").and_then(|v| v.as_f64()).unwrap_or(840.0).max(560.0);

    let mut win_builder = WindowBuilder::new()
        .with_title("Kestrel Launcher")
        .with_decorations(false)
        .with_resizable(true)
        .with_inner_size(LogicalSize::new(w, h))
        .with_min_inner_size(LogicalSize::new(880.0, 560.0))
        .with_maximized(start_max);
    if let Some(icon) = load_window_icon() {
        win_builder = win_builder.with_window_icon(Some(icon));
    }
    let window = match win_builder.build(&event_loop) {
        Ok(win) => win,
        Err(e) => {
            let msg = format!("Failed to create window: {}", e);
            append_log(&paths.logs_dir, &msg);
            show_fatal_box("Kestrel Launcher Startup Error", &msg);
            return;
        }
    };

    let hwnd = window.hwnd() as HWND;
    let init_theme = settings.get("theme").and_then(|v| v.as_str()).unwrap_or("obsidian").to_string();
    apply_dwm_chrome(hwnd, &init_theme);

    let wv2_dir = paths.data_dir.join("webview2");
    let _ = fs::create_dir_all(&wv2_dir);
    let mut web_context = WebContext::new(Some(wv2_dir.clone()));
    let bg_rgba = if is_light_theme(&init_theme) { (244, 246, 250, 255) } else { (11, 14, 20, 255) };
    let bridge_js = make_bridge_js(port);

    let url = format!("http://127.0.0.1:{}/index.html", port);
    let webview = match WebViewBuilder::with_web_context(&mut web_context)
        .with_background_color(bg_rgba)
        .with_initialization_script(&bridge_js)
        .with_url(&url)
        .build(&window)
    {
        Ok(wv) => {
            append_log(&paths.logs_dir, &format!("WebView2 initialized (data_dir={})", wv2_dir.to_string_lossy()));
            wv
        }
        Err(e) => {
            let msg = format!(
                "Failed to initialize Microsoft Edge WebView2 Runtime.\n\nError: {}\n\nMake sure the WebView2 Runtime is installed (included with Windows 11 / Edge), then try again.",
                e
            );
            append_log(&paths.logs_dir, &msg);
            show_fatal_box("Kestrel Launcher — WebView2 Error", &msg);
            return;
        }
    };

    let drag_token = Arc::new(Mutex::new(0u64));
    let drag_hwnd = hwnd as isize;
    let start_win_loop = move |edge: Option<String>, tok_arc: Arc<Mutex<u64>>| {
        let my_tok = {
            let mut g = tok_arc.lock().unwrap_or_else(|e| e.into_inner());
            *g += 1;
            *g
        };
        thread::spawn(move || {
            let h = drag_hwnd as HWND;
            let mut sp = POINT { x: 0, y: 0 };
            let mut sr = RECT { left: 0, top: 0, right: 0, bottom: 0 };
            unsafe {
                GetCursorPos(&mut sp);
                GetWindowRect(h, &mut sr);
            }
            let sw = sr.right - sr.left;
            let sh = sr.bottom - sr.top;
            while is_primary_btn_down() {
                if *tok_arc.lock().unwrap_or_else(|e| e.into_inner()) != my_tok { break; }
                let mut cp = POINT { x: 0, y: 0 };
                unsafe { GetCursorPos(&mut cp); }
                let dx = cp.x - sp.x;
                let dy = cp.y - sp.y;
                let (mut nx, mut ny, mut nw, mut nh) = (sr.left, sr.top, sw, sh);
                if let Some(ref e) = edge {
                    if e.contains('e') { nw = (sw + dx).max(880); }
                    if e.contains('s') { nh = (sh + dy).max(560); }
                    if e.contains('w') {
                        nw = (sw - dx).max(880);
                        nx = sr.left + (sw - nw);
                    }
                    if e.contains('n') {
                        nh = (sh - dy).max(560);
                        ny = sr.top + (sh - nh);
                    }
                } else {
                    nx = sr.left + dx;
                    ny = sr.top + dy;
                }
                unsafe {
                    SetWindowPos(h, std::ptr::null_mut(), nx, ny, nw, nh, SWP_NOZORDER | SWP_NOACTIVATE);
                }
                thread::sleep(Duration::from_millis(6)); // ~165 Hz ultra-smooth drag/resize!
            }
        });
    };

    let tray_ico_for_loop = tray_ico_path.clone();
    event_loop.run(move |event, _, control_flow| {
        *control_flow = ControlFlow::Wait;
        match event {
            Event::WindowEvent { event: WindowEvent::CloseRequested, .. } => {
                tray::hide_tray_icon();
                *control_flow = ControlFlow::Exit;
            }
            Event::UserEvent(cmd) => match cmd {
                WinCmd::InitChrome => apply_dwm_chrome(window.hwnd() as HWND, storage.get_settings().get("theme").and_then(|v| v.as_str()).unwrap_or("obsidian")),
                WinCmd::SetTheme(t) => apply_dwm_chrome(window.hwnd() as HWND, &t),
                WinCmd::StartDrag => {
                    if !window.is_maximized() {
                        start_win_loop(None, drag_token.clone());
                    }
                }
                WinCmd::StartResize(edge) => {
                    if !window.is_maximized() {
                        start_win_loop(Some(edge), drag_token.clone());
                    }
                }
                WinCmd::StopDrag => {
                    let mut g = drag_token.lock().unwrap_or_else(|e| e.into_inner());
                    *g += 1;
                }
                WinCmd::ToggleMaximize => {
                    let next = !window.is_maximized();
                    window.set_maximized(next);
                    *is_maximized.lock().unwrap_or_else(|e| e.into_inner()) = next;
                    let _ = webview.evaluate_script(&format!("window.__agEvent && window.__agEvent({{\"type\":\"window_state\",\"maximized\":{}}});", next));
                }
                WinCmd::Minimize => window.set_minimized(true),
                WinCmd::HideToTray => {
                    let sz = window.inner_size();
                    let sf = window.scale_factor();
                    storage.update_settings(&json!({"window": {
                        "width": (sz.width as f64 / sf).round() as i64,
                        "height": (sz.height as f64 / sf).round() as i64,
                        "maximized": window.is_maximized()
                    }}));
                    window.set_visible(false);
                    tray::show_tray_icon(proxy.clone(), Some(tray_ico_for_loop.clone()));
                }
                WinCmd::RestoreFromTray => {
                    tray::hide_tray_icon();
                    window.set_visible(true);
                    window.set_minimized(false);
                    window.set_focus();
                }
                WinCmd::DisposeTray => {
                    tray::hide_tray_icon();
                }
                WinCmd::SaveGeometry => {
                    let sz = window.inner_size();
                    let sf = window.scale_factor();
                    storage.update_settings(&json!({"window": {
                        "width": (sz.width as f64 / sf).round() as i64,
                        "height": (sz.height as f64 / sf).round() as i64,
                        "maximized": window.is_maximized()
                    }}));
                }
                WinCmd::Close => {
                    tray::hide_tray_icon();
                    let sz = window.inner_size();
                    let sf = window.scale_factor();
                    storage.update_settings(&json!({"window": {
                        "width": (sz.width as f64 / sf).round() as i64,
                        "height": (sz.height as f64 / sf).round() as i64,
                        "maximized": window.is_maximized()
                    }}));
                    append_log(&paths.logs_dir, "Clean shutdown requested.");
                    *control_flow = ControlFlow::Exit;
                }
                WinCmd::PushEvent(js) => { let _ = webview.evaluate_script(&js); }
                WinCmd::DestroyAfter(ms) => {
                    let p2 = proxy.clone();
                    thread::spawn(move || {
                        thread::sleep(Duration::from_millis(ms));
                        let _ = p2.send_event(WinCmd::Close);
                    });
                }
            },
            _ => {}
        }
    });
}
