//! Relative hardware rating (incl. Ray Tracing & Path Tracing + online GPU DB) and game perf estimator.

use once_cell::sync::Lazy;
use regex::Regex;
use reqwest::blocking::Client;
use serde_json::{json, Value};
use std::collections::HashSet;
use std::fs;
use std::path::Path;
use std::time::Duration;

use crate::storage::{now_unix, AppPaths};

const CACHE_TTL_SEC: f64 = 7.0 * 24.0 * 3600.0;
const UA: &str = "KestrelLauncher/1.2 (+https://github.com/praetor-git/kestrel-launcher)";

const GPU_REL_INDEX: &[(&str, f64)] = &[
    ("rtx 5090", 355.0), ("rtx 5080", 265.0), ("rtx 5070 ti", 225.0), ("rtx 5070", 190.0), ("rtx 5060 ti", 150.0), ("rtx 5060", 130.0),
    ("rtx 4090", 300.0), ("rtx 4080 super", 232.0), ("rtx 4080", 226.0),
    ("rtx 4070 ti super", 200.0), ("rtx 4070 ti", 188.0), ("rtx 4070 super", 174.0), ("rtx 4070", 152.0),
    ("rtx 4060 ti", 122.0), ("rtx 4060 laptop", 96.0), ("rtx 4060", 104.0), ("rtx 4050 laptop", 72.0), ("rtx 4050", 78.0),
    ("rtx 3090 ti", 196.0), ("rtx 3090", 184.0), ("rtx 3080 ti", 180.0), ("rtx 3080", 164.0),
    ("rtx 3070 ti", 138.0), ("rtx 3070 laptop", 106.0), ("rtx 3070", 130.0),
    ("rtx 3060 ti", 114.0), ("rtx 3060 laptop", 84.0), ("rtx 3060", 100.0), ("rtx 3050 ti", 64.0), ("rtx 3050", 60.0),
    ("rtx 2080 ti", 134.0), ("rtx 2080 super", 114.0), ("rtx 2080", 108.0), ("rtx 2070 super", 102.0), ("rtx 2070", 92.0),
    ("rtx 2060 super", 86.0), ("rtx 2060", 76.0),
    ("gtx 1660 ti", 66.0), ("gtx 1660 super", 65.0), ("gtx 1660", 58.0), ("gtx 1650 super", 52.0), ("gtx 1650", 38.0),
    ("gtx 1080 ti", 94.0), ("gtx 1080", 74.0), ("gtx 1070 ti", 68.0), ("gtx 1070", 62.0), ("gtx 1060", 44.0),
    ("gtx 1050 ti", 26.0), ("gtx 1050", 20.0), ("gtx 980 ti", 54.0), ("gtx 970", 36.0), ("gtx 960", 24.0),
    ("rx 9070 xt", 220.0), ("rx 9070", 190.0), ("rx 9060 xt", 142.0),
    ("rx 7900 xtx", 232.0), ("rx 7900 xt", 198.0), ("rx 7900 gre", 172.0),
    ("rx 7800 xt", 156.0), ("rx 7700 xt", 136.0), ("rx 7600 xt", 102.0), ("rx 7600", 94.0),
    ("rx 6950 xt", 176.0), ("rx 6900 xt", 162.0), ("rx 6800 xt", 150.0), ("rx 6800", 130.0),
    ("rx 6750 xt", 118.0), ("rx 6700 xt", 112.0), ("rx 6700", 98.0), ("rx 6650 xt", 100.0), ("rx 6600 xt", 96.0), ("rx 6600", 84.0),
    ("rx 6500 xt", 46.0), ("rx 6400", 34.0), ("rx 5700 xt", 84.0), ("rx 5700", 76.0), ("rx 5600 xt", 68.0),
    ("rx 590", 42.0), ("rx 580", 38.0), ("rx 570", 32.0), ("rx 480", 34.0), ("rx 470", 28.0),
    ("vega 64", 60.0), ("vega 56", 54.0), ("radeon 780m", 30.0), ("radeon 680m", 24.0),
    ("arc b580", 112.0), ("arc b570", 96.0), ("arc a770", 92.0), ("arc a750", 84.0), ("arc a580", 66.0), ("arc a380", 28.0),
    ("iris xe", 14.0), ("uhd graphics", 8.0), ("vega 8", 14.0), ("radeon graphics", 14.0),
];

