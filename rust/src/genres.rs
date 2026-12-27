//! Online game genre fetcher via Steam Store API + genre normalization.

use reqwest::blocking::Client;
use serde_json::{json, Value};
use std::time::Duration;

fn normalize_genre(raw: &str) -> String {
    let l = raw.trim().to_lowercase();
    if l.contains("role-playing") || l == "rpg" || l == "jrpg" || l == "arpg" {
        "RPG".to_string()
    } else if l.contains("first-person shooter") || l == "fps" || l.contains("shooter") {
        "Shooter".to_string()
    } else if l.contains("sci-fi") || l.contains("science fiction") {
        "Sci-Fi".to_string()
    } else if l.contains("action") {
        "Action".to_string()
    } else if l.contains("adventure") {
        "Adventure".to_string()
    } else if l.contains("indie") {
        "Indie".to_string()
    } else if l.contains("strategy") {
        "Strategy".to_string()
    } else if l.contains("simulation") || l == "sim" {
        "Simulation".to_string()
    } else if l.contains("racing") {
        "Racing".to_string()
    } else if l.contains("sports") {
        "Sports".to_string()
    } else if l.contains("horror") {
        "Horror".to_string()
    } else if l.contains("puzzle") {
        "Puzzle".to_string()
    } else if l.contains("platform") {
        "Platformer".to_string()
    } else if l.contains("fighting") {
        "Fighting".to_string()
    } else {
        raw.trim().to_string()
    }
}

pub fn fetch_game_genres(title: &str, steam_appid: &str) -> Value {
    let client = match Client::builder()
        .user_agent("KestrelLauncher/1.0")
        .timeout(Duration::from_secs(10))
        .build()
    {
        Ok(c) => c,
        Err(e) => return json!({"ok": false, "error": e.to_string(), "genres": []}),
    };

    let mut appid = steam_appid.trim().to_string();
    if appid.is_empty() && !title.trim().is_empty() {
        let search_url = format!(
            "https://store.steampowered.com/api/storesearch/?term={}&l=english&cc=US",
            urlencoding::encode(title)
        );
        if let Ok(r) = client.get(&search_url).send() {
            if let Ok(js) = r.json::<Value>() {
                if let Some(id) = js.pointer("/items/0/id").and_then(|v| v.as_i64()) {
                    appid = id.to_string();
                }
            }
        }
    }

    if appid.is_empty() {
        return json!({"ok": false, "error": "Could not find Steam AppID for genre lookup.", "genres": []});
    }

    let url = format!("https://store.steampowered.com/api/appdetails?appids={}&l=english", appid);
    let js: Value = match client.get(&url).send().and_then(|r| r.json()) {
        Ok(v) => v,
        Err(e) => return json!({"ok": false, "error": e.to_string(), "genres": []}),
    };

    let data = match js.pointer(&format!("/{}/data", appid)) {
        Some(d) => d,
        None => return json!({"ok": false, "error": "No Steam store data found.", "genres": []}),
    };

    let mut genres: Vec<String> = Vec::new();
    if let Some(arr) = data.get("genres").and_then(|v| v.as_array()) {
        for item in arr {
            if let Some(desc) = item.get("description").and_then(|v| v.as_str()) {
                let norm = normalize_genre(desc);
                if !norm.is_empty() && !genres.contains(&norm) {
                    genres.push(norm);
                }
            }
        }
    }

    let developer = data
        .pointer("/developers/0")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_string();
    let release_year = data
        .pointer("/release_date/date")
        .and_then(|v| v.as_str())
        .and_then(|s| s.split_whitespace().last())
        .filter(|y| y.len() == 4 && y.chars().all(|c| c.is_ascii_digit()))
        .unwrap_or("")
        .to_string();
    let description = data
        .get("short_description")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_string();

    json!({
        "ok": true,
        "appid": appid,
        "genres": genres,
        "developer": developer,
        "release_year": release_year,
        "description": description
    })
}
