//! PlayStation-style Trophy system with keyless Steam IPlayerService fetcher + emulator detection.

use once_cell::sync::Lazy;
use regex::Regex;
use reqwest::blocking::Client;
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Duration;
use uuid::Uuid;

use crate::storage::{now_unix, AppPaths};

const CDN_ICON_BASE: &str = "https://shared.fastly.steamstatic.com/community_assets/images/apps";

fn trophy_points(grade: &str) -> i64 {
    match grade {
        "platinum" => 300,
        "gold" => 90,
        "silver" => 30,
        _ => 15,
    }
}

pub fn compute_trophy_level(total_points: i64) -> Value {
    let mut rem = total_points.max(0);
    let mut level = 1i64;
    let mut step = 60i64;
    while level < 999 {
        step = if level < 100 { 60 } else if level < 200 { 90 } else if level < 300 { 450 } else { 900 };
        if rem >= step {
            rem -= step;
            level += 1;
        } else {
            break;
        }
    }
    let tier = if level >= 600 { "platinum" } else if level >= 400 { "gold" } else if level >= 200 { "silver" } else { "bronze" };
    let pct = if step > 0 { ((rem as f64 / step as f64) * 100.0).round() as i64 } else { 100 };
    json!({
        "level": level,
        "points": total_points.max(0),
        "current_xp": rem,
        "next_xp": step,
        "progress_pct": pct.min(100),
        "tier": tier
    })
}

fn norm_key(s: &str) -> String {
    s.chars().filter(|c| c.is_ascii_alphanumeric()).flat_map(|c| c.to_lowercase()).collect()
}

fn cache_path(paths: &AppPaths, game_id: &str, appid: &str) -> PathBuf {
    let d = paths.achievements_dir.join("cache");
    let _ = fs::create_dir_all(&d);
    if !appid.is_empty() { d.join(format!("{}_{}.json", game_id, appid)) } else { d.join(format!("{}.json", game_id)) }
}

fn manual_path(paths: &AppPaths, game_id: &str) -> PathBuf {
    let d = paths.achievements_dir.join("manual");
    let _ = fs::create_dir_all(&d);
    d.join(format!("{}.json", game_id))
}

fn load_manual(paths: &AppPaths, game_id: &str) -> Value {
    let p = manual_path(paths, game_id);
    if p.is_file() {
        if let Ok(t) = fs::read_to_string(&p) {
            if let Ok(v) = serde_json::from_str::<Value>(&t) {
                return v;
            }
        }
    }
    json!({"unlocked": {}, "custom": [], "linked_files": []})
}

fn save_manual(paths: &AppPaths, game_id: &str, data: &Value) {
    let _ = fs::write(manual_path(paths, game_id), serde_json::to_vec_pretty(data).unwrap_or_default());
}