const CPU_REL_INDEX: &[(&str, f64)] = &[
    ("9950x3d", 195.0), ("9800x3d", 190.0), ("7950x3d", 178.0), ("7800x3d", 175.0), ("7600x3d", 155.0),
    ("9950x", 168.0), ("9900x", 160.0), ("9700x", 148.0), ("9600x", 140.0),
    ("7950x", 158.0), ("7900x", 152.0), ("7900", 146.0), ("7700x", 142.0), ("7700", 136.0), ("7600x", 134.0), ("7600", 128.0), ("7500f", 124.0),
    ("5950x", 122.0), ("5900x", 120.0), ("5800x3d", 148.0), ("5700x3d", 138.0), ("5800x", 112.0), ("5700x", 108.0), ("5600x", 105.0), ("5600", 100.0), ("5500", 82.0),
    ("3950x", 92.0), ("3900x", 90.0), ("3700x", 84.0), ("3600", 78.0), ("2700x", 64.0), ("2600", 58.0),
    ("285k", 165.0), ("265k", 152.0), ("245k", 138.0),
    ("14900k", 168.0), ("14700k", 156.0), ("14600k", 142.0), ("14400", 114.0), ("14100", 90.0),
    ("13900k", 165.0), ("13700k", 150.0), ("13600k", 138.0), ("13400", 110.0), ("13100", 88.0),
    ("12900k", 146.0), ("12700k", 136.0), ("12600k", 126.0), ("12400", 104.0), ("12100", 82.0),
    ("11900k", 110.0), ("11700k", 104.0), ("11400", 88.0), ("10900k", 108.0), ("10700k", 98.0), ("10400", 80.0),
    ("9900k", 96.0), ("9700k", 84.0), ("8700k", 80.0), ("7700k", 62.0), ("6700k", 54.0), ("4790k", 44.0),
];

static HTTP_CLIENT: Lazy<Option<Client>> = Lazy::new(|| {
    crate::ranking_search::build_http_client(UA, 10, 4)
});
static RE_HW_STRIP: Lazy<Regex> = Lazy::new(|| Regex::new(r"\(r\)|\(tm\)|nvidia|geforce|amd|radeon|intel|graphics|gpu|cpu|processor").unwrap());
static RE_ALNUM: Lazy<Regex> = Lazy::new(|| Regex::new(r"[^a-z0-9]+").unwrap());
static RE_BR: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)<br\s*/?>|</li>").unwrap());
static RE_TAG: Lazy<Regex> = Lazy::new(|| Regex::new(r"<[^>]+>").unwrap());
static RE_GB: Lazy<Regex> = Lazy::new(|| Regex::new(r"(?i)(\d+(?:\.\d+)?)\s*(GB|TB)").unwrap());
static RE_YEAR: Lazy<Regex> = Lazy::new(|| Regex::new(r"(19|20)\d{2}").unwrap());

fn client() -> Option<&'static Client> {
    HTTP_CLIENT.as_ref()
}

fn read_json(p: &Path) -> Value {
    fs::read_to_string(p).ok().and_then(|s| serde_json::from_str(&s).ok()).unwrap_or_else(|| json!({}))
}

fn write_json(p: &Path, v: &Value) {
    if let Some(par) = p.parent() { let _ = fs::create_dir_all(par); }
    if let Ok(s) = serde_json::to_string_pretty(v) { let _ = fs::write(p, s); }
}

fn norm_hw(s: &str) -> String {
    let low = s.to_lowercase();
    let a = RE_HW_STRIP.replace_all(&low, " ");
    RE_ALNUM.replace_all(&a, " ").split_whitespace().collect::<Vec<_>>().join(" ")
}

fn lookup_gpu_score(name: &str, vram_gb: f64) -> (f64, bool) {
    let low = name.to_lowercase();
    let is_laptop = low.contains("laptop") || low.contains("mobile") || low.contains("max-q");
    for (k, sc) in GPU_REL_INDEX {
        if low.contains(k) {
            let mut val = *sc;
            if is_laptop && !k.contains("laptop") { val *= 0.80; }
            return ((val * 10.0).round() / 10.0, true);
        }
    }
    let fb = if vram_gb >= 20.0 { 210.0 }
        else if vram_gb >= 15.5 { 160.0 }
        else if vram_gb >= 11.5 { 120.0 }
        else if vram_gb >= 7.5 { 88.0 }
        else if vram_gb >= 5.5 { 58.0 }
        else if vram_gb >= 3.5 { 34.0 }
        else { 18.0 };
    (fb, false)
}

