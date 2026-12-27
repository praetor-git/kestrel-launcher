//! Native Rust game launcher with per-game Launch Profiles, Crash Watchdog & throttled sysinfo tracking.

use serde_json::{json, Value};
use std::collections::HashMap;
use std::path::Path;
use std::process::{Child, Command};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};
use sysinfo::{Pid, ProcessRefreshKind, ProcessesToUpdate, RefreshKind, System, UpdateKind};
use uuid::Uuid;

use crate::saves::create_backup;
use crate::storage::{now_unix, Storage};

fn launch_elevated(exe: &Path, args: &str, work_dir: &Path) -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        use windows_sys::Win32::UI::Shell::ShellExecuteW;
        let to_w = |s: &str| -> Vec<u16> { s.encode_utf16().chain(std::iter::once(0)).collect() };
        let op = to_w("runas");
        let file = to_w(&exe.to_string_lossy());
        let params = if args.is_empty() { None } else { Some(to_w(args)) };
        let dir = to_w(&work_dir.to_string_lossy());
        let ret = unsafe {
            ShellExecuteW(
                std::ptr::null_mut(),
                op.as_ptr(),
                file.as_ptr(),
                params.as_ref().map(|v| v.as_ptr()).unwrap_or(std::ptr::null()),
                dir.as_ptr(),
                1, // SW_SHOWNORMAL
            )
        } as isize;
        if ret <= 32 {
            return Err(format!("Failed to launch as administrator (code {}).", ret));
        }
        return Ok(());
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = (exe, args, work_dir);
        Err("Elevation not supported on this platform.".to_string())
    }
}

#[derive(Clone)]
struct ActiveSession {
    title: String,
    install_dir: String,
    pid: u32,
    started_at: f64,
    ram_mb: u64,
    profile_id: String,
    profile_name: String,
    stopped_by_user: bool,
}

pub type EventCallback = Arc<dyn Fn(Value) + Send + Sync>;

#[derive(Clone)]
pub struct GameLauncher {
    storage: Storage,
    on_event: EventCallback,
    active: Arc<Mutex<HashMap<String, ActiveSession>>>,
}

impl GameLauncher {
    pub fn new(storage: Storage, on_event: EventCallback) -> Self {
        Self {
            storage,
            on_event,
            active: Arc::new(Mutex::new(HashMap::new())),
        }
    }

    pub fn get_running_games(&self) -> Vec<Value> {
        let now = now_unix();
        self.active
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .iter()
            .map(|(gid, info)| {
                json!({
                    "game_id": gid,
                    "title": info.title,
                    "pid": info.pid,
                    "started_at": info.started_at,
                    "elapsed_sec": (now - info.started_at).max(0.0) as i64,
                    "ram_mb": info.ram_mb,
                    "profile_id": info.profile_id,
                    "profile_name": info.profile_name
                })
            })
            .collect()
    }

    pub fn is_running(&self, game_id: &str) -> bool {
        self.active
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .contains_key(game_id)
    }

