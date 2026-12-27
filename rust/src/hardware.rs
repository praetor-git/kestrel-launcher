//! Native Windows hardware detector (GPU, VRAM, driver, display, CPU, RAM, drives, OS) + Ultra+ tier.

use once_cell::sync::Lazy;
use serde_json::{json, Value};
use std::collections::HashSet;
use std::sync::Mutex;
use sysinfo::{Disks, System};
use windows_sys::Win32::Graphics::Gdi::{
    EnumDisplaySettingsW, DEVMODEW, ENUM_CURRENT_SETTINGS,
};
use windows_sys::Win32::UI::WindowsAndMessaging::{GetSystemMetrics, SM_CMONITORS};
use winreg::enums::*;
use winreg::RegKey;

static HW_CACHE: Lazy<Mutex<Option<Value>>> = Lazy::new(|| Mutex::new(None));

fn detect_gpu_registry() -> (String, String, u64, String, String, Vec<Value>) {
    let hklm = RegKey::predef(HKEY_LOCAL_MACHINE);
    let class_path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}";
    let mut best_name = String::new();
    let mut best_vram: u64 = 0;
    let mut best_drv_ver = String::new();
    let mut best_drv_date = String::new();
    let mut all_gpus: Vec<Value> = Vec::new();
    let mut seen: HashSet<String> = HashSet::new();

    if let Ok(class_key) = hklm.open_subkey(class_path) {
        for sub_name in class_key.enum_keys().filter_map(|k| k.ok()) {
            if sub_name.len() != 4 || !sub_name.chars().all(|c| c.is_ascii_digit()) {
                continue;
            }
            if let Ok(sk) = class_key.open_subkey(&sub_name) {
                let desc: String = sk
                    .get_value("DriverDesc")
                    .or_else(|_| sk.get_value("HardwareInformation.AdapterString"))
                    .unwrap_or_default();
                let desc = desc.trim().trim_end_matches('\0').to_string();
                if desc.is_empty() {
                    continue;
                }
                let low = desc.to_lowercase();
                if ["basic display", "microsoft basic", "virtual", "citrix", "parsec", "meta", "iddsample"]
                    .iter()
                    .any(|s| low.contains(s))
                {
                    continue;
                }
                let qmem: u64 = sk
                    .get_value::<u64, _>("HardwareInformation.qwMemorySize")
                    .or_else(|_| {
                        sk.get_raw_value("HardwareInformation.qwMemorySize")
                            .ok()
                            .filter(|rv| rv.bytes.len() >= 8)
                            .map(|rv| u64::from_le_bytes(rv.bytes[0..8].try_into().unwrap_or([0; 8])))
                            .ok_or_else(|| std::io::Error::new(std::io::ErrorKind::NotFound, ""))
                    })
                    .unwrap_or_else(|_| {
                        sk.get_raw_value("HardwareInformation.MemorySize")
                            .ok()
                            .filter(|rv| rv.bytes.len() >= 4)
                            .map(|rv| u32::from_le_bytes(rv.bytes[0..4].try_into().unwrap_or([0; 4])) as u64)
                            .unwrap_or_else(|| sk.get_value::<u32, _>("HardwareInformation.MemorySize").unwrap_or(0) as u64)
                    });

                let drv_ver: String = sk.get_value("DriverVersion").unwrap_or_default();
                let drv_date: String = sk.get_value("DriverDate").unwrap_or_default();
                let vram_gb = ((qmem as f64) / (1024.0 * 1024.0 * 1024.0) * 10.0).round() / 10.0;

                let dk = format!("{}|{}", low, vram_gb);
                if seen.insert(dk) {
                    all_gpus.push(json!({
                        "name": desc,
                        "vram_gb": vram_gb,
                        "driver_version": drv_ver,
                        "driver_date": drv_date
                    }));
                }

                if qmem > best_vram || (qmem == best_vram && best_name.is_empty()) {
                    best_vram = qmem;
                    best_name = desc;
                    best_drv_ver = drv_ver;
                    best_drv_date = drv_date;
                }
            }
        }
    }

    if best_name.is_empty() {
        best_name = "Unknown GPU".to_string();
    }
    let low = best_name.to_lowercase();
    let vendor = if low.contains("nvidia") || low.contains("geforce") || low.contains("rtx") || low.contains("gtx") {
        "NVIDIA"
    } else if low.contains("amd") || low.contains("radeon") {
        "AMD"
    } else if low.contains("intel") || low.contains("arc") {
        "Intel"
    } else {
        "Unknown"
    };

    (best_name, vendor.to_string(), best_vram, best_drv_ver, best_drv_date, all_gpus)
}

