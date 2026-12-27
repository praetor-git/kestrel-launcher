//! Keyless game catalog search for Tier List Maker (franchises/series + genre & release year).
//! Combines Steam Store Search (games only) and GOG Catalog v1 (exact genre + release year).

use once_cell::sync::Lazy;
use regex::Regex;
use reqwest::blocking::Client;
use serde_json::{json, Value};
use std::collections::HashSet;
use std::time::Duration;

const UA: &str = "KestrelLauncher/1.2 (+https://github.com/praetor-git/kestrel-launcher)";

pub fn build_http_client(ua: &str, timeout_secs: u64, pool_idle: usize) -> Option<Client> {
    let mut b = Client::builder()
        .user_agent(ua)
        .timeout(Duration::from_secs(timeout_secs))
        .pool_max_idle_per_host(pool_idle);
    if let Some(proxy_url) = detect_windows_proxy() {
        if let Ok(p) = reqwest::Proxy::all(&proxy_url) {
            b = b.proxy(p);
        }
    }
    b.build().ok()
}

fn detect_windows_proxy() -> Option<String> {
    if std::env::var("HTTPS_PROXY").ok().filter(|s| !s.trim().is_empty()).is_some()
        || std::env::var("HTTP_PROXY").ok().filter(|s| !s.trim().is_empty()).is_some()
    {
        return None; // reqwest already honors env vars
    }
    #[cfg(target_os = "windows")]
    {
        use winreg::enums::HKEY_CURRENT_USER;
        use winreg::RegKey;
        let hkcu = RegKey::predef(HKEY_CURRENT_USER);
        if let Ok(key) = hkcu.open_subkey(r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") {
            let enabled: u32 = key.get_value("ProxyEnable").unwrap_or(0);
            if enabled == 1 {
                if let Ok(raw) = key.get_value::<String, _>("ProxyServer") {
                    let s = raw.trim();
                    if !s.is_empty() {
                        // Support both "127.0.0.1:10808" and "http=127.0.0.1:10808;https=127.0.0.1:10808"
                        let addr = if s.contains('=') {
                            s.split(';')
                                .find_map(|part| part.trim().strip_prefix("https=").or_else(|| part.trim().strip_prefix("http=")))
                                .unwrap_or(s)
                                .trim()
                        } else {
                            s
                        };
                        if addr.contains("://") {
                            return Some(addr.to_string());
                        }
                        return Some(format!("http://{}", addr));
                    }
                }
            }
        }
    }
    None
}

static HTTP_CLIENT: Lazy<Option<Client>> = Lazy::new(|| build_http_client(UA, 10, 4));

static RE_YEAR: Lazy<Regex> = Lazy::new(|| Regex::new(r"\b(19[89]\d|20[0-3]\d)\b").unwrap());
static RE_APPID: Lazy<Regex> = Lazy::new(|| Regex::new(r"/apps/(\d+)/").unwrap());
static RE_NORM: Lazy<Regex> = Lazy::new(|| Regex::new(r"[^a-z0-9]+").unwrap());

const NOISE_WORDS: &[&str] = &[
    "soundtrack", " ost", "demo", "playtest", "prologue", "artbook",
    "dlc", "season pass", "expansion pass", "upgrade pack", "bundle",
    "wallpaper", "beta", "server tool", "benchmark", "sdk",
];

// (keywords, gog_slug, steam_tag_id)
const GENRE_MAP: &[(&[&str], &str, Option<&str>)] = &[
    (&["racing", "race", "rally", "kart", "driving", "motorsport"], "racing", Some("699")),
    (&["action"], "action", Some("19")),
    (&["adventure"], "adventure", Some("21")),
    (&["rpg", "role playing", "role-playing", "jrpg", "arpg"], "rpg", Some("122")),
    (&["shooter", "fps", "tps"], "shooter", Some("1774")),
    (&["horror", "survival horror"], "action", Some("1667")),
    (&["simulation", "simulator", "sim"], "simulation", Some("599")),
    (&["sports", "sport", "football", "soccer", "basketball"], "sports", Some("701")),
    (&["strategy", "rts", "tbs", "tactics", "4x"], "strategy", Some("9")),
    (&["platformer", "platform"], "action", Some("1625")),
    (&["fighting", "fighter"], "action", Some("1743")),
    (&["souls", "soulslike"], "rpg", Some("29482")),
    (&["roguelike", "roguelite"], "action", Some("1716")),
    (&["metroidvania"], "action", Some("1628")),
    (&["stealth"], "action", Some("1687")),
    (&["survival"], "adventure", Some("1662")),
    (&["puzzle"], "adventure", Some("1664")),
    (&["indie"], "adventure", Some("492")),
];

