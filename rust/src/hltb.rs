//! HowLongToBeat / completion-time helper (honest browser link + local cache; no anti-bot bypass).

use once_cell::sync::Lazy;
use regex::Regex;
use serde_json::{json, Value};
use std::fs;
use std::path::Path;

use crate::storage::AppPaths;

static RE_NORM: Lazy<Regex> = Lazy::new(|| Regex::new(r"[^a-z0-9]+").unwrap());

fn norm_key(title: &str) -> String {
    let low = title.to_lowercase();
    RE_NORM
        .replace_all(&low, " ")
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
}

pub fn hltb_search_url(title: &str) -> String {
    format!("https://howlongtobeat.com/?q={}", urlencoding::encode(title.trim()))
}

fn read_cache(path: &Path) -> Value {
    if !path.is_file() {
        return json!({});
    }
    fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .filter(|v: &Value| v.is_object())
        .unwrap_or_else(|| json!({}))
}

pub fn fetch_hltb_estimate(paths: &AppPaths, title: &str, force_refresh: bool) -> Value {
    let clean = title.trim();
    if clean.is_empty() {
        return json!({"ok": false, "error": "Empty game title."});
    }
    let url = hltb_search_url(clean);
    if !force_refresh {
        let cache = read_cache(&paths.data_dir.join("hltb_cache.json"));
        if let Some(entry) = cache.get(&norm_key(clean)) {
            if entry.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
                let mut e = entry.clone();
                if let Some(obj) = e.as_object_mut() {
                    obj.insert("search_url".into(), json!(url));
                }
                return e;
            }
        }
    }
    json!({
        "ok": false,
        "blocked_by_site": true,
        "search_url": url,
        "error": "HowLongToBeat protects automated requests with a browser check. Use 'Search on HLTB' to check it in your browser, then save the hours manually."
    })
}