fn lookup_cpu_score(name: &str, cores: u64, threads: u64, max_ghz: f64) -> (f64, bool) {
    let low = name.to_lowercase();
    let mut best: Option<(&str, f64)> = None;
    for &(k, sc) in CPU_REL_INDEX {
        if low.contains(k) && best.map(|b| k.len() > b.0.len()).unwrap_or(true) {
            best = Some((k, sc));
        }
    }
    if let Some((_, sc)) = best { return (sc, true); }
    let mut base = 28.0 + cores.min(16) as f64 * 5.2 + threads.min(32) as f64 * 1.4;
    if max_ghz >= 5.0 { base += 20.0; } else if max_ghz >= 4.2 { base += 12.0; } else if max_ghz >= 3.5 { base += 6.0; }
    (base.clamp(20.0, 160.0).round(), false)
}

fn score_tier(score: f64) -> (&'static str, &'static str, &'static str) {
    if score >= 210.0 { ("S+", "Enthusiast / Flagship", "Top ~5%") }
    else if score >= 155.0 { ("S", "High-End Gaming", "Top ~15%") }
    else if score >= 115.0 { ("A", "Upper Mid-Range", "Top ~30%") }
    else if score >= 85.0 { ("B", "Mainstream 1080p/1440p", "Mid ~50%") }
    else if score >= 55.0 { ("C", "Entry / Older Gaming", "Lower ~30%") }
    else { ("D", "Budget / Light Gaming", "Entry tier") }
}

fn lookup_rt_scores(gpu_name: &str, gpu_score: f64, vram_gb: f64) -> (Value, Value) {
    let low = gpu_name.to_lowercase();
    let (rt_m, pt_m, rt_note) = if low.contains("rtx 50") { (1.12, 1.08, "Blackwell RT cores + DLSS 4 Ray Reconstruction / MFG") }
        else if low.contains("rtx 40") { (1.08, 0.96, "Ada RT cores + DLSS 3/4 Ray Reconstruction / FG") }
        else if low.contains("rtx 30") { (0.95, 0.68, "Ampere RT cores (upscaling needed for PT)") }
        else if low.contains("rtx 20") { (0.80, 0.44, "1st-gen Turing RT cores (light RT recommended)") }
        else if low.contains("rx 90") { (0.92, 0.60, "RDNA 4 RT accelerators (major AMD RT leap)") }
        else if low.contains("rx 7") { (0.68, 0.34, "RDNA 3 RT (light–medium RT; heavy PT cost)") }
        else if low.contains("rx 6") { (0.46, 0.18, "RDNA 2 basic RT (PT not recommended)") }
        else if low.contains("arc b") { (0.84, 0.42, "Battlemage RT cores (strong value RT)") }
        else if low.contains("arc a") { (0.72, 0.30, "Alchemist RT cores (moderate RT)") }
        else { (0.22, 0.08, "No dedicated modern RT hardware detected") };

    let vram_pt = if vram_gb > 0.0 && vram_gb < 10.0 { 0.68 } else if vram_gb > 0.0 && vram_gb < 12.0 { 0.86 } else { 1.0 };
    let rt_score = (gpu_score * rt_m * 10.0).round() / 10.0;
    let pt_score = (gpu_score * pt_m * vram_pt * 10.0).round() / 10.0;
    let (rt_g, rt_l, rt_p) = score_tier(rt_score);
    let (pt_g, pt_l) = if pt_score >= 210.0 { ("S+", "4K/1440p Path Tracing Ready (w/ DLSS/FG)") }
        else if pt_score >= 150.0 { ("S", "1440p Path Tracing Ready (w/ upscaling)") }
        else if pt_score >= 105.0 { ("A", "1080p–1440p Path Tracing (w/ upscaling)") }
        else if pt_score >= 70.0 { ("B", "1080p Heavy Upscaling Only") }
        else if pt_score >= 40.0 { ("C", "Struggles with Path Tracing") }
        else { ("D", "Not Recommended for Path Tracing") };

    (
        json!({"score": rt_score, "grade": rt_g, "label": rt_l, "percentile": rt_p, "note": rt_note}),
        json!({"score": pt_score, "grade": pt_g, "label": pt_l, "note": if vram_gb > 0.0 { format!("VRAM factor: {:.1} GB", vram_gb) } else { "VRAM unknown".into() }}),
    )
}