fn client() -> Option<&'static Client> {
    HTTP_CLIENT.as_ref()
}

fn norm_title(s: &str) -> String {
    let low = s.to_lowercase();
    RE_NORM.replace_all(&low, " ").split_whitespace().collect::<Vec<_>>().join(" ")
}

fn decode_html(s: &str) -> String {
    s.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", "\"")
        .replace("&#39;", "'")
        .replace("&trade;", "™")
        .replace("&reg;", "®")
}

fn is_noise(title: &str) -> bool {
    let low = title.to_lowercase();
    NOISE_WORDS.iter().any(|w| low.contains(w))
}

fn parse_query(raw: &str, genre_override: &str, year_override: &str) -> (String, String, String, Option<String>) {
    let mut text = raw.trim().to_string();
    let mut year = year_override.trim().to_string();
    if year.is_empty() {
        if let Some(m) = RE_YEAR.find(&text) {
            year = m.as_str().to_string();
            text = RE_YEAR.replace(&text, " ").to_string();
        }
    }
    let clean_low = text.to_lowercase();
    let mut gog_genre = genre_override.trim().to_lowercase();
    let mut steam_tag: Option<String> = None;

    if !gog_genre.is_empty() {
        for &(kws, gslug, stag) in GENRE_MAP {
            if gslug == gog_genre || kws.iter().any(|k| *k == gog_genre) {
                gog_genre = gslug.to_string();
                steam_tag = stag.map(String::from);
                break;
            }
        }
    }

    let mut is_pure_genre_query = false;
    if steam_tag.is_none() {
        let trimmed = clean_low.trim();
        for &(kws, gslug, stag) in GENRE_MAP {
            if kws.iter().any(|k| *k == trimmed) {
                if gog_genre.is_empty() {
                    gog_genre = gslug.to_string();
                }
                steam_tag = stag.map(String::from);
                is_pure_genre_query = true;
                break;
            }
        }
    }

    let search_term = if is_pure_genre_query {
        String::new()
    } else {
        text.split_whitespace().collect::<Vec<_>>().join(" ")
    };
    (search_term, gog_genre, year, steam_tag)
}

fn fetch_gog(gog_genre: &str, term: &str, year: &str, limit: usize) -> Vec<Value> {
    let c = match client() { Some(c) => c, None => return Vec::new() };
    let mut params = vec![
        format!("limit={}", limit.min(40)),
        "productType=in:game".to_string(),
        "order=desc:bestselling".to_string(),
    ];
    if !gog_genre.is_empty() {
        params.push(format!("genres=in:{}", urlencoding::encode(gog_genre)));
    }
    if !term.is_empty() {
        params.push(format!("query={}", urlencoding::encode(term)));
    }
    if !year.is_empty() && year.len() == 4 && year.chars().all(|ch| ch.is_ascii_digit()) {
        params.push(format!("releaseDate=between:{}-01-01,{}-12-31", year, year));
    }
    let url = format!("https://catalog.gog.com/v1/catalog?{}", params.join("&"));
    let mut out = Vec::new();
    let body = match c.get(&url).send().and_then(|r| r.text()) {
        Ok(t) => t,
        Err(_) => return out,
    };
    if let Ok(js) = serde_json::from_str::<Value>(&body) {
        if let Some(prods) = js.get("products").and_then(|v| v.as_array()) {
            for p in prods {
                let title = p.get("title").and_then(|v| v.as_str()).unwrap_or("").trim();
                if title.is_empty() || is_noise(title) {
                    continue;
                }
                let cov = p.get("coverVertical")
                    .or_else(|| p.get("coverHorizontal"))
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                if cov.is_empty() {
                    continue;
                }
                let fb = p.get("coverHorizontal").and_then(|v| v.as_str()).unwrap_or("");
                let rd = p.get("releaseDate").and_then(|v| v.as_str()).unwrap_or("");
                let ry = RE_YEAR.find(rd).map(|m| m.as_str()).unwrap_or("");
                let id = p.get("id").map(|v| v.to_string().trim_matches('"').to_string()).unwrap_or_default();
                out.push(json!({
                    "id": format!("gog:{}", id),
                    "title": title,
                    "year": ry,
                    "source": "GOG",
                    "image_url": cov,
                    "fallback_url": fb
                }));
            }
        }
    }
    out
}

