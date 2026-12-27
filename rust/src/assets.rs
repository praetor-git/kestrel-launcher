//! Compile-time embedded UI assets (incl. i18n.js & bundled Vazirmatn Persian fonts).

pub fn get_ui_asset(path: &str) -> Option<(&'static [u8], &'static str)> {
    let clean = path.trim_start_matches('/');
    let key = if clean.is_empty() { "index.html" } else { clean };
    match key {
        "index.html" => Some((include_bytes!("../ui/index.html"), "text/html; charset=utf-8")),
        "styles.css" => Some((include_bytes!("../ui/styles.css"), "text/css; charset=utf-8")),
        "icons.js" => Some((include_bytes!("../ui/icons.js"), "application/javascript; charset=utf-8")),
        "i18n.js" => Some((include_bytes!("../ui/i18n.js"), "application/javascript; charset=utf-8")),
        "app.js" => Some((include_bytes!("../ui/app.js"), "application/javascript; charset=utf-8")),
        "assets/kestrel.ico" => Some((include_bytes!("../ui/assets/kestrel.ico"), "image/x-icon")),
        "assets/kestrel_mark.png" => Some((include_bytes!("../ui/assets/kestrel_mark.png"), "image/png")),
        "assets/kestrel_banner.png" => Some((include_bytes!("../ui/assets/kestrel_banner.png"), "image/png")),
        "assets/fonts/Vazirmatn-Regular.woff2" => Some((include_bytes!("../ui/assets/fonts/Vazirmatn-Regular.woff2"), "font/woff2")),
        "assets/fonts/Vazirmatn-Medium.woff2" => Some((include_bytes!("../ui/assets/fonts/Vazirmatn-Medium.woff2"), "font/woff2")),
        "assets/fonts/Vazirmatn-SemiBold.woff2" => Some((include_bytes!("../ui/assets/fonts/Vazirmatn-SemiBold.woff2"), "font/woff2")),
        "assets/fonts/Vazirmatn-Bold.woff2" => Some((include_bytes!("../ui/assets/fonts/Vazirmatn-Bold.woff2"), "font/woff2")),
        _ => None,
    }
}
