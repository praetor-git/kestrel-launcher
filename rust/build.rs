fn main() {
    #[cfg(target_os = "windows")]
    {
        let mut res = winres::WindowsResource::new();
        if std::path::Path::new("ui/assets/kestrel.ico").exists() {
            res.set_icon("ui/assets/kestrel.ico");
        }
        res.set("ProductName", "Kestrel Launcher");
        res.set("FileDescription", "Kestrel Launcher — Native Rust Desktop Game Launcher");
        res.set("CompanyName", "Kestrel");
        res.set("LegalCopyright", "Copyright (c) Kestrel");
        res.set("FileVersion", "1.2.1.0");
        res.set("ProductVersion", "1.2.1.0");
        if let Err(e) = res.compile() {
            println!("cargo:warning=winres skipped: {}", e);
        }
    }
}