fn fetch_online_gpu_specs(paths: &AppPaths, gpu_name: &str, vendor: &str, force_online: bool) -> Value {
    let cache_p = paths.data_dir.join("hw_ref_cache.json");
    let mut cache = read_json(&cache_p);
    let url = match vendor {
        "NVIDIA" => "https://raw.githubusercontent.com/RightNowAI/gpu-database/main/data/nvidia/all.json",
        "AMD" => "https://raw.githubusercontent.com/RightNowAI/gpu-database/main/data/amd/all.json",
        "Intel" => "https://raw.githubusercontent.com/RightNowAI/gpu-database/main/data/intel/all.json",
        _ => return json!({}),
    };
    let ck = format!("{}|{}", vendor, norm_hw(gpu_name));
    let now = now_unix();
    let cached = cache.get(&ck).cloned().unwrap_or_else(|| json!({}));
    if !force_online && cached.get("matched").and_then(|v| v.as_bool()).unwrap_or(false)
        && (now - cached.get("fetched_at").and_then(|v| v.as_f64()).unwrap_or(0.0)) < CACHE_TTL_SEC
    {
        return cached;
    }
    if !force_online { return cached; }
    let c = match client() { Some(c) => c, None => return cached };
    let resp = match c.get(url).send() { Ok(r) if r.status().is_success() => r, _ => return cached };
    let raw: Value = match resp.json() { Ok(v) => v, Err(_) => return cached };
    let items: Vec<Value> = if let Some(a) = raw.as_array() { a.clone() }
        else if let Some(a) = raw.get("gpus").or_else(|| raw.get("data")).and_then(|v| v.as_array()) { a.clone() }
        else if let Some(o) = raw.as_object() { o.values().cloned().collect() }
        else { Vec::new() };

    let tn = norm_hw(gpu_name);
    let ttoks: HashSet<&str> = tn.split_whitespace().collect();
    let mut best: Option<Value> = None;
    let mut best_sc = 0.0f64;
    for it in items {
        let cname = it.get("name").or_else(|| it.get("model")).or_else(|| it.get("Name")).and_then(|v| v.as_str()).unwrap_or("");
        if cname.is_empty() { continue; }
        let cn = norm_hw(cname);
        if cn == tn { best = Some(it); best_sc = 99.0; break; }
        let ctoks: HashSet<&str> = cn.split_whitespace().collect();
        let ov = ttoks.intersection(&ctoks).count();
        let sc = ov as f64 / ttoks.len().max(ctoks.len()).max(1) as f64;
        if sc > best_sc && ov >= 2 { best_sc = sc; best = Some(it); }
    }
    if let Some(b) = best {
        if best_sc >= 0.55 {
            let entry = json!({
                "matched": true,
                "matched_name": b.get("name").or_else(|| b.get("model")).and_then(|v| v.as_str()).unwrap_or(gpu_name),
                "architecture": b.get("architecture").or_else(|| b.get("arch")).and_then(|v| v.as_str()).unwrap_or(""),
                "release_year": b.get("release_year").or_else(|| b.get("year")).map(|v| v.to_string().trim_matches('"').to_string()).unwrap_or_default(),
                "fp32_tflops": b.get("fp32_tflops").or_else(|| b.get("fp32")).and_then(|v| v.as_f64()).map(|x| (x * 10.0).round() / 10.0),
                "bandwidth_gbps": b.get("memory_bandwidth_gb_s").or_else(|| b.get("memory_bandwidth")).and_then(|v| v.as_f64()).map(|x| x.round()),
                "cores": b.get("cuda_cores").or_else(|| b.get("shaders")).or_else(|| b.get("cores")).and_then(|v| v.as_i64()),
                "source": "RightNowAI Open GPU DB (GitHub)",
                "fetched_at": now as i64
            });
            if let Some(obj) = cache.as_object_mut() { obj.insert(ck, entry.clone()); }
            write_json(&cache_p, &cache);
            return entry;
        }
    }
    cached
}

