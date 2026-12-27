<p align="center">
  <img src="ui/assets/kestrel_banner.png" alt="Kestrel Launcher" width="100%" />
</p>

<h1 align="center">Kestrel Launcher</h1>

<p align="center">
  A fast, modern Windows desktop launcher for local DRM-free games with automatic save backups, PlayStation-style trophies, unified OptiScaler &amp; DLSS preset management, Unreal Engine tweaking, cloud sync, media gallery integration, and rankings.
</p>

<p align="center">
  <a href="https://github.com/praetor-git/kestrel-launcher/releases/latest"><strong>Download v1.2.1 (Python &amp; Rust Beta)</strong></a>
  &middot;
  <a href="#features">Features</a>
  &middot;
  <a href="#installation">Installation</a>
  &middot;
  <a href="#running-from-source">Run from Source</a>
  &middot;
  <a href="CHANGELOG.md">Changelog</a>
</p>

---

## Features

### Library & Experience
- **English & Persian (فارسی — RTL)** support with bundled offline `Vazirmatn` fonts, expanded translations, full right-to-left layout mirroring, and instant switching in Settings.
- **Big Picture / Controller Mode** (`F11` or topbar gamepad button) using the native Gamepad API (Xbox/XInput, DualSense, Switch Pro).
- **Can I Run It?** sidebar section with detailed hardware specs, **relative** online ratings (incl. **Ray Tracing** & **Path Tracing**), and approximate FPS estimates for installed & Steam online titles.
- **Per-Game Launch Profiles** and **Playtime & Crash Watchdog** with recovery shortcuts.
- **Hidden Taskbar Tray** support with a close prompt & **Remember my choice** option.
- **Modern borderless resizable UI** powered by `pywebview` (Microsoft Edge WebView2) with smooth high-refresh-rate scrolling, mouse back/forward navigation, and responsive full-screen hero layouts.
- **Simple & Detailed modes** with a first-run onboarding wizard (mode + theme selection).
- **10 themes** (5 dark, 5 light) with gradients and optional adaptive accents extracted from game cover art:
  - Dark: `obsidian`, `ember`, `graphite`, `emerald`, `oled`
  - Light: `arctic`, `paper`, `matcha`, `solarized`, `sakura`
- **Smart DRM-free game scanning** with automatic executable ranking and game engine detection.
- **Automatic cover art & genre fetching** from Steam Store (incl. hashed CDN fallback), Epic Games Store (1200×1600 vertical covers for exclusives like Alan Wake 2), GOG, optional SteamGridDB, and Wikipedia fallback and auto-sorting into editable/removable sidebar folders.
- **Playtime & play history tracking** using `psutil` child-process monitoring, plus break reminders and optional minimize-on-launch / restore-on-exit.
- **Tier Lists & Top 10 Maker** with lag-free on-demand pools (no default library dump), **Search Series / Genre / Year** online (e.g. `resident evil` or `racing 2022` via Steam & GOG), and a **From Library** checklist picker.
- **Clear Build Indicator** (`Python` / `Rust`) shown in the sidebar footer, Settings header, About card, Onboarding wizard, and Command Palette.
- **Python & Native Rust Beta Builds** can be installed side-by-side with separate Desktop shortcuts (`Kestrel Launcher (Python)` and `Kestrel Launcher (Rust)`).
- **Nexus Mods shortcut** per game with slug resolution and curated overrides.

### Saves & Cloud Sync
- **Automatic save path discovery** across common locations including `Users/Public/Documents`, `AppData`, `Saved Games`, and `Documents/My Games`.
- **SHA-256 deduplicated `.zip` backups** on game launch and exit with configurable retention and one-click restore.
- **Cloud Sync** for saves, achievements, library, play history, covers, rankings, and optional DLSS Vault DLLs:
  - Local cloud-synced folders (Google Drive for Desktop, OneDrive, Dropbox, or any custom folder)
  - Direct **Google Drive API** integration via OAuth 2.0 PKCE (`drive.file` least-privilege scope; bring your own OAuth client credentials)