    pub fn launch(&self, game_id: &str, profile_id: &str) -> Value {
        let game = match self.storage.get_game(game_id) {
            Some(g) => g,
            None => return json!({"ok": false, "error": "Game not found."}),
        };
        let title = game.get("title").and_then(|v| v.as_str()).unwrap_or("Game").to_string();
        if self.is_running(game_id) {
            return json!({"ok": false, "error": format!("{} is already running.", title)});
        }

        // Resolve optional Launch Profile override
        let active_profile: Option<&Value> = if !profile_id.trim().is_empty() {
            game.get("launch_profiles")
                .and_then(|v| v.as_array())
                .and_then(|arr| arr.iter().find(|p| p.get("id").and_then(|v| v.as_str()) == Some(profile_id)))
        } else {
            None
        };
        let profile_name = active_profile
            .and_then(|p| p.get("name"))
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();
        let exe_str = active_profile
            .and_then(|p| p.get("exe_path"))
            .and_then(|v| v.as_str())
            .filter(|s| !s.trim().is_empty())
            .or_else(|| game.get("exe_path").and_then(|v| v.as_str()))
            .unwrap_or("");

        let exe = Path::new(exe_str);
        if !exe.is_file() {
            return json!({"ok": false, "error": format!("Executable not found:\n{}", exe_str)});
        }

        let settings = self.storage.get_settings();
        let retention = settings.get("backup_retention").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
        let auto_bak_launch = game.get("auto_backup").and_then(|v| v.as_bool()).unwrap_or(true)
            && settings.get("auto_backup_on_launch").and_then(|v| v.as_bool()).unwrap_or(true);

        let mut pre_backup = String::new();
        if auto_bak_launch {
            let bres = create_backup(&self.storage.paths, &game, "pre_launch", "", false, retention);
            if bres.get("ok").and_then(|v| v.as_bool()).unwrap_or(false)
                && !bres.get("skipped").and_then(|v| v.as_bool()).unwrap_or(false)
            {
                pre_backup = bres
                    .pointer("/backup/filename")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string();
                (self.on_event)(json!({"type": "toast", "level": "success", "message": format!("Auto-backed up saves for {}", title)}));
            }
        }

        let work_dir = active_profile
            .and_then(|p| p.get("working_dir"))
            .and_then(|v| v.as_str())
            .filter(|d| !d.trim().is_empty() && Path::new(d).is_dir())
            .or_else(|| game.get("working_dir").and_then(|v| v.as_str()).filter(|d| Path::new(d).is_dir()))
            .map(Path::new)
            .unwrap_or_else(|| exe.parent().unwrap_or_else(|| Path::new(".")));

        let raw_args = active_profile
            .and_then(|p| p.get("launch_args"))
            .and_then(|v| v.as_str())
            .or_else(|| game.get("launch_args").and_then(|v| v.as_str()))
            .unwrap_or("")
            .trim();
        let args: Vec<&str> = if raw_args.is_empty() { Vec::new() } else { raw_args.split_whitespace().collect() };

        let run_as_admin = active_profile
            .and_then(|p| p.get("run_as_admin"))
            .and_then(|v| v.as_bool())
            .unwrap_or_else(|| game.get("run_as_admin").and_then(|v| v.as_bool()).unwrap_or(false));

        let mut child: Option<Child> = None;
        let mut launched_elevated = false;
        let pid: u32;
        if run_as_admin {
            if let Err(e) = launch_elevated(exe, raw_args, work_dir) {
                return json!({"ok": false, "error": e});
            }
            launched_elevated = true;
            pid = 0;
        } else {
            let mut cmd = Command::new(exe);
            cmd.args(&args).current_dir(work_dir);
            match cmd.spawn() {
                Ok(c) => {
                    pid = c.id();
                    child = Some(c);
                }
                Err(e) if e.raw_os_error() == Some(740) => {
                    // ERROR_ELEVATION_REQUIRED (e.g. RUNASADMIN in Windows AppCompatFlags)
                    if let Err(ev) = launch_elevated(exe, raw_args, work_dir) {
                        return json!({"ok": false, "error": ev});
                    }
                    launched_elevated = true;
                    pid = 0;
                }
                Err(e) => return json!({"ok": false, "error": format!("Could not launch game: {}", e)}),
            }
        }
        let started_at = now_unix();
        let exe_name = exe.file_name().map(|n| n.to_string_lossy().to_lowercase()).unwrap_or_default();
        let install_low = game
            .get("install_dir")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_lowercase();

        self.active.lock().unwrap_or_else(|e| e.into_inner()).insert(
            game_id.to_string(),
            ActiveSession {
                title: title.clone(),
                install_dir: install_low.clone(),
                pid,
                started_at,
                ram_mb: 0,
                profile_id: if active_profile.is_some() { profile_id.to_string() } else { String::new() },
                profile_name: profile_name.clone(),
                stopped_by_user: false,
            },
        );

        (self.on_event)(json!({
            "type": "game_started",
            "game_id": game_id,
            "title": title,
            "pid": pid,
            "profile_name": profile_name
        }));

        let storage = self.storage.clone();
        let on_event = self.on_event.clone();
        let active = self.active.clone();
        let gid = game_id.to_string();
        let pre_bak_ret = pre_backup.clone();
        let prof_name_ret = profile_name.clone();
        thread::spawn(move || {
            let mut sys = System::new_with_specifics(
                RefreshKind::nothing().with_processes(ProcessRefreshKind::nothing().with_memory().with_exe(UpdateKind::OnlyIfNotSet)),
            );
            let mut root_pid = pid;
            let mut exit_code: Option<i32> = None;
            let mut miss = 0u32;
            let mut saw_process = !launched_elevated;
            let mut last_full = Instant::now();
            let break_mins = storage.get_settings().get("break_reminder_minutes").and_then(|v| v.as_u64()).unwrap_or(0);
            let mut reminded = false;

            thread::sleep(Duration::from_secs(if launched_elevated { 1 } else { 2 }));
            loop {
                if exit_code.is_none() {
                    if let Some(ch) = child.as_mut() {
                        if let Ok(Some(st)) = ch.try_wait() {
                            exit_code = st.code();
                        }
                    }
                }

                let do_full = !saw_process || last_full.elapsed() >= Duration::from_secs(15);
                if do_full {
                    sys.refresh_processes(ProcessesToUpdate::All, true);
                    last_full = Instant::now();
                } else if root_pid != 0 {
                    sys.refresh_processes(ProcessesToUpdate::Some(&[Pid::from_u32(root_pid)]), true);
                }

                let mut total_mem = 0u64;
                let mut alive_pid: Option<u32> = None;

                if root_pid != 0 {
                    if let Some(rp) = sys.process(Pid::from_u32(root_pid)) {
                        total_mem += rp.memory();
                        alive_pid = Some(root_pid);
                    }
                }

                if alive_pid.is_none() || do_full {
                    for (p_id, proc_) in sys.processes() {
                        let pn = proc_.name().to_string_lossy().to_lowercase();
                        if pn.contains("crash") || pn.contains("reporter") || pn.contains("unitycrashhandler") {
                            continue;
                        }
                        let pe = proc_.exe().map(|x| x.to_string_lossy().to_lowercase()).unwrap_or_default();
                        if (!install_low.is_empty() && pe.starts_with(&install_low)) || (alive_pid.is_none() && pn == exe_name) {
                            total_mem += proc_.memory();
                            if alive_pid.is_none() {
                                alive_pid = Some(p_id.as_u32());
                            }
                        }
                    }
                }

                if let Some(ap) = alive_pid {
                    miss = 0;
                    saw_process = true;
                    root_pid = ap;
                    if let Some(s) = active.lock().unwrap_or_else(|e| e.into_inner()).get_mut(&gid) {
                        s.pid = ap;
                        s.ram_mb = total_mem / (1024 * 1024);
                    }
                } else {
                    miss += 1;
                    let max_miss = if saw_process { 3 } else { 8 };
                    if miss >= max_miss { break; }
                }

                if break_mins > 0 && !reminded && (now_unix() - started_at) >= (break_mins as f64 * 60.0) {
                    reminded = true;
                    on_event(json!({"type": "toast", "level": "info", "message": format!("You've been playing for {} min — stretch & hydrate!", break_mins)}));
                }
                thread::sleep(Duration::from_secs(2));
            }

            let ended_at = now_unix();
            let duration = ((ended_at - started_at) as i64).max(1);
            let game_now = storage.get_game(&gid);
            let cur_settings = storage.get_settings();
            let mut post_backup = String::new();
            if let Some(gn) = &game_now {
                if gn.get("auto_backup").and_then(|v| v.as_bool()).unwrap_or(true)
                    && cur_settings.get("auto_backup_on_exit").and_then(|v| v.as_bool()).unwrap_or(true)
                {
                    let ret = cur_settings.get("backup_retention").and_then(|v| v.as_u64()).unwrap_or(15) as usize;
                    let bres = create_backup(&storage.paths, gn, "post_exit", "", false, ret);
                    if bres.get("ok").and_then(|v| v.as_bool()).unwrap_or(false)
                        && !bres.get("skipped").and_then(|v| v.as_bool()).unwrap_or(false)
                    {
                        post_backup = bres.pointer("/backup/filename").and_then(|v| v.as_str()).unwrap_or("").to_string();
                    }
                }
            }

            let (stopped_by_user, prof_name_end) = active
                .lock()
                .unwrap_or_else(|e| e.into_inner())
                .get(&gid)
                .map(|s| (s.stopped_by_user, s.profile_name.clone()))
                .unwrap_or((false, String::new()));

            let final_rc = exit_code.unwrap_or(0);
            let crashed = !stopped_by_user && final_rc != 0 && duration < 30;
            let gtitle = game_now.as_ref().and_then(|x| x.get("title")).and_then(|v| v.as_str()).unwrap_or("Unknown").to_string();

            let session = json!({
                "id": &Uuid::new_v4().simple().to_string()[..10],
                "game_id": gid,
                "game_title": gtitle,
                "started_at": started_at,
                "ended_at": ended_at,
                "duration_sec": duration,
                "exit_code": final_rc,
                "crashed": crashed,
                "profile_name": prof_name_end,
                "backup_pre": pre_backup,
                "backup_post": post_backup,
                "note": if crashed { "Possible early crash" } else { "" }
            });
            storage.add_session(session.clone());
            active.lock().unwrap_or_else(|e| e.into_inner()).remove(&gid);
            on_event(json!({
                "type": "game_exited",
                "game_id": gid,
                "title": gtitle,
                "duration_sec": duration,
                "exit_code": final_rc,
                "crashed": crashed,
                "profile_name": prof_name_end,
                "pre_backup": pre_backup,
                "post_backup": post_backup,
                "session": session
            }));
        });

        json!({"ok": true, "pid": pid, "pre_backup": pre_bak_ret, "profile_name": prof_name_ret})
    }

    pub fn stop_game(&self, game_id: &str) -> Value {
        let info = {
            let mut guard = self.active.lock().unwrap_or_else(|e| e.into_inner());
            if let Some(s) = guard.get_mut(game_id) {
                s.stopped_by_user = true;
                Some(s.clone())
            } else {
                None
            }
        };
        let info = match info {
            Some(i) => i,
            None => return json!({"ok": false, "error": "Game is not running."}),
        };
        let mut sys = System::new();
        sys.refresh_processes(ProcessesToUpdate::All, true);
        let mut killed = 0;
        for (p_id, proc_) in sys.processes() {
            let pe = proc_.exe().map(|x| x.to_string_lossy().to_lowercase()).unwrap_or_default();
            if p_id.as_u32() == info.pid || (!info.install_dir.is_empty() && pe.starts_with(&info.install_dir)) {
                if proc_.kill() {
                    killed += 1;
                }
            }
        }
        json!({"ok": killed > 0, "terminated": killed})
    }
}