pub fn rate_hardware(paths: &AppPaths, hw: &Value, force_online: bool) -> Value {
    let gpu_name = hw.pointer("/gpu/name").and_then(|v| v.as_str()).unwrap_or("Unknown GPU");
    let vendor = hw.pointer("/gpu/vendor").and_then(|v| v.as_str()).unwrap_or("Unknown");
    let vram_gb = hw.pointer("/gpu/vram_gb").and_then(|v| v.as_f64()).unwrap_or(0.0);
    let cpu_name = hw.get("cpu").and_then(|v| v.as_str()).unwrap_or("Unknown CPU");
    let cores = hw.get("cpu_cores").and_then(|v| v.as_u64()).unwrap_or(4);
    let threads = hw.get("cpu_threads").and_then(|v| v.as_u64()).unwrap_or(8);
    let max_ghz = hw.get("cpu_max_ghz").and_then(|v| v.as_f64()).unwrap_or(0.0);
    let ram_gb = hw.get("ram_gb").and_then(|v| v.as_f64()).unwrap_or(0.0);

    let (gpu_sc, gpu_exact) = lookup_gpu_score(gpu_name, vram_gb);
    let (cpu_sc, cpu_exact) = lookup_cpu_score(cpu_name, cores, threads, max_ghz);
    let ram_sc = if ram_gb >= 60.0 { 165.0 } else if ram_gb >= 30.0 { 140.0 } else if ram_gb >= 22.0 { 120.0 } else if ram_gb >= 15.0 { 100.0 } else if ram_gb >= 11.0 { 72.0 } else if ram_gb >= 7.0 { 48.0 } else { 25.0 };

    let online = fetch_online_gpu_specs(paths, gpu_name, vendor, force_online);
    let overall = ((gpu_sc * 0.62 + cpu_sc * 0.25 + ram_sc * 0.13) * 10.0).round() / 10.0;
    let (og, ol, op) = score_tier(overall);
    let (gg, gl, gp) = score_tier(gpu_sc);
    let (cg, cl, cp) = score_tier(cpu_sc);
    let (rg, rl, rp) = score_tier(ram_sc);
    let (rt, pt) = lookup_rt_scores(gpu_name, gpu_sc, vram_gb);

    let sweet = if gpu_sc >= 180.0 && vram_gb >= 12.0 { "4K High/Ultra (or 1440p high refresh)" }
        else if gpu_sc >= 125.0 && vram_gb >= 10.0 { "1440p High/Ultra" }
        else if gpu_sc >= 88.0 && vram_gb >= 7.5 { "1080p High/Ultra · 1440p Medium/High" }
        else if gpu_sc >= 55.0 { "1080p Medium" }
        else { "1080p Low / 720p" };

    let matched = online.get("matched").and_then(|v| v.as_bool()).unwrap_or(false);
    json!({
        "ok": true,
        "is_relative": true,
        "baseline_label": "100 = Mainstream PC (RTX 3060 / Ryzen 5 5600 / 16 GB RAM)",
        "overall": {"score": overall, "grade": og, "label": ol, "percentile": op},
        "gpu": {"score": gpu_sc, "matched_exact": gpu_exact, "grade": gg, "label": gl, "percentile": gp},
        "rt": rt,
        "pt": pt,
        "cpu": {"score": cpu_sc, "matched_exact": cpu_exact, "grade": cg, "label": cl, "percentile": cp},
        "ram": {"score": ram_sc, "gb": ram_gb, "grade": rg, "label": rl, "percentile": rp},
        "sweet_spot": sweet,
        "online_specs": if matched { online.clone() } else { Value::Null },
        "source": if matched { online.get("source").and_then(|v| v.as_str()).unwrap_or("Built-in Relative Gaming Reference Index") } else { "Built-in Relative Gaming Reference Index" },
        "fetched_at": online.get("fetched_at").and_then(|v| v.as_i64()).unwrap_or(0),
        "note": "Relative estimate only — scores compare approximate raster/RT gaming capability against a mainstream baseline (100). Actual FPS varies by engine, upscaling, thermals, and drivers."
    })
}

pub fn search_online_titles(query: &str, limit: usize) -> Vec<Value> {
    let q = query.trim();
    if q.len() < 2 { return Vec::new(); }
    let c = match client() { Some(c) => c, None => return Vec::new() };
    let url = format!("https://store.steampowered.com/api/storesearch/?term={}&l=english&cc=US", urlencoding::encode(q));
    if let Ok(r) = c.get(&url).send() {
        if let Ok(js) = r.json::<Value>() {
            if let Some(items) = js.get("items").and_then(|v| v.as_array()) {
                return items.iter().take(limit).filter_map(|it| {
                    let aid = it.get("id")?.as_i64()?.to_string();
                    Some(json!({
                        "appid": aid,
                        "name": it.get("name").and_then(|v| v.as_str()).unwrap_or(""),
                        "tiny_image": it.get("tiny_image").and_then(|v| v.as_str()).unwrap_or("")
                    }))
                }).collect();
            }
        }
    }
    Vec::new()
}

fn strip_html(raw: &str) -> String {
    let a = RE_BR.replace_all(raw, "\n");
    let b = RE_TAG.replace_all(&a, " ");
    b.lines().map(|l| l.split_whitespace().collect::<Vec<_>>().join(" ")).filter(|l| !l.is_empty()).collect::<Vec<_>>().join("\n")
        .replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", "\"").replace("&#39;", "'")
}