fn gpu_architecture(name: &str) -> (&'static str, bool) {
    let l = name.to_lowercase();
    if l.contains("rtx 50") {
        ("Blackwell (RTX 50)", true)
    } else if l.contains("rtx 40") {
        ("Ada Lovelace (RTX 40)", true)
    } else if l.contains("rtx 30") {
        ("Ampere (RTX 30)", false)
    } else if l.contains("rtx 20") {
        ("Turing (RTX 20)", false)
    } else if l.contains("rx 90") {
        ("RDNA 4", false)
    } else if l.contains("rx 7") {
        ("RDNA 3", false)
    } else if l.contains("rx 6") {
        ("RDNA 2", false)
    } else if l.contains("arc b") {
        ("Battlemage", false)
    } else if l.contains("arc a") {
        ("Alchemist", false)
    } else {
        ("", false)
    }
}

fn detect_display_windows() -> Value {
    unsafe {
        let monitors = GetSystemMetrics(SM_CMONITORS).max(1);
        let mut dm: DEVMODEW = std::mem::zeroed();
        dm.dmSize = std::mem::size_of::<DEVMODEW>() as u16;
        if EnumDisplaySettingsW(std::ptr::null(), ENUM_CURRENT_SETTINGS, &mut dm) != 0 {
            let w = dm.dmPelsWidth;
            let h = dm.dmPelsHeight;
            let hz = dm.dmDisplayFrequency;
            return json!({
                "width": w,
                "height": h,
                "resolution": if w > 0 && h > 0 { format!("{}×{}", w, h) } else { String::new() },
                "refresh_hz": if hz > 1 { hz } else { 0 },
                "monitors": monitors
            });
        }
    }
    json!({"width": 0, "height": 0, "resolution": "", "refresh_hz": 0, "monitors": 1})
}

fn detect_os_friendly() -> String {
    let hklm = RegKey::predef(HKEY_LOCAL_MACHINE);
    let key = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion";
    if let Ok(rk) = hklm.open_subkey(key) {
        let prod: String = rk.get_value("ProductName").unwrap_or_default();
        let disp: String = rk.get_value("DisplayVersion").unwrap_or_default();
        let build_s: String = rk
            .get_value("CurrentBuildNumber")
            .or_else(|_| rk.get_value("CurrentBuild"))
            .unwrap_or_default();
        let ubr: u32 = rk.get_value("UBR").unwrap_or(0);
        let build: u32 = build_s.trim().parse().unwrap_or(0);
        let edition = if build >= 22000 {
            if prod.is_empty() { "Windows 11".to_string() } else { prod.replace("Windows 10", "Windows 11") }
        } else if !prod.is_empty() {
            prod
        } else {
            "Windows".to_string()
        };
        let mut parts = vec![edition];
        if !disp.trim().is_empty() { parts.push(disp.trim().to_string()); }
        if build > 0 {
            if ubr > 0 { parts.push(format!("(Build {}.{})", build, ubr)); }
            else { parts.push(format!("(Build {})", build)); }
        }
        return parts.join(" ");
    }
    "Windows".to_string()
}

fn detect_cpu_base_ghz(sys: &System) -> f64 {
    let hklm = RegKey::predef(HKEY_LOCAL_MACHINE);
    if let Ok(rk) = hklm.open_subkey(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") {
        if let Ok(mhz) = rk.get_value::<u32, _>("~MHz") {
            if mhz > 0 {
                return ((mhz as f64 / 1000.0) * 100.0).round() / 100.0;
            }
        }
    }
    let mhz = sys.cpus().first().map(|c| c.frequency()).unwrap_or(0);
    if mhz > 0 {
        ((mhz as f64 / 1000.0) * 100.0).round() / 100.0
    } else {
        0.0
    }
}

