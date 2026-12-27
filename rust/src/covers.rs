//! Multi-source cover art & hero fetcher (Steam + appdetails fallback, Epic GraphQL, GOG, SteamGridDB, Wikipedia).

use once_cell::sync::Lazy;
use regex::Regex;
use reqwest::blocking::Client;
use serde_json::{json, Value};
use std::collections::HashSet;
use std::fs;
use std::path::Path;
use std::time::Duration;

use crate::storage::AppPaths;

const UA: &str = "KestrelLauncher/1.2 (+https://github.com/praetor-git/kestrel-launcher)";

static HTTP_CLIENT: Lazy<Option<Client>> = Lazy::new(|| {
    crate::ranking_search::build_http_client(UA, 10, 6)
});
static RE_NORM_MATCH: Lazy<Regex> = Lazy::new(|| Regex::new(r"[^a-z0-9\u{0600}-\u{06ff}]+").unwrap());

fn client() -> Option<&'static Client> {
    HTTP_CLIENT.as_ref()
}

fn norm_match(s: &str) -> String {
    let low = s.to_lowercase();
    let cleaned = RE_NORM_MATCH.replace_all(&low, " ");
    cleaned.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn title_match_score(query: &str, candidate: &str) -> f64 {
    let qn = norm_match(query);
    let cn = norm_match(candidate);
    if qn.is_empty() || cn.is_empty() { return 0.0; }
    if qn == cn { return 1.0; }
    let qtoks: HashSet<&str> = qn.split_whitespace().collect();
    let ctoks: HashSet<&str> = cn.split_whitespace().collect();
    let inter = qtoks.intersection(&ctoks).count() as f64;
    let union = qtoks.union(&ctoks).count().max(1) as f64;
    let cov = inter / qtoks.len().max(1) as f64;
    let jacc = inter / union;
    let noise = ["soundtrack", "ost", "demo", "dlc", "pack", "upgrade", "wallpaper", "artbook", "mixtape"];
    let q_has_noise = noise.iter().any(|w| qtoks.contains(w));
    let c_has_noise = noise.iter().any(|w| ctoks.contains(w));
    let penalty = if c_has_noise && !q_has_noise { 0.28 } else { 0.0 };
    (cov * 0.6 + jacc * 0.4 - penalty).max(0.0)
}

pub fn extract_accent_color(img_path: &Path) -> String {
    let img = match image::open(img_path) {
        Ok(i) => i.thumbnail(48, 48).to_rgb8(),
        Err(_) => return "#58a6ff".to_string(),
    };
    let mut best_sat = -1.0f32;
    let mut best = (88u8, 166u8, 255u8);
    for px in img.pixels() {
        let (r, g, b) = (px[0] as f32 / 255.0, px[1] as f32 / 255.0, px[2] as f32 / 255.0);
        let maxc = r.max(g).max(b);
        let minc = r.min(g).min(b);
        let l = (maxc + minc) * 0.5;
        if l < 0.22 || l > 0.82 { continue; }
        let d = maxc - minc;
        let sat = if d > 0.0 { d / (1.0 - (2.0 * l - 1.0).abs()).max(0.001) } else { 0.0 };
        if sat > best_sat {
            best_sat = sat;
            best = (px[0], px[1], px[2]);
        }
    }
    format!("#{:02x}{:02x}{:02x}", best.0, best.1, best.2)
}

fn download_to(url: &str, dest: &Path) -> bool {
    let c = match client() { Some(c) => c, None => return false };
    let resp = match c.get(url).send() {
        Ok(r) if r.status().is_success() => r,
        _ => return false,
    };
    if let Some(ct) = resp.headers().get("content-type").and_then(|v| v.to_str().ok()) {
        if ct.to_lowercase().contains("text/html") {
            return false;
        }
    }
    let bytes = match resp.bytes() {
        Ok(b) if b.len() > 2048 => b,
        _ => return false,
    };
    if image::load_from_memory(&bytes).is_err() {
        return false;
    }
    if let Some(par) = dest.parent() {
        let _ = fs::create_dir_all(par);
    }
    fs::write(dest, &bytes).is_ok()
}

fn steam_appdetails_images(appid: &str) -> (String, String) {
    if !appid.chars().all(|c| c.is_ascii_digit()) || appid.is_empty() {
        return (String::new(), String::new());
    }
    let c = match client() { Some(c) => c, None => return (String::new(), String::new()) };
    let url = format!("https://store.steampowered.com/api/appdetails?appids={}&l=english&cc=US", appid);
    if let Ok(r) = c.get(&url).send() {
        if let Ok(js) = r.json::<Value>() {
            if js.pointer(&format!("/{}/success", appid)).and_then(|v| v.as_bool()).unwrap_or(false) {
                if let Some(data) = js.pointer(&format!("/{}/data", appid)) {
                    let hdr = data.get("header_image").and_then(|v| v.as_str()).unwrap_or("").to_string();
                    let hero = data.get("background_raw")
                        .or_else(|| data.get("background"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string();
                    return (hdr, hero);
                }
            }
        }
    }
    (String::new(), String::new())
}

fn search_steam(query: &str, limit: usize) -> Vec<Value> {
    let mut results = Vec::new();
    let c = match client() { Some(c) => c, None => return results };
    let url = format!("https://store.steampowered.com/api/storesearch/?term={}&l=english&cc=US", urlencoding::encode(query));
    if let Ok(r) = c.get(&url).send() {
        if let Ok(js) = r.json::<Value>() {
            if let Some(items) = js.get("items").and_then(|v| v.as_array()) {
                for it in items.iter().take(limit) {
                    if let Some(id) = it.get("id").and_then(|v| v.as_i64()) {
                        let name = it.get("name").and_then(|v| v.as_str()).unwrap_or(query);
                        results.push(json!({
                            "source": "Steam",
                            "id": id.to_string(),
                            "name": name,
                            "cover_url": format!("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/library_600x900_2x.jpg", id),
                            "cover_fallback": format!("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/library_600x900.jpg", id),
                            "header_url": format!("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/header.jpg", id),
                            "hero_url": format!("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/library_hero.jpg", id),
                            "logo_url": format!("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/logo.png", id)
                        }));
                    }
                }
            }
        }
    }
    results
}

fn search_epic(query: &str, limit: usize) -> Vec<Value> {
    let mut results = Vec::new();
    let c = match client() { Some(c) => c, None => return results };
    let body = json!({
        "query": "query($q: String!, $c: Int!) { Catalog { searchStore(allowCountries: \"US\", category: \"games/edition/base\", count: $c, keywords: $q) { elements { id title keyImages { type url } } } } }",
        "variables": { "q": query, "c": limit }
    });
    if let Ok(r) = c.post("https://store.epicgames.com/graphql").json(&body).send() {
        if let Ok(js) = r.json::<Value>() {
            if let Some(elems) = js.pointer("/data/Catalog/searchStore/elements").and_then(|v| v.as_array()) {
                for el in elems {
                    let mut tall = String::new();
                    let mut offer_tall = String::new();
                    let mut wide = String::new();
                    if let Some(imgs) = el.get("keyImages").and_then(|v| v.as_array()) {
                        for im in imgs {
                            let t = im.get("type").and_then(|v| v.as_str()).unwrap_or("");
                            let u = im.get("url").and_then(|v| v.as_str()).unwrap_or("");
                            if u.is_empty() { continue; }
                            match t {
                                "DieselStoreFrontTall" => tall = u.to_string(),
                                "OfferImageTall" => offer_tall = u.to_string(),
                                "DieselStoreFrontWide" | "OfferImageWide" if wide.is_empty() => wide = u.to_string(),
                                _ => {}
                            }
                        }
                    }
                    let cov = if !tall.is_empty() { tall } else if !offer_tall.is_empty() { offer_tall.clone() } else { wide.clone() };
                    if cov.is_empty() { continue; }
                    results.push(json!({
                        "source": "Epic",
                        "id": el.get("id").and_then(|v| v.as_str()).unwrap_or(""),
                        "name": el.get("title").and_then(|v| v.as_str()).unwrap_or(query),
                        "cover_url": cov,
                        "cover_fallback": if !offer_tall.is_empty() { offer_tall } else { wide.clone() },
                        "header_url": wide,
                        "hero_url": wide,
                        "logo_url": ""
                    }));
                }
            }
        }
    }
    results
}

fn search_gog(query: &str, limit: usize) -> Vec<Value> {
    let mut results = Vec::new();
    let c = match client() { Some(c) => c, None => return results };
    let url = format!("https://embed.gog.com/games/ajax/filtered?mediaType=game&search={}", urlencoding::encode(query));
    if let Ok(r) = c.get(&url).send() {
        if let Ok(js) = r.json::<Value>() {
            if let Some(prods) = js.get("products").and_then(|v| v.as_array()) {
                for prod in prods.iter().take(limit) {
                    let mut img = prod.get("image").and_then(|v| v.as_str()).unwrap_or("").to_string();
                    if img.starts_with("//") { img = format!("https:{}", img); }
                    if img.is_empty() { continue; }
                    results.push(json!({
                        "source": "GOG",
                        "id": prod.get("id").map(|v| v.to_string()).unwrap_or_default(),
                        "name": prod.get("title").and_then(|v| v.as_str()).unwrap_or(query),
                        "cover_url": format!("{}_glx_vertical_cover.webp", img),
                        "cover_fallback": format!("{}_product_card_v2_mobile_slider_639.jpg", img),
                        "header_url": format!("{}_ggvgm_2x.jpg", img),
                        "hero_url": format!("{}_bg_crop_1920x655.jpg", img),
                        "logo_url": ""
                    }));
                }
            }
        }
    }
    results
}

fn search_wikipedia(query: &str) -> Vec<Value> {
    let c = match client() { Some(c) => c, None => return Vec::new() };
    for qt in [query.trim().to_string(), query.trim().replace(':', "")] {
        let slug = qt.replace(' ', "_");
        if slug.is_empty() { continue; }
        let url = format!("https://en.wikipedia.org/api/rest_v1/page/summary/{}", urlencoding::encode(&slug));
        if let Ok(r) = c.get(&url).send() {
            if r.status().is_success() {
                if let Ok(d) = r.json::<Value>() {
                    let orig = d.pointer("/originalimage/source").and_then(|v| v.as_str()).unwrap_or("");
                    let thumb = d.pointer("/thumbnail/source").and_then(|v| v.as_str()).unwrap_or("");
                    if !orig.is_empty() || !thumb.is_empty() {
                        return vec![json!({
                            "source": "Wikipedia",
                            "id": d.get("pageid").map(|v| v.to_string()).unwrap_or_default(),
                            "name": d.get("title").and_then(|v| v.as_str()).unwrap_or(query),
                            "cover_url": if !orig.is_empty() { orig } else { thumb },
                            "cover_fallback": thumb,
                            "header_url": if !thumb.is_empty() { thumb } else { orig },
                            "hero_url": "",
                            "logo_url": ""
                        })];
                    }
                }
            }
        }
    }
    Vec::new()
}

fn search_steamgriddb(query: &str, api_key: &str, limit: usize) -> Vec<Value> {
    let mut results = Vec::new();
    if api_key.trim().is_empty() { return results; }
    let c = match client() { Some(c) => c, None => return results };
    let surl = format!("https://www.steamgriddb.com/api/v2/search/autocomplete/{}", urlencoding::encode(query));
    if let Ok(r) = c.get(&surl).bearer_auth(api_key.trim()).send() {
        if let Ok(js) = r.json::<Value>() {
            if let Some(games) = js.get("data").and_then(|v| v.as_array()) {
                for g in games.iter().take(2) {
                    if let Some(gid) = g.get("id").and_then(|v| v.as_i64()) {
                        let gname = g.get("name").and_then(|v| v.as_str()).unwrap_or(query);
                        let gurl = format!("https://www.steamgriddb.com/api/v2/grids/game/{}?dimensions=600x900", gid);
                        if let Ok(gr) = c.get(&gurl).bearer_auth(api_key.trim()).send() {
                            if let Ok(gjs) = gr.json::<Value>() {
                                if let Some(arr) = gjs.get("data").and_then(|v| v.as_array()) {
                                    for gd in arr.iter().take(limit / 2) {
                                        if let Some(u) = gd.get("url").and_then(|v| v.as_str()) {
                                            results.push(json!({
                                                "source": "SteamGridDB",
                                                "id": gid.to_string(),
                                                "name": gname,
                                                "cover_url": u,
                                                "cover_fallback": gd.get("thumb").and_then(|v| v.as_str()).unwrap_or(u),
                                                "header_url": gd.get("thumb").and_then(|v| v.as_str()).unwrap_or(u),
                                                "hero_url": "",
                                                "logo_url": ""
                                            }));
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    results
}

fn pick_best(query: &str, cands: &[Value], min_score: f64) -> Option<Value> {
    let mut best: Option<&Value> = None;
    let mut best_sc = 0.0f64;
    for c in cands {
        let name = c.get("name").and_then(|v| v.as_str()).unwrap_or("");
        let sc = title_match_score(query, name);
        if sc > best_sc {
            best_sc = sc;
            best = Some(c);
        }
    }
    if best_sc >= min_score { best.cloned() } else { None }
}

pub fn search_cover_candidates(query: &str, sgdb_key: &str) -> Vec<Value> {
    let mut all = Vec::new();
    if !sgdb_key.trim().is_empty() {
        all.extend(search_steamgriddb(query, sgdb_key, 6));
    }
    all.extend(search_steam(query, 6));
    all.extend(search_epic(query, 4));
    all.extend(search_gog(query, 4));
    if !all.iter().any(|c| title_match_score(query, c.get("name").and_then(|v| v.as_str()).unwrap_or("")) >= 0.72) {
        all.extend(search_wikipedia(query));
    }
    all
}

pub fn apply_cover_candidate(paths: &AppPaths, game_id: &str, cand: &Value) -> Value {
    let source = cand.get("source").and_then(|v| v.as_str()).unwrap_or("");
    let cid = cand.get("id").or_else(|| cand.get("appid")).and_then(|v| v.as_str()).unwrap_or("");
    let cover_url = cand.get("cover_url").and_then(|v| v.as_str()).unwrap_or("");
    let fallback = cand.get("cover_fallback").or_else(|| cand.get("fallback_cover")).and_then(|v| v.as_str()).unwrap_or("");
    let header_url = cand.get("header_url").and_then(|v| v.as_str()).unwrap_or("");
    let mut hero_url = cand.get("hero_url").and_then(|v| v.as_str()).unwrap_or("").to_string();

    let gdir = paths.covers_dir.join(game_id);
    let _ = fs::create_dir_all(&gdir);

    let mut patch = serde_json::Map::new();
    let cover_dest = gdir.join("cover.jpg");
    let mut ad_cache: Option<(String, String)> = None;
    let mut got_cover = (!cover_url.is_empty() && download_to(cover_url, &cover_dest))
        || (!fallback.is_empty() && download_to(fallback, &cover_dest))
        || (!header_url.is_empty() && download_to(header_url, &cover_dest));

    if !got_cover && source == "Steam" && !cid.is_empty() {
        let pair = steam_appdetails_images(cid);
        if !pair.0.is_empty() && download_to(&pair.0, &cover_dest) {
            got_cover = true;
        }
        if hero_url.is_empty() && !pair.1.is_empty() {
            hero_url = pair.1.clone();
        }
        ad_cache = Some(pair);
    }

    let hero_dest = gdir.join("hero.jpg");
    let mut got_hero = (!hero_url.is_empty() && download_to(&hero_url, &hero_dest))
        || (!header_url.is_empty() && download_to(header_url, &hero_dest));
    if !got_hero && source == "Steam" && !cid.is_empty() {
        let pair = ad_cache.unwrap_or_else(|| steam_appdetails_images(cid));
        if (!pair.1.is_empty() && download_to(&pair.1, &hero_dest))
            || (!pair.0.is_empty() && download_to(&pair.0, &hero_dest))
        {
            got_hero = true;
        }
    }
    if !got_cover && got_hero && fs::copy(&hero_dest, &cover_dest).is_ok() {
        got_cover = true;
    }
    if got_cover {
        patch.insert("cover_path".into(), json!(cover_dest.to_string_lossy()));
        patch.insert("accent_color".into(), json!(extract_accent_color(&cover_dest)));
    }
    if got_hero {
        patch.insert("hero_path".into(), json!(hero_dest.to_string_lossy()));
    }

    if source == "Steam" && !cid.is_empty() {
        patch.insert("steam_appid".into(), json!(cid));
    }

    if patch.is_empty() {
        return json!({"ok": false, "error": "Could not download cover artwork."});
    }
    json!({"ok": true, "patch": Value::Object(patch)})
}

pub fn fetch_cover_art(paths: &AppPaths, game: &Value, sgdb_key: &str) -> Value {
    let game_id = game.get("id").and_then(|v| v.as_str()).unwrap_or("");
    let title = game.get("title").and_then(|v| v.as_str()).unwrap_or("");
    let appid = game.get("steam_appid").and_then(|v| v.as_str()).unwrap_or("");

    if !appid.is_empty() && appid.chars().all(|c| c.is_ascii_digit()) {
        let direct = json!({
            "source": "Steam",
            "id": appid,
            "name": title,
            "cover_url": format!("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/library_600x900_2x.jpg", appid),
            "cover_fallback": format!("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/library_600x900.jpg", appid),
            "header_url": format!("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/header.jpg", appid),
            "hero_url": format!("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/library_hero.jpg", appid)
        });
        let res = apply_cover_candidate(paths, game_id, &direct);
        if res.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
            return json!({"ok": true, "source": "Steam (AppID)", "patch": res["patch"]});
        }
    }

    if !sgdb_key.trim().is_empty() {
        if let Some(best) = pick_best(title, &search_steamgriddb(title, sgdb_key, 4), 0.65) {
            let res = apply_cover_candidate(paths, game_id, &best);
            if res.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
                return json!({"ok": true, "source": "SteamGridDB", "patch": res["patch"]});
            }
        }
    }

    if let Some(best) = pick_best(title, &search_steam(title, 5), 0.72) {
        let res = apply_cover_candidate(paths, game_id, &best);
        if res.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
            return json!({"ok": true, "source": "Steam", "patch": res["patch"]});
        }
    }

    if let Some(best) = pick_best(title, &search_epic(title, 5), 0.72) {
        let res = apply_cover_candidate(paths, game_id, &best);
        if res.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
            return json!({"ok": true, "source": "Epic Games Store", "patch": res["patch"]});
        }
    }

    if let Some(best) = pick_best(title, &search_gog(title, 4), 0.72) {
        let res = apply_cover_candidate(paths, game_id, &best);
        if res.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
            return json!({"ok": true, "source": "GOG", "patch": res["patch"]});
        }
    }

    if let Some(best) = pick_best(title, &search_wikipedia(title), 0.65) {
        let res = apply_cover_candidate(paths, game_id, &best);
        if res.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
            return json!({"ok": true, "source": "Wikipedia", "patch": res["patch"]});
        }
    }

    json!({"ok": false, "error": "No matching cover art found."})
}

pub fn set_local_cover(paths: &AppPaths, game_id: &str, src_path: &str, kind: &str) -> Value {
    let src = Path::new(src_path);
    if !src.is_file() {
        return json!({"ok": false, "error": "Selected image not found."});
    }
    let ext = src.extension().and_then(|e| e.to_str()).unwrap_or("jpg").to_lowercase();
    let gdir = paths.covers_dir.join(game_id);
    let _ = fs::create_dir_all(&gdir);
    let fname = if kind == "hero" { format!("hero.{}", ext) } else { format!("cover.{}", ext) };
    let dest = gdir.join(fname);
    if let Err(e) = fs::copy(src, &dest) {
        return json!({"ok": false, "error": e.to_string()});
    }
    let mut patch = serde_json::Map::new();
    if kind == "hero" {
        patch.insert("hero_path".into(), json!(dest.to_string_lossy()));
    } else {
        patch.insert("cover_path".into(), json!(dest.to_string_lossy()));
        patch.insert("accent_color".into(), json!(extract_accent_color(&dest)));
    }
    json!({"ok": true, "patch": Value::Object(patch)})
}

pub fn set_url_cover(paths: &AppPaths, game_id: &str, url: &str, kind: &str) -> Value {
    if !url.starts_with("http://") && !url.starts_with("https://") {
        return json!({"ok": false, "error": "URL must start with http:// or https://."});
    }
    let gdir = paths.covers_dir.join(game_id);
    let _ = fs::create_dir_all(&gdir);
    let dest = gdir.join(if kind == "hero" { "hero.jpg" } else { "cover.jpg" });
    if !download_to(url, &dest) {
        return json!({"ok": false, "error": "Could not download image from URL."});
    }
    let mut patch = serde_json::Map::new();
    if kind == "hero" {
        patch.insert("hero_path".into(), json!(dest.to_string_lossy()));
    } else {
        patch.insert("cover_path".into(), json!(dest.to_string_lossy()));
        patch.insert("accent_color".into(), json!(extract_accent_color(&dest)));
    }
    json!({"ok": true, "patch": Value::Object(patch)})
}