fn extract_field(text: &str, label: &str) -> String {
    let needle = format!("{}:", label.to_lowercase());
    for line in text.lines() {
        let low = line.to_lowercase();
        if let Some(idx) = low.find(&needle) {
            return line[idx + needle.len()..].trim().to_string();
        }
    }
    String::new()
}

fn parse_gb(text: &str) -> f64 {
    if let Some(c) = RE_GB.captures(text) {
        let n: f64 = c.get(1).and_then(|m| m.as_str().parse().ok()).unwrap_or(0.0);
        let unit = c.get(2).map(|m| m.as_str().to_uppercase()).unwrap_or_default();
        return if unit == "TB" { n * 1024.0 } else { n };
    }
    0.0
}

fn parse_req_gpu_score(text: &str) -> (f64, f64) {
    let low = text.to_lowercase();
    if low.is_empty() { return (0.0, 0.0); }
    let mut scores = Vec::new();
    for (k, sc) in GPU_REL_INDEX {
        if low.contains(k) {
            scores.push(*sc);
            if scores.len() >= 3 { break; }
        }
    }
    let req_vram = parse_gb(&low);
    if !scores.is_empty() {
        let avg = scores.iter().sum::<f64>() / scores.len() as f64;
        return ((avg * 10.0).round() / 10.0, req_vram);
    }
    let fb = if req_vram >= 12.0 { 115.0 } else if req_vram >= 8.0 { 82.0 } else if req_vram >= 6.0 { 58.0 } else if req_vram >= 4.0 { 36.0 } else { 0.0 };
    (fb, req_vram)
}

fn fps_range(base: f64) -> String {
    let lo = (((base * 0.84) / 5.0).round() * 5.0).max(12.0) as i64;
    let hi = ((((base * 1.14) / 5.0).round() * 5.0) as i64).max(lo + 5);
    if hi >= 240 { "180+ FPS".to_string() } else { format!("{}–{} FPS", lo, hi) }
}

fn fetch_steam_reqs(paths: &AppPaths, appid: &str, force_refresh: bool) -> Value {
    if !appid.chars().all(|c| c.is_ascii_digit()) || appid.is_empty() { return json!({}); }
    let cp = paths.data_dir.join("perf_cache.json");
    let mut cache = read_json(&cp);
    let now = now_unix();
    let cached = cache.get(appid).cloned().unwrap_or_else(|| json!({}));
    if !force_refresh && cached.get("appid").is_some()
        && (now - cached.get("fetched_at").and_then(|v| v.as_f64()).unwrap_or(0.0)) < CACHE_TTL_SEC
    {
        return cached;
    }
    let c = match client() { Some(c) => c, None => return cached };
    let url = format!("https://store.steampowered.com/api/appdetails?appids={}&l=english&cc=US", appid);
    if let Ok(r) = c.get(&url).send() {
        if let Ok(js) = r.json::<Value>() {
            if js.pointer(&format!("/{}/success", appid)).and_then(|v| v.as_bool()).unwrap_or(false) {
                if let Some(d) = js.pointer(&format!("/{}/data", appid)) {
                    let min_txt = strip_html(d.pointer("/pc_requirements/minimum").and_then(|v| v.as_str()).unwrap_or(""));
                    let rec_txt = strip_html(d.pointer("/pc_requirements/recommended").and_then(|v| v.as_str()).unwrap_or(""));
                    let rd = d.pointer("/release_date/date").and_then(|v| v.as_str()).unwrap_or("");
                    let yr: i64 = RE_YEAR.find(rd).and_then(|m| m.as_str().parse().ok()).unwrap_or(0);
                    let entry = json!({
                        "appid": appid,
                        "name": d.get("name").and_then(|v| v.as_str()).unwrap_or(""),
                        "header_image": d.get("header_image").and_then(|v| v.as_str()).unwrap_or(""),
                        "release_year": yr,
                        "min_gpu": extract_field(&min_txt, "Graphics"),
                        "rec_gpu": extract_field(&rec_txt, "Graphics"),
                        "min_cpu": extract_field(&min_txt, "Processor"),
                        "rec_cpu": extract_field(&rec_txt, "Processor"),
                        "min_ram_gb": parse_gb(&extract_field(&min_txt, "Memory")),
                        "rec_ram_gb": parse_gb(&extract_field(&rec_txt, "Memory")),
                        "min_storage_gb": parse_gb(&extract_field(&min_txt, "Storage")),
                        "rec_storage_gb": parse_gb(&extract_field(&rec_txt, "Storage")),
                        "fetched_at": now as i64
                    });
                    if let Some(obj) = cache.as_object_mut() { obj.insert(appid.to_string(), entry.clone()); }
                    write_json(&cp, &cache);
                    return entry;
                }
            }
        }
    }
    cached
}

