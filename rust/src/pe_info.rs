//! Pure-Rust Windows PE VS_FIXEDFILEINFO / version resource parser (zero external dependencies).

use serde_json::{json, Value};
use std::fs;
use std::path::Path;

fn read_u16_le(data: &[u8], off: usize) -> Option<u16> {
    let s = data.get(off..off + 2)?;
    Some(u16::from_le_bytes([s[0], s[1]]))
}

fn read_u32_le(data: &[u8], off: usize) -> Option<u32> {
    let s = data.get(off..off + 4)?;
    Some(u32::from_le_bytes([s[0], s[1], s[2], s[3]]))
}

fn read_utf16z(data: &[u8], mut off: usize) -> Option<(String, usize)> {
    let mut out = Vec::new();
    while off + 1 < data.len() {
        let ch = u16::from_le_bytes([data[off], data[off + 1]]);
        off += 2;
        if ch == 0 {
            return Some((String::from_utf16_lossy(&out), off));
        }
        out.push(ch);
        if out.len() > 260 {
            return None;
        }
    }
    None
}

fn align4(x: usize) -> usize {
    (x + 3) & !3
}

/// Extract FileVersion, ProductVersion, and size from a Windows PE executable/DLL.
pub fn get_pe_version(path: &Path) -> Value {
    let size = fs::metadata(path).map(|m| m.len()).unwrap_or(0);
    let data = match fs::read(path) {
        Ok(d) => d,
        Err(_) => {
            return json!({
                "file_version": "",
                "product_version": "",
                "size": size
            });
        }
    };

    // Scan for VS_FIXEDFILEINFO signature 0xFEEF04BD (little-endian: BD 04 EF FE)
    let sig = [0xBDu8, 0x04, 0xEF, 0xFE];
    let mut file_ver = String::new();
    let mut prod_ver = String::new();

    if let Some(pos) = data.windows(4).position(|w| w == sig) {
        if let (Some(fv_ms), Some(fv_ls), Some(pv_ms), Some(pv_ls)) = (
            read_u32_le(&data, pos + 8),
            read_u32_le(&data, pos + 12),
            read_u32_le(&data, pos + 16),
            read_u32_le(&data, pos + 20),
        ) {
            file_ver = format!(
                "{}.{}.{}.{}",
                fv_ms >> 16,
                fv_ms & 0xFFFF,
                fv_ls >> 16,
                fv_ls & 0xFFFF
            );
            prod_ver = format!(
                "{}.{}.{}.{}",
                pv_ms >> 16,
                pv_ms & 0xFFFF,
                pv_ls >> 16,
                pv_ls & 0xFFFF
            );
        }
    }

    // Fallback string lookup for ProductVersion / FileVersion inside StringFileInfo
    if file_ver.is_empty() {
        let needle: Vec<u8> = "FileVersion\0".encode_utf16().flat_map(|c| c.to_le_bytes()).collect();
        if let Some(idx) = data.windows(needle.len()).position(|w| w == needle.as_slice()) {
            let val_off = align4(idx + needle.len());
            if let Some((v, _)) = read_utf16z(&data, val_off) {
                let clean = v.trim().replace(',', ".");
                if !clean.is_empty() {
                    file_ver = clean;
                }
            }
        }
    }
    if prod_ver.is_empty() {
        let needle: Vec<u8> = "ProductVersion\0".encode_utf16().flat_map(|c| c.to_le_bytes()).collect();
        if let Some(idx) = data.windows(needle.len()).position(|w| w == needle.as_slice()) {
            let val_off = align4(idx + needle.len());
            if let Some((v, _)) = read_utf16z(&data, val_off) {
                let clean = v.trim().replace(',', ".");
                if !clean.is_empty() {
                    prod_ver = clean;
                }
            }
        }
    }

    let _ = read_u16_le; // keep helper available for future PE header inspections
    json!({
        "file_version": file_ver,
        "product_version": if prod_ver.is_empty() { file_ver.clone() } else { prod_ver },
        "size": size
    })
}