### PlayStation-Style Trophy System
- Sync achievement schemas, icons, and descriptions from Steam's keyless API (optional Steam Web API key supported as fallback).
- Automatic DRM-free emulator achievement detection (Goldberg, CODEX, RUNE, FLT, TENOKE, etc.) plus manual tracking.
- Trophy unlock popups and optional sound notifications.

### Performance & Visual Tweaking
- **Unified OptiScaler & DLSS Studio**:
  - Detect installed DLSS / NGX / Streamline versions per game and read PE version metadata natively.
  - Manage a local **DLSS DLL Vault** (with download support, safe swap, and revert/backup).
  - Fetch, download, install, update, and cleanly uninstall **OptiScaler** releases (including DLSS 5 / Neural Rendering forks and optional FSR4-on-NVIDIA toggle) with manifest tracking and INI editing.
  - Override DLSS Super Resolution model presets & per-preset resolution scale, Frame Generation (FG) and Ray Reconstruction (RR) presets and multipliers.
- **Unreal Engine 4/5 Tweaker** inspired by Ultra+ Manager (`Engine.ini` / `CustomSettings.ini`) with cached hardware detection for preset recommendations.
- **Universal Post-Processing Config Editor** for locating game config files and toggling post-processing options (including **Chromatic Aberration**).

### Captures & Media Gallery
- Scans your `Videos\NVIDIA` and `Captures` folders and displays supported screenshots and video clips per game (with HTTP 206 ranged streaming for smooth video playback).
- Built-in thumbnail generation, direct **Copy Image to Clipboard**, and **Open With** Windows app chooser.

### Updates & Data Safety
- Direct **GitHub Page**, **Releases**, and **Report an Issue** links inside **Settings → About**, preconfigured for in-app updates from `praetor-git/kestrel-launcher`.
- Installed builds separate user data (`%LOCALAPPDATA%\Kestrel Launcher\data`) from application files so updates never overwrite saves, covers, or settings.
- In-app updater supporting HTTPS JSON manifests, GitHub Releases, and local `.exe` / `.zip` update packages (with SHA-256 verification and automatic pre-update safety snapshots).

---

## Installation

### Option 1 — Standalone Windows Installers (Recommended)

Choose either the **Python** build or the **Native Rust Beta** build (both can be installed side-by-side with separate shortcuts and share `%LOCALAPPDATA%\Kestrel Launcher\data`):

| Build | Installer | Size | Host RAM | Installer Size |
|---|---|---:|---:|---:|
| **Python v1.2.1** (stable) | `Kestrel-Launcher-Setup-1.2.1.exe` | ~42 MB extracted | ~118 MB | **15.75 MB** |
| **Rust v1.2.1-beta** (native) | `Kestrel-Launcher-Rust-Setup-1.2.1-beta.exe` | ~9.5 MB extracted | ~39 MB | **4.92 MB** |