pub fn estimate_game_performance(
    paths: &AppPaths,
    hw: &Value,
    title: &str,
    appid: &str,
    engine: &str,
    installed: bool,
    force_refresh: bool,
) -> Value {
    let rating = rate_hardware(paths, hw, false);
    let user_gpu = rating.pointer("/gpu/score").and_then(|v| v.as_f64()).unwrap_or(100.0);
    let user_cpu = rating.pointer("/cpu/score").and_then(|v| v.as_f64()).unwrap_or(100.0);
    let user_ram = hw.get("ram_gb").and_then(|v| v.as_f64()).unwrap_or(0.0);
    let user_vram = hw.pointer("/gpu/vram_gb").and_then(|v| v.as_f64()).unwrap_or(0.0);

    let mut aid = appid.trim().to_string();
    let mut matched_name = String::new();
    if (aid.is_empty() || !aid.chars().all(|c| c.is_ascii_digit())) && !title.trim().is_empty() {
        if let Some(first) = search_online_titles(title, 3).into_iter().next() {
            aid = first.get("appid").and_then(|v| v.as_str()).unwrap_or("").to_string();
            matched_name = first.get("name").and_then(|v| v.as_str()).unwrap_or("").to_string();
        }
    }
    let reqs = if !aid.is_empty() { fetch_steam_reqs(paths, &aid, force_refresh) } else { json!({}) };
    let display_title = reqs.get("name").and_then(|v| v.as_str()).filter(|s| !s.is_empty())
        .or_else(|| if !title.is_empty() { Some(title) } else { None })
        .or_else(|| if !matched_name.is_empty() { Some(matched_name.as_str()) } else { None })
        .unwrap_or("Game");
    let year = reqs.get("release_year").and_then(|v| v.as_i64()).unwrap_or(0);
    let eng_low = engine.to_lowercase();

    let (mut min_gpu_sc, min_vram) = parse_req_gpu_score(reqs.get("min_gpu").and_then(|v| v.as_str()).unwrap_or(""));
    let (mut rec_gpu_sc, mut rec_vram) = parse_req_gpu_score(reqs.get("rec_gpu").and_then(|v| v.as_str()).unwrap_or(""));
    let mut min_ram = reqs.get("min_ram_gb").and_then(|v| v.as_f64()).unwrap_or(0.0);
    let mut rec_ram = reqs.get("rec_ram_gb").and_then(|v| v.as_f64()).unwrap_or(0.0);
    let src_kind = if min_gpu_sc > 0.0 || rec_gpu_sc > 0.0 { "Steam Official PC Requirements" } else { "Engine / Era Heuristic Estimate" };

    if rec_gpu_sc <= 0.0 {
        if eng_low.contains("unreal engine 5") || eng_low.contains("ue5") {
            rec_gpu_sc = 112.0; if min_gpu_sc <= 0.0 { min_gpu_sc = 60.0; } if rec_vram <= 0.0 { rec_vram = 10.0; }
        } else if year >= 2024 {
            rec_gpu_sc = 104.0; if min_gpu_sc <= 0.0 { min_gpu_sc = 54.0; } if rec_vram <= 0.0 { rec_vram = 8.0; }
        } else if year >= 2021 || eng_low.contains("unreal engine 4") {
            rec_gpu_sc = 78.0; if min_gpu_sc <= 0.0 { min_gpu_sc = 42.0; } if rec_vram <= 0.0 { rec_vram = 6.0; }
        } else {
            rec_gpu_sc = 54.0; if min_gpu_sc <= 0.0 { min_gpu_sc = 28.0; }
        }
    }
    if min_gpu_sc <= 0.0 { min_gpu_sc = (rec_gpu_sc * 0.56).max(18.0); }
    if rec_ram <= 0.0 { rec_ram = if year >= 2020 || eng_low.contains("ue5") { 16.0 } else { 8.0 }; }
    if min_ram <= 0.0 { min_ram = 8.0; }

    let gpu_rec = user_gpu / rec_gpu_sc.max(15.0);
    let gpu_min = user_gpu / min_gpu_sc.max(12.0);
    let cpu_f = (user_cpu / (rec_gpu_sc * 0.85).max(55.0)).clamp(0.55, 1.2);
    let mut bottlenecks: Vec<String> = Vec::new();
    let mut ram_pen = 1.0;
    if user_ram > 0.0 && user_ram < min_ram { ram_pen = 0.68; bottlenecks.push(format!("RAM below minimum ({:.0} GB vs {:.0} GB)", user_ram, min_ram)); }
    else if user_ram > 0.0 && user_ram < rec_ram { ram_pen = 0.88; bottlenecks.push(format!("RAM below recommended ({:.0} GB vs {:.0} GB)", user_ram, rec_ram)); }
    let mut vram_pen = 1.0;
    if rec_vram > 0.0 && user_vram > 0.0 && user_vram < (rec_vram - 1.5) {
        vram_pen = if user_vram >= min_vram.max(4.0) { 0.86 } else { 0.72 };
        bottlenecks.push(format!("VRAM tight ({:.1} GB vs ~{:.0} GB rec.)", user_vram, rec_vram));
    }
    if gpu_rec < 0.75 { bottlenecks.push("GPU below recommended tier".into()); }
    if user_cpu < 70.0 && rec_gpu_sc >= 95.0 { bottlenecks.push("CPU may limit high-refresh minimums".into()); }
    if bottlenecks.is_empty() { bottlenecks.push("Balanced for this target — no obvious hardware bottleneck detected.".into()); }

    let eff = gpu_rec * (0.78 + 0.22 * cpu_f) * ram_pen * vram_pen;
    let f1080 = (62.0 * eff.powf(0.92)).max(14.0);
    let f1440 = f1080 * 0.68;
    let f4k = f1080 * 0.39;

    let (verdict, badge, preset) = if gpu_min < 0.82 || (user_ram > 0.0 && user_ram < min_ram) {
        ("Below Minimum", "danger", "720p–1080p Low + Upscaling (Performance)")
    } else if gpu_rec < 0.72 {
        ("Playable (Low–Medium)", "warn", "1080p Low–Medium (DLSS/FSR Quality)")
    } else if gpu_rec < 0.96 {
        ("Good (Medium–High)", "warn", "1080p Medium–High (60+ FPS target)")
    } else if gpu_rec < 1.38 {
        ("Smooth (High)", "success", "1080p High/Ultra · 1440p Medium–High")
    } else if gpu_rec < 1.95 {
        ("Runs Great (High/Ultra)", "success", "1440p High/Ultra · 4K with DLSS/FSR")
    } else {
        ("Effortless (Ultra / High-Hz)", "accent", "1440p Ultra High-Hz · 4K High/Ultra")
    };

    json!({
        "ok": true,
        "title": display_title,
        "appid": aid,
        "installed": installed,
        "header_image": reqs.get("header_image").and_then(|v| v.as_str()).unwrap_or(""),
        "release_year": year,
        "source": src_kind,
        "verdict": verdict,
        "badge": badge,
        "preset": preset,
        "pct_of_recommended": (gpu_rec * 100.0).round() as i64,
        "pct_of_minimum": (gpu_min * 100.0).round() as i64,
        "estimates": {
            "1080p_high": fps_range(f1080),
            "1440p_high": fps_range(f1440),
            "1440p_upscaled": fps_range(f1440 * 1.38),
            "4k_high": fps_range(f4k),
            "4k_upscaled": fps_range(f4k * 1.55)
        },
        "bottlenecks": bottlenecks,
        "requirements": {
            "min_gpu": reqs.get("min_gpu").and_then(|v| v.as_str()).unwrap_or(""),
            "rec_gpu": reqs.get("rec_gpu").and_then(|v| v.as_str()).unwrap_or(""),
            "min_ram_gb": reqs.get("min_ram_gb").and_then(|v| v.as_f64()).unwrap_or(0.0),
            "rec_ram_gb": reqs.get("rec_ram_gb").and_then(|v| v.as_f64()).unwrap_or(0.0),
            "min_storage_gb": reqs.get("min_storage_gb").and_then(|v| v.as_f64()).unwrap_or(0.0),
            "rec_storage_gb": reqs.get("rec_storage_gb").and_then(|v| v.as_f64()).unwrap_or(0.0)
        },
        "note": "Approximate relative guess based on parsed requirements and baseline GPU/CPU scaling. Actual FPS varies heavily by preset, ray tracing, drivers, and upscaling."
    })
}