fn read_appid_ini(fp: &Path) -> String {
    static RE: Lazy<Regex> = Lazy::new(|| Regex::new(r#"(?im)^\s*(?:RealAppId|AppId|AppID|id)\s*=\s*"?(\d{3,10})"?"#).unwrap());
    fs::read_to_string(fp).ok().and_then(|t| RE.captures(&t).map(|c| c[1].to_string())).unwrap_or_default()
}

pub fn detect_emulator(paths: &AppPaths, game: &Value) -> Value {
    let gid = game.get("id").and_then(|v| v.as_str()).unwrap_or("");
    let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
    let mut appid = game.get("steam_appid").and_then(|v| v.as_str()).unwrap_or("").to_string();
    let mut emu = "standalone";
    let mut emu_label = "Standalone DRM-Free";
    let mut prog_files: Vec<(String, PathBuf)> = Vec::new();
    let mut seen: HashSet<String> = HashSet::new();
    let mut push_prog = |lbl: &str, fp: PathBuf| {
        if fp.exists() {
            let k = fp.to_string_lossy().to_lowercase();
            if seen.insert(k) { prog_files.push((lbl.into(), fp)); }
        }
    };

    if !install_dir.is_empty() {
        let root = Path::new(install_dir);
        for d in [root.to_path_buf(), root.join("steam_settings")] {
            if d.join("achievements.json").is_file() {
                emu = "goldberg";
                emu_label = "Goldberg SteamEmu";
            }
        }
        if root.join("SteamData").join("user_stats.ini").is_file() {
            emu = "tenoke";
            emu_label = "TENOKE";
            push_prog("TENOKE", root.join("SteamData").join("user_stats.ini"));
        }
        if root.join("achievements.ini").is_file() {
            if emu == "standalone" { emu = "scene_emu"; emu_label = "Scene SteamEmu"; }
            push_prog("Game Folder", root.join("achievements.ini"));
        }
        for ini_name in ["steam_emu.ini", "codex.ini", "tenoke.ini", "flt.ini", "SmartSteamEmu.ini"] {
            let p = root.join(ini_name);
            if p.is_file() {
                if appid.is_empty() { appid = read_appid_ini(&p); }
                if emu == "standalone" { emu = "scene_emu"; emu_label = "Scene SteamEmu"; }
            }
        }
    }

    // Check common Windows emulator achievement locations by AppID
    if !appid.is_empty() {
        let appdata = PathBuf::from(env::var("APPDATA").unwrap_or_default());
        let pub_docs = PathBuf::from(r"C:\Users\Public\Documents");
        for (lbl, p) in [
            ("Goldberg AppData", appdata.join("Goldberg SteamEmu Saves").join(&appid).join("achievements.json")),
            ("GSE Saves", appdata.join("GSE Saves").join(&appid).join("achievements.json")),
            ("CODEX", pub_docs.join("Steam").join("CODEX").join(&appid).join("achievements.ini")),
            ("RUNE", pub_docs.join("Steam").join("RUNE").join(&appid).join("achievements.ini")),
            ("EMPRESS", appdata.join("EMPRESS").join(&appid).join("remote").join("achievements.ini")),
            ("FLT", appdata.join("FLT").join(&appid).join("stats")),
        ] {
            push_prog(lbl, p);
        }
    }

    let manual = load_manual(paths, gid);
    if let Some(arr) = manual.get("linked_files").and_then(|v| v.as_array()) {
        for lf in arr {
            if let Some(s) = lf.as_str() {
                push_prog("Linked", PathBuf::from(s));
            }
        }
    }

    let pf_out: Vec<Value> = prog_files.iter().map(|(l, p)| json!({"label": l, "path": p.to_string_lossy()})).collect();
    json!({
        "emulator": emu,
        "emulator_label": emu_label,
        "steam_appid": appid,
        "progress_files": pf_out
    })
}

fn parse_progress_file(fp: &Path, source: &str) -> Vec<(String, i64, String)> {
    let mut out = Vec::new();
    if fp.is_dir() {
        if let Ok(rd) = fs::read_dir(fp) {
            for ent in rd.filter_map(|e| e.ok()) {
                if ent.file_type().map(|t| t.is_file()).unwrap_or(false) {
                    out.push((ent.file_name().to_string_lossy().to_string(), 0, source.into()));
                }
            }
        }
        return out;
    }
    let txt = match fs::read_to_string(fp) { Ok(t) => t, Err(_) => return out };
    let ext = fp.extension().and_then(|e| e.to_str()).unwrap_or("").to_lowercase();
    if ext == "json" {
        if let Ok(v) = serde_json::from_str::<Value>(&txt) {
            if let Some(map) = v.as_object() {
                for (k, val) in map {
                    let earned = val.get("earned").and_then(|x| x.as_bool()).unwrap_or(false)
                        || val.get("unlocked").and_then(|x| x.as_bool()).unwrap_or(false);
                    if earned {
                        let ts = val.get("earned_time").or_else(|| val.get("unlock_time")).and_then(|x| x.as_i64()).unwrap_or(0);
                        out.push((k.clone(), ts, source.into()));
                    }
                }
            }
        }
    } else {
        // INI format (CODEX/RUNE/TENOKE)
        let mut cur_sec = String::new();
        for line in txt.lines() {
            let s = line.trim();
            if s.starts_with('[') && s.ends_with(']') {
                cur_sec = s[1..s.len() - 1].trim().to_string();
            } else if let Some((k, v)) = s.split_once('=') {
                let kl = k.trim().to_lowercase();
                let vl = v.trim().to_lowercase();
                if kl == "achieved" && (vl == "1" || vl == "true") && !cur_sec.is_empty() {
                    out.push((cur_sec.clone(), 0, source.into()));
                } else if cur_sec.eq_ignore_ascii_case("achievements") && (vl == "1" || vl == "true") {
                    out.push((k.trim().to_string(), 0, source.into()));
                }
            }
        }
    }
    out
}

fn grade_for(pct: Option<f64>, idx: usize, total: usize) -> &'static str {
    if let Some(p) = pct {
        if p < 12.0 { "gold" } else if p < 38.0 { "silver" } else { "bronze" }
    } else if total >= 10 && idx >= total.saturating_sub(2) {
        "gold"
    } else if idx % 4 == 0 {
        "silver"
    } else {
        "bronze"
    }
}

pub fn sync_achievements_for_game(paths: &AppPaths, game: &Value, _api_key: &str, appid_override: &str) -> Value {
    let gid = game.get("id").and_then(|v| v.as_str()).unwrap_or("");
    let title = game.get("title").and_then(|v| v.as_str()).unwrap_or("");
    let emu = detect_emulator(paths, game);
    let mut appid = if !appid_override.trim().is_empty() {
        appid_override.trim().to_string()
    } else {
        emu.get("steam_appid").and_then(|v| v.as_str()).unwrap_or("").to_string()
    };

    let client = match Client::builder().user_agent("KestrelLauncher/1.0").timeout(Duration::from_secs(12)).build() {
        Ok(c) => c,
        Err(e) => return json!({"ok": false, "error": e.to_string()}),
    };

    if appid.is_empty() && !title.is_empty() {
        let su = format!("https://store.steampowered.com/api/storesearch/?term={}&l=english&cc=US", urlencoding::encode(title));
        if let Ok(r) = client.get(&su).send() {
            if let Ok(js) = r.json::<Value>() {
                if let Some(id) = js.pointer("/items/0/id").and_then(|v| v.as_i64()) {
                    appid = id.to_string();
                }
            }
        }
    }

    if appid.is_empty() {
        return json!({"ok": false, "error": "Could not determine Steam AppID. Enter it manually and click Sync."});
    }

    // Keyless Steam IPlayerService/GetGameAchievements/v1 (Vespera v6.2 method — includes hidden descriptions & rarity %!)
    let url = format!("https://api.steampowered.com/IPlayerService/GetGameAchievements/v1/?appid={}&language=english", appid);
    let mut items = Vec::new();
    let mut source = "Steam IPlayerService";

    if let Ok(r) = client.get(&url).send() {
        if r.status().is_success() {
            if let Ok(js) = r.json::<Value>() {
                if let Some(arr) = js.pointer("/response/achievements").and_then(|v| v.as_array()) {
                    for it in arr {
                        let api_name = it.get("internal_name").and_then(|v| v.as_str()).unwrap_or("");
                        let name = it.get("localized_name").and_then(|v| v.as_str()).unwrap_or(api_name);
                        let desc = it.get("localized_desc").and_then(|v| v.as_str()).unwrap_or("");
                        let icon = it.get("icon").and_then(|v| v.as_str()).map(|f| format!("{}/{}/{}", CDN_ICON_BASE, appid, f)).unwrap_or_default();
                        let icon_gray = it.get("icon_gray").and_then(|v| v.as_str()).map(|f| format!("{}/{}/{}", CDN_ICON_BASE, appid, f)).unwrap_or_default();
                        let pct = it.get("player_percent_unlocked").and_then(|v| v.as_str()).and_then(|s| s.parse::<f64>().ok())
                            .or_else(|| it.get("player_percent_unlocked").and_then(|v| v.as_f64()));
                        items.push(json!({
                            "id": norm_key(api_name),
                            "api_name": api_name,
                            "name": name,
                            "description": desc,
                            "icon": icon,
                            "icon_gray": icon_gray,
                            "global_percent": pct,
                            "hidden": it.get("hidden").and_then(|v| v.as_bool()).unwrap_or(false)
                        }));
                    }
                }
            }
        }
    }

    // Fallback: local Goldberg steam_settings/achievements.json
    if items.is_empty() {
        let install_dir = game.get("install_dir").and_then(|v| v.as_str()).unwrap_or("");
        for cand in [
            Path::new(install_dir).join("steam_settings").join("achievements.json"),
            Path::new(install_dir).join("achievements.json"),
        ] {
            if cand.is_file() {
                if let Ok(t) = fs::read_to_string(&cand) {
                    if let Ok(arr) = serde_json::from_str::<Vec<Value>>(&t) {
                        source = "Local Schema";
                        for it in arr {
                            let api_name = it.get("name").and_then(|v| v.as_str()).unwrap_or("");
                            items.push(json!({
                                "id": norm_key(api_name),
                                "api_name": api_name,
                                "name": it.get("displayName").and_then(|v| v.as_str()).unwrap_or(api_name),
                                "description": it.get("description").and_then(|v| v.as_str()).unwrap_or(""),
                                "icon": "",
                                "icon_gray": "",
                                "global_percent": Value::Null,
                                "hidden": it.get("hidden").and_then(|v| v.as_i64()).unwrap_or(0) != 0
                            }));
                        }
                        break;
                    }
                }
            }
        }
    }

    if items.is_empty() {
        return json!({"ok": false, "error": "No achievements found on Steam or locally for this AppID."});
    }

    let payload = json!({
        "appid": appid,
        "source": source,
        "synced_at": now_unix(),
        "items": items
    });
    let _ = fs::write(cache_path(paths, gid, &appid), serde_json::to_vec_pretty(&payload).unwrap_or_default());
    json!({"ok": true, "appid": appid, "source": source, "count": items.len()})
}

pub fn get_game_achievements(paths: &AppPaths, game: &Value) -> Value {
    let gid = game.get("id").and_then(|v| v.as_str()).unwrap_or("");
    let emu = detect_emulator(paths, game);
    let appid = game.get("steam_appid").and_then(|v| v.as_str()).filter(|s| !s.is_empty())
        .or_else(|| emu.get("steam_appid").and_then(|v| v.as_str()))
        .unwrap_or("")
        .to_string();

    let mut cache: Option<Value> = None;
    for cp in [cache_path(paths, gid, &appid), cache_path(paths, gid, "")] {
        if cp.is_file() {
            if let Ok(t) = fs::read_to_string(&cp) {
                if let Ok(v) = serde_json::from_str::<Value>(&t) {
                    if v.get("items").and_then(|x| x.as_array()).map(|a| !a.is_empty()).unwrap_or(false) {
                        cache = Some(v);
                        break;
                    }
                }
            }
        }
    }

    let manual = load_manual(paths, gid);
    let empty_obj = serde_json::Map::new();
    let man_unlocked = manual.get("unlocked").and_then(|v| v.as_object()).unwrap_or(&empty_obj);
    let custom_arr = manual.get("custom").and_then(|v| v.as_array()).cloned().unwrap_or_default();

    let mut local_map: HashMap<String, (i64, String)> = HashMap::new();
    let mut local_sources = Vec::new();
    if let Some(pfs) = emu.get("progress_files").and_then(|v| v.as_array()) {
        for pf in pfs {
            let lbl = pf.get("label").and_then(|v| v.as_str()).unwrap_or("Local");
            let p_str = pf.get("path").and_then(|v| v.as_str()).unwrap_or("");
            let rows = parse_progress_file(Path::new(p_str), lbl);
            if !rows.is_empty() {
                local_sources.push(format!("{}: {}", lbl, p_str));
                for (k, ts, src) in rows {
                    local_map.entry(norm_key(&k)).or_insert((ts, src));
                }
            }
        }
    }

    let raw_items = cache.as_ref().and_then(|c| c.get("items")).and_then(|v| v.as_array()).cloned().unwrap_or_default();
    let total_raw = raw_items.len();
    let mut earned_counts = HashMap::from([("platinum", 0i64), ("gold", 0), ("silver", 0), ("bronze", 0)]);
    let mut total_counts = HashMap::from([("platinum", 0i64), ("gold", 0), ("silver", 0), ("bronze", 0)]);
    let mut earned_pts = 0i64;
    let mut total_pts = 0i64;
    let mut unlocked_reg = 0usize;
    let mut items_out = Vec::new();

    for (idx, raw) in raw_items.iter().enumerate() {
        let kid = raw.get("id").and_then(|v| v.as_str()).unwrap_or("");
        let kapi = norm_key(raw.get("api_name").and_then(|v| v.as_str()).unwrap_or(""));
        let loc = local_map.get(&kapi).or_else(|| local_map.get(kid));
        let man = man_unlocked.get(kid);
        let (is_un, un_at, un_src) = if let Some(m) = man {
            let u = m.get("unlocked").and_then(|v| v.as_bool()).unwrap_or(false);
            (u, m.get("unlocked_at").and_then(|v| v.as_i64()).unwrap_or(0), if u { "Manual" } else { "" })
        } else if let Some((ts, src)) = loc {
            (true, *ts, src.as_str())
        } else {
            (false, 0, "")
        };
        let pct = raw.get("global_percent").and_then(|v| v.as_f64());
        let grade = grade_for(pct, idx, total_raw);
        let pts = trophy_points(grade);
        *total_counts.entry(grade).or_insert(0) += 1;
        total_pts += pts;
        if is_un {
            unlocked_reg += 1;
            *earned_counts.entry(grade).or_insert(0) += 1;
            earned_pts += pts;
        }
        items_out.push(json!({
            "id": kid,
            "api_name": raw.get("api_name").and_then(|v| v.as_str()).unwrap_or(""),
            "name": raw.get("name").and_then(|v| v.as_str()).unwrap_or(""),
            "description": raw.get("description").and_then(|v| v.as_str()).unwrap_or(""),
            "icon": raw.get("icon").and_then(|v| v.as_str()).unwrap_or(""),
            "icon_gray": raw.get("icon_gray").and_then(|v| v.as_str()).unwrap_or(""),
            "global_percent": pct,
            "grade": grade,
            "points": pts,
            "unlocked": is_un,
            "unlocked_at": un_at,
            "unlock_source": un_src,
            "is_manual": is_un && un_src == "Manual",
            "hidden": raw.get("hidden").and_then(|v| v.as_bool()).unwrap_or(false)
        }));
    }

    let plat_unlocked = total_raw > 0 && unlocked_reg == total_raw;
    let plat_obj = if total_raw > 0 {
        *total_counts.entry("platinum").or_insert(0) += 1;
        total_pts += 300;
        if plat_unlocked {
            *earned_counts.entry("platinum").or_insert(0) += 1;
            earned_pts += 300;
        }
        json!({"name": "Platinum Trophy", "grade": "platinum", "unlocked": plat_unlocked, "points": 300})
    } else {
        Value::Null
    };

    let percent = if total_raw > 0 { ((unlocked_reg as f64 / total_raw as f64) * 100.0).round() as i64 } else { 0 };
    json!({
        "ok": true,
        "synced": cache.is_some(),
        "appid": appid,
        "source": cache.as_ref().and_then(|c| c.get("source")).and_then(|v| v.as_str()).unwrap_or(""),
        "synced_at": cache.as_ref().and_then(|c| c.get("synced_at")).and_then(|v| v.as_f64()).unwrap_or(0.0),
        "emulator_label": emu.get("emulator_label").and_then(|v| v.as_str()).unwrap_or("Standalone DRM-Free"),
        "local_sources": local_sources,
        "total": total_raw,
        "unlocked": unlocked_reg,
        "regular_total": total_raw,
        "regular_unlocked": unlocked_reg,
        "percent": percent,
        "earned_points": earned_pts,
        "total_points": total_pts,
        "earned_counts": earned_counts,
        "total_counts": total_counts,
        "platinum": plat_obj,
        "items": items_out,
        "custom": custom_arr
    })
}

pub fn link_progress_file(paths: &AppPaths, game_id: &str, file_path: &str) -> Value {
    let mut data = load_manual(paths, game_id);
    if !data.get("linked_files").map(|v| v.is_array()).unwrap_or(false) {
        data["linked_files"] = Value::Array(Vec::new());
    }
    if let Some(arr) = data.get_mut("linked_files").and_then(|v| v.as_array_mut()) {
        if !arr.iter().any(|x| x.as_str() == Some(file_path)) {
            arr.push(Value::String(file_path.to_string()));
        }
    }
    save_manual(paths, game_id, &data);
    json!({"ok": true, "linked_files": data["linked_files"]})
}

pub fn toggle_manual_achievement(paths: &AppPaths, game_id: &str, ach_id: &str, currently_unlocked: bool) -> Value {
    let mut data = load_manual(paths, game_id);
    if !data.get("unlocked").map(|v| v.is_object()).unwrap_or(false) {
        data["unlocked"] = json!({});
    }
    if let Some(m) = data.get_mut("unlocked").and_then(|v| v.as_object_mut()) {
        m.insert(ach_id.into(), json!({"unlocked": !currently_unlocked, "unlocked_at": if !currently_unlocked { now_unix() as i64 } else { 0 }}));
    }
    save_manual(paths, game_id, &data);
    json!({"ok": true, "unlocked": !currently_unlocked})
}

pub fn add_custom_goal(paths: &AppPaths, game_id: &str, name: &str, desc: &str, grade: &str) -> Value {
    let mut data = load_manual(paths, game_id);
    if !data.get("custom").map(|v| v.is_array()).unwrap_or(false) { data["custom"] = json!([]); }
    let g = match grade { "gold" | "silver" | "bronze" => grade, _ => "bronze" };
    let item = json!({
        "id": &Uuid::new_v4().simple().to_string()[..8],
        "name": name.trim(),
        "description": desc.trim(),
        "grade": g,
        "points": trophy_points(g),
        "unlocked": false,
        "is_custom": true
    });
    if let Some(arr) = data.get_mut("custom").and_then(|v| v.as_array_mut()) { arr.push(item.clone()); }
    save_manual(paths, game_id, &data);
    json!({"ok": true, "item": item})
}

pub fn toggle_custom_goal(paths: &AppPaths, game_id: &str, goal_id: &str) -> Value {
    let mut data = load_manual(paths, game_id);
    let mut next = false;
    if let Some(arr) = data.get_mut("custom").and_then(|v| v.as_array_mut()) {
        for x in arr.iter_mut() {
            if x.get("id").and_then(|v| v.as_str()) == Some(goal_id) {
                next = !x.get("unlocked").and_then(|v| v.as_bool()).unwrap_or(false);
                x["unlocked"] = json!(next);
            }
        }
    }
    save_manual(paths, game_id, &data);
    json!({"ok": true, "unlocked": next})
}

pub fn delete_custom_goal(paths: &AppPaths, game_id: &str, goal_id: &str) -> Value {
    let mut data = load_manual(paths, game_id);
    if let Some(arr) = data.get_mut("custom").and_then(|v| v.as_array_mut()) {
        arr.retain(|x| x.get("id").and_then(|v| v.as_str()) != Some(goal_id));
    }
    save_manual(paths, game_id, &data);
    json!({"ok": true})
}

pub fn import_trophy_json(paths: &AppPaths, game: &Value, src_path: &str) -> Value {
    let gid = game.get("id").and_then(|v| v.as_str()).unwrap_or("");
    let txt = match fs::read_to_string(src_path) { Ok(t) => t, Err(e) => return json!({"ok": false, "error": e.to_string()}) };
    let v: Value = match serde_json::from_str(&txt) { Ok(v) => v, Err(e) => return json!({"ok": false, "error": e.to_string()}) };
    let list = if let Some(arr) = v.as_array() { arr.clone() } else if let Some(arr) = v.get("items").and_then(|x| x.as_array()) { arr.clone() } else { Vec::new() };
    let items: Vec<Value> = list.into_iter().map(|it| {
        let an = it.get("api_name").or_else(|| it.get("name")).and_then(|x| x.as_str()).unwrap_or("Trophy");
        json!({
            "id": norm_key(an),
            "api_name": an,
            "name": it.get("displayName").or_else(|| it.get("name")).and_then(|x| x.as_str()).unwrap_or(an),
            "description": it.get("description").and_then(|x| x.as_str()).unwrap_or(""),
            "icon": it.get("icon").and_then(|x| x.as_str()).unwrap_or(""),
            "icon_gray": it.get("icon_gray").and_then(|x| x.as_str()).unwrap_or(""),
            "global_percent": it.get("global_percent").cloned().unwrap_or(Value::Null),
            "hidden": false
        })
    }).collect();
    let payload = json!({"appid": game.get("steam_appid").and_then(|v| v.as_str()).unwrap_or(""), "source": "Imported JSON", "synced_at": now_unix(), "items": items});
    let _ = fs::write(cache_path(paths, gid, ""), serde_json::to_vec_pretty(&payload).unwrap_or_default());
    json!({"ok": true, "count": items.len()})
}

use rayon::prelude::*;
use std::sync::Mutex;
use std::time::Instant;

static TROPHY_PROFILE_CACHE: Lazy<Mutex<Option<(Instant, Value)>>> = Lazy::new(|| Mutex::new(None));

pub fn invalidate_trophy_profile_cache() {
    if let Ok(mut c) = TROPHY_PROFILE_CACHE.lock() {
        *c = None;
    }
}

pub fn get_trophy_profile(paths: &AppPaths, games: &[Value], media_url: impl Fn(&str) -> String + Sync) -> Value {
    if let Ok(c) = TROPHY_PROFILE_CACHE.lock() {
        if let Some((ts, val)) = c.as_ref() {
            if ts.elapsed().as_secs() < 15 {
                return val.clone();
            }
        }
    }
    struct GameTrophyRow {
        u: i64,
        t: i64,
        pts: i64,
        earned: [i64; 4],
        possible: [i64; 4],
        sort_key: (bool, i64, i64),
        entry: Value,
        recent: Vec<Value>,
    }

    let rows: Vec<GameTrophyRow> = games
        .par_iter()
        .filter_map(|g| {
            let res = get_game_achievements(paths, g);
            let t = res.get("total").and_then(|v| v.as_i64()).unwrap_or(0);
            if t == 0 {
                return None;
            }
            let u = res.get("unlocked").and_then(|v| v.as_i64()).unwrap_or(0);
            let pts = res.get("earned_points").and_then(|v| v.as_i64()).unwrap_or(0);
            let pct = res.get("percent").and_then(|v| v.as_i64()).unwrap_or(0);
            let ec = res.get("earned_counts").and_then(|v| v.as_object());
            let tc = res.get("total_counts").and_then(|v| v.as_object());
            let get_c = |m: Option<&serde_json::Map<String, Value>>, k: &str| {
                m.and_then(|x| x.get(k)).and_then(|v| v.as_i64()).unwrap_or(0)
            };
            let earned = [get_c(ec, "platinum"), get_c(ec, "gold"), get_c(ec, "silver"), get_c(ec, "bronze")];
            let possible = [get_c(tc, "platinum"), get_c(tc, "gold"), get_c(tc, "silver"), get_c(tc, "bronze")];
            let plat_earned = res.pointer("/platinum/unlocked").and_then(|v| v.as_bool()).unwrap_or(false);
            let gid = g.get("id").and_then(|v| v.as_str()).unwrap_or("");
            let gtitle = g.get("title").and_then(|v| v.as_str()).unwrap_or("");

            let mut recent = Vec::new();
            if plat_earned {
                let pat = res.pointer("/platinum/unlocked_at").and_then(|v| v.as_i64()).unwrap_or(0);
                if pat > 0 {
                    recent.push(json!({
                        "game_id": gid, "game_title": gtitle,
                        "name": "Platinum Trophy", "grade": "platinum",
                        "points": 300, "unlocked_at": pat, "icon": ""
                    }));
                }
            }
            for arr_key in ["items", "custom"] {
                if let Some(arr) = res.get(arr_key).and_then(|v| v.as_array()) {
                    for it in arr {
                        let is_u = it.get("unlocked").and_then(|v| v.as_bool()).unwrap_or(false);
                        let uat = it.get("unlocked_at").and_then(|v| v.as_i64()).unwrap_or(0);
                        if is_u && uat > 0 {
                            recent.push(json!({
                                "game_id": gid, "game_title": gtitle,
                                "name": it.get("name").and_then(|v| v.as_str()).unwrap_or(""),
                                "grade": it.get("grade").and_then(|v| v.as_str()).unwrap_or("bronze"),
                                "points": it.get("points").and_then(|v| v.as_i64()).unwrap_or(15),
                                "unlocked_at": uat,
                                "icon": it.get("icon").and_then(|v| v.as_str()).unwrap_or("")
                            }));
                        }
                    }
                }
            }

            let entry = json!({
                "id": gid,
                "title": gtitle,
                "cover_url": media_url(g.get("cover_path").and_then(|v| v.as_str()).unwrap_or("")),
                "synced": res.get("synced").and_then(|v| v.as_bool()).unwrap_or(false),
                "appid": res.get("appid").and_then(|v| v.as_str()).unwrap_or(""),
                "emulator_label": res.get("emulator_label").and_then(|v| v.as_str()).unwrap_or(""),
                "percent": pct,
                "unlocked": u,
                "total": t,
                "earned_counts": {"platinum": earned[0], "gold": earned[1], "silver": earned[2], "bronze": earned[3]},
                "total_counts": {"platinum": possible[0], "gold": possible[1], "silver": possible[2], "bronze": possible[3]},
                "platinum_earned": plat_earned,
                "earned_points": pts
            });
            Some(GameTrophyRow { u, t, pts, earned, possible, sort_key: (plat_earned, pct, u), entry, recent })
        })
        .collect();

    let mut e_tot = [0i64; 4];
    let mut p_tot = [0i64; 4];
    let mut total_pts = 0i64;
    let mut tot_earned = 0i64;
    let mut tot_possible = 0i64;
    let mut sorted_rows = rows;
    sorted_rows.sort_by(|a, b| b.sort_key.cmp(&a.sort_key));

    let mut out_games = Vec::with_capacity(sorted_rows.len());
    let mut all_recent = Vec::new();
    for r in sorted_rows {
        tot_earned += r.u;
        tot_possible += r.t;
        total_pts += r.pts;
        for i in 0..4 {
            e_tot[i] += r.earned[i];
            p_tot[i] += r.possible[i];
        }
        out_games.push(r.entry);
        all_recent.extend(r.recent);
    }
    all_recent.sort_by(|a, b| b["unlocked_at"].as_i64().unwrap_or(0).cmp(&a["unlocked_at"].as_i64().unwrap_or(0)));
    all_recent.truncate(24);

    let pct = if tot_possible > 0 { ((tot_earned as f64 / tot_possible as f64) * 100.0).round() as i64 } else { 0 };
    let val = json!({
        "level": compute_trophy_level(total_pts),
        "earned_counts": {"platinum": e_tot[0], "gold": e_tot[1], "silver": e_tot[2], "bronze": e_tot[3]},
        "total_counts": {"platinum": p_tot[0], "gold": p_tot[1], "silver": p_tot[2], "bronze": p_tot[3]},
        "total_earned": tot_earned,
        "total_possible": tot_possible,
        "total_games_with_trophies": out_games.len(),
        "completion_pct": pct,
        "games": out_games,
        "recent": all_recent
    });
    if let Ok(mut c) = TROPHY_PROFILE_CACHE.lock() {
        *c = Some((Instant::now(), val.clone()));
    }
    val
}