1. Download your preferred installer from the [Releases](https://github.com/praetor-git/kestrel-launcher/releases/latest) page.
2. Run the installer and follow the setup wizard (includes options for Desktop and Start Menu shortcuts).
3. Launch **Kestrel Launcher** — no separate Python or 7-Zip installation is required.

> **Benchmark highlights (Rust v1.2.1-beta vs Python v1.2.0):** **3.2× smaller** installer, **4.4× smaller** installed footprint (`7` files vs `1,064`), **3× lower** launcher host RAM (`39 MB` vs `118 MB`), **2.47 ms** `get_bootstrap` median (`94` games), **28 ms** cold / **1.12 ms** warm Trophy Case scan (vs `1,068 ms` uncached in Python), and **1.05 ms** cold hardware detection (vs `27.1 ms`).

> **Requirements:** Windows 10 or Windows 11 (64-bit) and [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/en-us/microsoft-edge/webview2/) (pre-installed on Windows 11 and most Windows 10 systems).

### Option 2 — Running from Source

#### Prerequisites
- **Windows 10/11**
- **Python 3.10+** (tested on Python 3.14.3)
- **Microsoft Edge WebView2 Runtime**

#### Setup
```powershell
git clone https://github.com/praetor-git/kestrel-launcher.git
cd kestrel-launcher
pip install -r requirements.txt
```

#### Launch
- Double-click **`Launch Kestrel.bat`**, or run:
  ```powershell
  pythonw Kestrel.pyw
  ```

To keep all app data next to the project folder (portable mode), create an empty file named `portable.flag` in the root directory.

---

## Project Structure

```text
kestrel-launcher/
├── Kestrel.pyw        # Borderless pywebview entry point & local HTTP asset server
├── Launch Kestrel.bat     # Portable Windows launcher script
├── requirements.txt       # Python runtime dependencies
├── core/
│   ├── api.py             # pywebview JS <-> Python API bridge & Win32 window controls
│   ├── storage.py         # Atomic JSON storage, path resolution & default settings
│   ├── scanner.py         # Game folder scanner, exe ranker & engine detector
│   ├── launcher.py        # Game launcher & psutil child-process playtime tracker
│   ├── saves.py           # Save path discovery & deduplicated zip backups
│   ├── cloud_sync.py      # Cloud folder sync & Google Drive OAuth 2.0 PKCE
│   ├── achievements.py    # PlayStation-style trophy system & Steam schema sync
│   ├── hltb.py            # Completion-time tracker (browser HLTB link + manual entry)
│   ├── ranking_search.py  # Keyless Steam & GOG series/genre/year search for Tier Lists
│   ├── covers.py          # Multi-source cover art fetcher & accent color extractor
│   ├── genres.py          # Automatic game genre & metadata fetcher
│   ├── nexus.py           # Nexus Mods slug resolver
│   ├── optiscaler.py      # OptiScaler release downloader, installer & INI manager
│   ├── dlss_manager.py    # DLSS/NGX/Streamline scanner, vault & preset overrides
│   ├── pe_info.py         # Native Windows PE version metadata reader
│   ├── perf_estimator.py  # Relative hardware rating (incl. RT/PT) & game estimator
│   ├── hardware.py        # Cached hardware detection for UE preset recommendations
│   ├── ue_tweaker.py      # Unreal Engine 4/5 INI tweaker
│   ├── config_fx.py       # Universal post-processing config editor
│   ├── media.py           # NVIDIA / Captures media scanner & thumbnails
│   ├── win_media.py       # Windows clipboard image copy & Open With chooser
│   └── updater.py         # In-app updater (manifest, GitHub Releases, local packages)
└── ui/
    ├── index.html
    ├── styles.css         # 10 gradient themes & responsive layouts
    ├── icons.js
    ├── i18n.js            # English & Persian (RTL) translations
    ├── app.js
    └── assets/            # Kestrel branding, icon & offline Vazirmatn fonts
rust/                      # Native Rust beta rewrite (tao + wry WebView2 + tiny_http)
├── Cargo.toml
├── build.rs
└── src/                   # Full v1.2.1 backend parity + Win32 tray & system proxy support
```

---

## Data Storage & Privacy

- **Installed mode** (`installed.flag` present): `%LOCALAPPDATA%\Kestrel Launcher\data`
- **Portable mode** (`portable.flag` present): `./data`
- **Source checkout with existing `./data/library.json`**: uses `./data`
- No telemetry or tracking is included. Optional API keys (SteamGridDB, Steam Web API) and Google Drive OAuth credentials are entered by the user and stored locally only.

---

## Third-Party Credits & Notes

- OptiScaler, NVIDIA DLSS DLLs, and third-party mods are **not** bundled; Kestrel helps you inspect, configure, or download releases from their official sources.
- The standalone Windows installer bundles **7-Zip** (`7z.exe` / `7z.dll`) strictly for extracting `.7z` archives (such as OptiScaler releases).
- Game metadata, covers, and achievement schemas are fetched from public APIs (Steam Store, GOG, optional SteamGridDB) and Nexus Mods links point to their respective game pages.

---

## License

Licensed under the [MIT License](LICENSE).