fn fetch_steam_search(term: &str, steam_tag: Option<&str>, count: usize) -> Vec<Value> {
    let c = match client() { Some(c) => c, None => return Vec::new() };
    let mut url = format!(
        "https://store.steampowered.com/search/results/?category1=998&count={}&os=win&json=1",
        count.min(40)
    );
    if !term.is_empty() {
        url.push_str(&format!("&term={}", urlencoding::encode(term)));
    }
    if let Some(tag) = steam_tag {
        url.push_str(&format!("&tags={}", urlencoding::encode(tag)));
    }
    let mut out = Vec::new();
    if let Ok(resp) = c.get(&url).send() {
        if let Ok(js) = resp.json::<Value>() {
            if let Some(items) = js.get("items").and_then(|v| v.as_array()) {
                for it in items {
                    let raw_name = it.get("name").and_then(|v| v.as_str()).unwrap_or("").trim();
                    let title = decode_html(raw_name);
                    if title.is_empty() || is_noise(&title) {
                        continue;
                    }
                    let logo = it.get("logo").and_then(|v| v.as_str()).unwrap_or("");
                    let appid = match RE_APPID.captures(logo).and_then(|c| c.get(1)) {
                        Some(m) => m.as_str().to_string(),
                        None => continue, // skip bundles without a single appid
                    };
                    let cover = format!("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/library_600x900.jpg", appid);
                    let fallback = format!("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/header.jpg", appid);
                    out.push(json!({
                        "id": format!("steam:{}", appid),
                        "title": title,
                        "year": "",
                        "source": "Steam",
                        "image_url": cover,
                        "fallback_url": fallback
                    }));
                }
            }
        }
    }
    out
}

pub fn search_ranking_catalog(query: &str, genre: &str, year: &str) -> Value {
    let (term, gog_genre, parsed_year, steam_tag) = parse_query(query, genre, year);
    if term.is_empty() && gog_genre.is_empty() && parsed_year.is_empty() {
        return json!({"ok": false, "error": "Enter a game series, genre, or year (e.g. 'resident evil' or 'racing 2022').", "items": []});
    }

    let mut combined = Vec::new();
    let mut seen: HashSet<String> = HashSet::new();
    let mut push_unique = |item: Value| {
        let title = item.get("title").and_then(|v| v.as_str()).unwrap_or("");
        let key = norm_title(title);
        if key.is_empty() || !seen.insert(key) {
            return;
        }
        combined.push(item);
    };

    let has_year = !parsed_year.is_empty();
    let has_genre = !gog_genre.is_empty() || steam_tag.is_some();

    if has_year && has_genre {
        // Exact year + genre from GOG Catalog v1 (reliable releaseDate filter + vertical covers)
        let gog_items = fetch_gog(&gog_genre, &term, &parsed_year, 36);
        let need_steam = gog_items.is_empty();
        for it in gog_items {
            push_unique(it);
        }
        // Only fall back to Steam if GOG returned zero matches (Steam lacks a year filter)
        if need_steam {
            let st_term = if term.is_empty() { String::new() } else { format!("{} {}", term, parsed_year) };
            for it in fetch_steam_search(&st_term, steam_tag.as_deref(), 20) {
                push_unique(it);
            }
        }
    } else if !term.is_empty() {
        // Series / franchise search: Steam gives huge complete franchises (e.g. 25 Resident Evil games!)
        for it in fetch_steam_search(&term, steam_tag.as_deref(), 32) {
            push_unique(it);
        }
        // Add classic/missing entries from GOG
        for it in fetch_gog(&gog_genre, &term, &parsed_year, 16) {
            push_unique(it);
        }
    } else {
        // Pure genre or year browsing
        for it in fetch_gog(&gog_genre, "", &parsed_year, 24) {
            push_unique(it);
        }
        if !has_year {
            for it in fetch_steam_search("", steam_tag.as_deref(), 24) {
                push_unique(it);
            }
        }
    }

    combined.truncate(40);
    json!({
        "ok": true,
        "parsed": {
            "term": term,
            "genre": gog_genre,
            "year": parsed_year
        },
        "count": combined.len(),
        "items": combined
    })
}