pub fn get_hardware_info(force_refresh: bool) -> Value {
    if !force_refresh {
        if let Some(cached) = HW_CACHE.lock().unwrap_or_else(|e| e.into_inner()).clone() {
            return cached;
        }
    }

    let mut sys = System::new();
    sys.refresh_cpu_all();
    sys.refresh_memory();

    let (gpu_name, vendor, vram_bytes, drv_ver, drv_date, all_gpus) = detect_gpu_registry();
    let vram_mb = vram_bytes / (1024 * 1024);
    let vram_gb = ((vram_bytes as f64) / (1024.0 * 1024.0 * 1024.0) * 10.0).round() / 10.0;
    let (rtx_gen, fp8) = gpu_architecture(&gpu_name);

    let cpu_brand = sys
        .cpus()
        .first()
        .map(|c| c.brand().trim().to_string())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "Unknown CPU".to_string());
    let cpu_threads = sys.cpus().len();
    let cpu_cores = sys.physical_core_count().unwrap_or(cpu_threads.max(1));
    let cpu_max_ghz = detect_cpu_base_ghz(&sys);

    let total_mem = sys.total_memory() as f64;
    let avail_mem = sys.available_memory() as f64;
    let ram_gb = ((total_mem / (1024.0 * 1024.0 * 1024.0)) * 10.0).round() / 10.0;
    let ram_avail_gb = ((avail_mem / (1024.0 * 1024.0 * 1024.0)) * 10.0).round() / 10.0;
    let ram_used_pct = if total_mem > 0.0 {
        (((total_mem - avail_mem) / total_mem) * 1000.0).round() / 10.0
    } else {
        0.0
    };

    let disks = Disks::new_with_refreshed_list();
    let mut drives: Vec<Value> = Vec::new();
    let mut seen_m: HashSet<String> = HashSet::new();
    for d in &disks {
        let total_b = d.total_space();
        if total_b < 1024 * 1024 * 1024 { continue; }
        let mp = d.mount_point().to_string_lossy().to_string();
        if !seen_m.insert(mp.clone()) { continue; }
        let free_b = d.available_space();
        let total_g = ((total_b as f64) / (1024.0 * 1024.0 * 1024.0) * 10.0).round() / 10.0;
        let free_g = ((free_b as f64) / (1024.0 * 1024.0 * 1024.0) * 10.0).round() / 10.0;
        let used_p = if total_b > 0 { (((total_b - free_b) as f64 / total_b as f64) * 1000.0).round() / 10.0 } else { 0.0 };
        drives.push(json!({
            "mount": mp,
            "fstype": d.file_system().to_string_lossy().to_string(),
            "free_gb": free_g,
            "total_gb": total_g,
            "used_pct": used_p
        }));
    }
    let sys_drive = drives.iter().find(|d| d.get("mount").and_then(|v| v.as_str()).unwrap_or("").to_uppercase().starts_with("C:")).or_else(|| drives.first());
    let sys_free = sys_drive.and_then(|d| d.get("free_gb")).and_then(|v| v.as_f64()).unwrap_or(0.0);
    let sys_total = sys_drive.and_then(|d| d.get("total_gb")).and_then(|v| v.as_f64()).unwrap_or(0.0);

    let (tier, label, mut pool_mb) = if vram_gb >= 15.5 {
        ("ultra_plus", "Ultra+ Cinematic", (vram_gb * 1024.0 * 0.55).clamp(6144.0, 10240.0) as i64)
    } else if vram_gb >= 11.5 {
        ("ultra", "Ultra", (vram_gb * 1024.0 * 0.58).clamp(4096.0, 7168.0) as i64)
    } else if vram_gb >= 7.5 {
        ("balanced", "Balanced", (vram_gb * 1024.0 * 0.55).clamp(3072.0, 4608.0) as i64)
    } else if vram_gb >= 5.5 {
        ("performance", "Performance", 2560i64)
    } else {
        ("handheld", "Low VRAM / Handheld", 1536i64)
    };
    if ram_gb > 0.0 && ram_gb < 12.0 {
        pool_mb = pool_mb.min(2048);
    }
    pool_mb = (pool_mb / 256) * 256;

    let info = json!({
        "gpu": {
            "name": gpu_name,
            "vendor": vendor,
            "vram_mb": vram_mb,
            "vram_gb": vram_gb,
            "driver_version": drv_ver,
            "driver_date": drv_date,
            "rtx_gen": rtx_gen,
            "supports_native_fp8": fp8,
            "all_gpus": all_gpus
        },
        "display": detect_display_windows(),
        "cpu": cpu_brand,
        "cpu_cores": cpu_cores,
        "cpu_threads": cpu_threads,
        "cpu_max_ghz": cpu_max_ghz,
        "ram_gb": ram_gb,
        "ram_available_gb": ram_avail_gb,
        "ram_used_pct": ram_used_pct,
        "drives": drives,
        "system_drive_free_gb": sys_free,
        "system_drive_total_gb": sys_total,
        "arch": std::env::consts::ARCH,
        "os": detect_os_friendly(),
        "recommendation": {
            "tier": tier,
            "label": label,
            "recommended_pool_mb": pool_mb,
            "reason": if vram_gb > 0.0 {
                format!("Matched to {:.1} GB VRAM & {:.0} GB RAM", vram_gb, ram_gb)
            } else {
                format!("Fallback for {:.0} GB RAM", ram_gb)
            }
        }
    });
    *HW_CACHE.lock().unwrap_or_else(|e| e.into_inner()) = Some(info.clone());
    info
}
