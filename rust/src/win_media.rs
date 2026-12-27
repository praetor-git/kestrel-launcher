//! Native Windows clipboard bitmap copy (arboard + image) and Windows Open With app chooser.

use serde_json::{json, Value};
use std::borrow::Cow;
use std::path::Path;
use std::process::Command;

const SUPPORTED_IMG_EXTS: &[&str] = &["png", "jpg", "jpeg", "webp", "bmp", "gif"];

pub fn copy_image_to_clipboard(file_path: &str) -> Value {
    let p = Path::new(file_path);
    if !p.is_file() {
        return json!({"ok": false, "error": "Image file not found."});
    }
    let ext = p
        .extension()
        .and_then(|e| e.to_str())
        .map(|s| s.to_lowercase())
        .unwrap_or_default();
    if !SUPPORTED_IMG_EXTS.contains(&ext.as_str()) {
        return json!({"ok": false, "error": format!("Unsupported image format: .{}", ext)});
    }
    let img = match image::open(p) {
        Ok(i) => i.to_rgba8(),
        Err(e) => return json!({"ok": false, "error": format!("Could not decode image: {}", e)}),
    };
    let (w, h) = img.dimensions();
    let mut cb = match arboard::Clipboard::new() {
        Ok(c) => c,
        Err(e) => return json!({"ok": false, "error": format!("Clipboard unavailable: {}", e)}),
    };
    let data = arboard::ImageData {
        width: w as usize,
        height: h as usize,
        bytes: Cow::Owned(img.into_raw()),
    };
    match cb.set_image(data) {
        Ok(_) => json!({"ok": true}),
        Err(e) => json!({"ok": false, "error": format!("Clipboard copy failed: {}", e)}),
    }
}

pub fn open_with_chooser(file_path: &str) -> Value {
    let p = Path::new(file_path);
    if !p.is_file() {
        return json!({"ok": false, "error": "File not found."});
    }
    let ow = Path::new(r"C:\Windows\System32\OpenWith.exe");
    let res = if ow.is_file() {
        Command::new(ow).arg(p).spawn()
    } else {
        Command::new("rundll32.exe")
            .args(["shell32.dll,OpenAs_RunDLL", &p.to_string_lossy()])
            .spawn()
    };
    match res {
        Ok(_) => json!({"ok": true}),
        Err(e) => json!({"ok": false, "error": format!("Could not open app chooser: {}", e)}),
    }
}
