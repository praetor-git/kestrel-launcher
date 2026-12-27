# Changelog

## v1.2.1 — Native Rust Beta, Lag-Free Tier List Search, Trophy & Scroll Fixes, Runtime Badge & Elevation Support

### Added
- **Native Rust Beta Build (`rust/`):** Full v1.2.1 feature parity in a self-contained **4.92 MB** installer (`Kestrel-Launcher-Rust-Setup-1.2.1-beta.exe`, `9.50 MB` extracted / `7` files) with dedicated WebView2 data directory (`data/webview2`), panic hook + `app.log` diagnostics, native Win32 system tray icon (`Shell_NotifyIconW`), separate Desktop shortcut (`Kestrel Launcher (Rust)`), and `KestrelLauncherRust` uninstall entry for clean side-by-side use alongside Python.
- **Tier List Series / Genre / Year Online Search (`core/ranking_search.py`, `rust/src/ranking_search.rs`):**
  - **No default library dump:** Tier List pool now starts empty and lag-free instead of rendering all library covers at once.
  - **Search Series / Genre** modal pulls franchises (e.g. `resident evil` → 29–30 games) from Steam (`category1=998`, games only) and exact genre + release-year matches (e.g. `racing 2022`) from GOG Catalog v1, with thumbnail checklists and Select All / Clear.
  - **From Library** checklist modal lets you pick only the installed games you want to rank.
- **Clear Build / Runtime Indicator:** Added `Python` / `Rust Beta Build` badges to the sidebar footer, Settings header, Software Updates card, About card, Onboarding wizard, and Command Palette.

### Fixed
- **Rust WebView2 boot/click freeze (`rust/src/main.rs`):** Fixed the `Proxy` bridge trapping `prop === "then"`, which made `await waitForApi()` hang forever before `bindChrome()` and `renderMain()` could run. Also added `/favicon.ico` serving and path-traversal guards on `/covers/` and `/ranking_assets/`.
- **Rust Trophy Case crash (`rust/src/achievements.rs`):** Added missing `total_counts`, `platinum_earned`, `earned_points`, `synced`, `appid`, `emulator_label`, `total_games_with_trophies`, and `recent` fields matching Python's schema.
- **Windows system proxy support in Rust (`rust/src/ranking_search.rs`):** Added `build_http_client()` reading `HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings` so GOG, Steam, Epic, and hardware DB requests work seamlessly behind Windows proxies.
- **`Hades II` / `\Ship\` vs `\Release\` exe scanning (`core/scanner.py`, `rust/src/scanner.rs`):** Prioritized `\Ship\` folders over `\Release\` and ranked title-token matches before file size (fixes picking `Release\Hades2.exe` or `Ship\F10.exe` instead of `Ship\Hades2.exe`).
- **`RUNASADMIN` / Error `740` elevation fallback (`core/launcher.py`, `rust/src/launcher.rs`):** Automatically falls back to Win32 `ShellExecuteW(..., "runas", ...)` when launching executables flagged as `RUNASADMIN` in Windows `AppCompatFlags\Layers`, and tracks elevated processes via `sysinfo`.

### Performance & Scroll Optimizations
- **Rust backend:** Parallelized `get_trophy_profile` with Rayon + 15s cache (`64.66 ms` → `28.41 ms` cold / `1.12 ms` warm on 94 games), added 10s `file_exists_cache` + zero-clone `Storage::with_library()` (`get_bootstrap` `9.16 ms` → `2.47 ms`, 16× burst `44.4 ms` → `20.5 ms`), expanded HTTP workers (`4 → 8`), zero-copy static asset responses, immutable cache headers, pooled `reqwest` clients, and pre-compiled `Lazy<Regex>` patterns.
- **UI scrolling (Rust & Python):** Added `loading="lazy" decoding="async"`, CSS `contain: layout style paint`, `content-visibility: auto`, lighter resting tile shadows, and optimized `attachSmoothWheel` (bypassing redundant `getComputedStyle` DOM walks and caching `maxY`) for smoother high-refresh scrolling in Tier List & Trophy Case.

## v1.2.0 — Improved Cover Art, Bundled Vazirmatn Persian Font, HLTB Tracking & Debloated Build

### Fixed & Improved
- **Cover art fetching (`core/covers.py`):**
  - Added **Epic Games Store** public catalog lookup (`1200×1600` tall box art + wide hero art) — fixes exclusives like **Alan Wake 2**.
  - Added **title similarity filtering** so unrelated DLC results (e.g. *Beat Saber* tracks) are never chosen.
  - Added **Steam `appdetails` hashed URL fallback** when legacy `/library_600x900` / `/header.jpg` return 404 — fixes **Halo: Campaign Evolved** (`2806050`) and newer titles.
  - Added last-resort **Wikipedia REST summary** fallback with proper app User-Agent.
- **Debloated standalone installer:** Shrunk `Kestrel-Launcher-Setup-1.2.0.exe` from **24.28 MB → 16.02 MB** (~34% smaller) by stripping 383 redundant `.pyc` files, unused `PIL/_avif.cp314-win_amd64.pyd`, and unused `sqlite3.dll`, using max DEFLATE compression with zero lost features.

### Added
- **Bundled `Vazirmatn` Persian font & expanded translations:** Added offline `Vazirmatn` `.woff2` font files (400/500/600/700) in `ui/assets/fonts/` with `.woff2` MIME serving in `Kestrel.pyw`, and expanded `ui/i18n.js` across Backups/Cloud, Stats, Tier List/Top 10, DLSS/OptiScaler Studio, UE Tweaker, Post-FX, Media, Trophies, and Onboarding.
- **HowLongToBeat / Completion Tracking (`core/hltb.py`):** Added Main Story / Main + Extras / Completionist progress tracking in Game Detail → Overview with **Search on HLTB** browser link and manual entry (since `howlongtobeat.com` gates automated HTTP requests behind a Fastly browser challenge).

## v1.1.2 — Persian (RTL), Can I Run It? + RT/PT Ratings, Tray, Launch Profiles & Big Picture

### Added
- **Persian (فارسی) & RTL support:** Added `ui/i18n.js` (275 translations + safe `MutationObserver` pass preserving code/paths/game names), comprehensive `html[dir="rtl"]` layout mirroring in `ui/styles.css`, Persian font stack (`Vazirmatn`/`IRANSans`/`Segoe UI`/`Tahoma`), and instant language switcher in **Settings → Interface Mode & Language**.
- **Can I Run It? sidebar section:** Dedicated view combining detailed detected hardware specs, relative online hardware rating, **Ray Tracing & Path Tracing** capability ratings, and the installed + Steam online game performance estimator.
- **Hidden Taskbar Tray & Close Prompt:** Native WinForms `NotifyIcon` tray icon with double-click restore, right-click menu (**Open** / **Exit**), and a close confirmation modal with **Remember my choice** (editable in Settings → **When Closing Window**).
- **Per-Game Launch Profiles:** Create, edit, delete, and launch named profiles per game (custom exe, args, working directory, Run as Admin) with a quick selector beside **Play**.
- **Playtime & Crash Watchdog:** Detects short non-zero exits (`<30s`, excluding user **Stop**) and opens a recovery modal with shortcuts to game folder, app log, OptiScaler & DLSS, saves/backups, and bug reporting.
- **Controller / Big Picture Navigation:** Native Gamepad API navigation (`F11` or topbar button) with focus ring, larger cards/typography, and bottom controller hint bar.
- **Bug Reports & Feedback:** Pre-filled GitHub Issue composer inside **Settings → About** with automatic Windows username path scrubbing.
- **Achievement Date Sorting & Manual Distinction:** Sort trophies by Date Acquired (Newest/Oldest), Rarity, Earned, or Name; manually unlocked trophies render with a distinct amber dashed style and `Manual` pill.
- **Detailed Hardware Specs:** Expanded GPU driver info, secondary GPUs, display resolution/Hz/monitors, CPU base clock, RAM availability, friendly Windows 10/11 build, and all fixed drives.

### Changed & Cleaned Up
- Added explicit experimental warning note for **FSR 4 on NVIDIA (RTX)** clarifying it typically produces worse image quality than native DLSS.
- Renamed `Antigravity.pyw` → `Kestrel.pyw`, updated `Launch Kestrel.bat` to be portable, and removed legacy unused files.

## v1.0.1 — Crisp Hover Covers, GitHub Links & Bugfixes

### Fixed
- **Cover art hover blur:** Removed CSS `perspective(900px)`, mouse-tracking 3D `rotateX`/`rotateY` tilt, and double `scale(...)` transforms on game cards (`.game-card`, `.card-art img`), hero posters (`.hero-poster`), tier-list tiles (`.rank-tile`), and media gallery thumbnails (`.media-thumb img`) so artwork stays pixel-sharp on hover in Chromium/WebView2.
- **Duplicate CSS rules:** Merged duplicate `.game-card` / `.game-card:hover` declarations in `ui/styles.css`.
- **Update check flush bug:** Clicking **Check for Updates** in Settings now saves any unsaved edits in the channel, GitHub repo, or manifest URL fields before checking.
- **Settings re-render race:** Passed navigation token (`tok`) on all `renderSettingsView` refresh callbacks (theme switch, media folder add/remove, hardware re-detect).
- **ZIP updater validation:** Added `antigravity.pyw` to accepted entry names in `core/updater.py`.

### Added
- **GitHub & About links:** Added **GitHub Page**, **Releases**, and **Report an Issue** buttons inside Settings → About with a custom GitHub icon.
- **Default update repository:** Preconfigured `update_github_repo` to `praetor-git/kestrel-launcher` and exposed `repo_url` / `repo_slug` via `get_bootstrap()` and `get_app_info()`.
- **Startup update check:** Wired the `auto_check_updates` setting to perform a quiet background check 3.5 seconds after launch and notify only when a newer release is available.

## v1.0.0 — Initial Release (Python)

First public release of **Kestrel Launcher**, built with Python + `pywebview` (Edge WebView2).

### Highlights
- Borderless resizable desktop UI with Simple & Detailed modes, first-run onboarding wizard, 10 gradient themes (5 dark, 5 light), adaptive cover-art accents, mouse back/forward navigation, and high-refresh-rate scrolling.
- Smart DRM-free game scanning, executable ranking, engine detection, automatic cover art (Steam/GOG/optional SteamGridDB), and genre-based folder auto-sorting with editable/removable sidebar folders.
- Automatic save path discovery (including `Users/Public/Documents`) and SHA-256 deduplicated `.zip` backups on launch/exit with retention limits and one-click restore.
- PlayStation-style Trophy System with Steam schema sync, DRM-free emulator detection, manual tracking, popups, and optional sound.
- Unified **OptiScaler & DLSS Studio** with DLSS/NGX/Streamline version inspection, DLL vault & swap/revert, SR model & resolution scale overrides per preset, FG/RR preset & multiplier controls, FSR4-for-NVIDIA option, and in-app OptiScaler release downloader/installer (`.zip` / `.7z` with bundled 7-Zip in the installer).
- Ultra+ Manager-inspired Unreal Engine 4/5 INI tweaker and universal post-processing config editor (including Chromatic Aberration).
- Cloud Sync via local cloud folders (Google Drive for Desktop, OneDrive, Dropbox, custom) or direct Google Drive OAuth 2.0 PKCE.
- Integrated NVIDIA & Captures media gallery (HTTP 206 ranged playback, thumbnails, clipboard copy, Windows Open With chooser).
- Tier Lists & Top 10 Maker, Nexus Mods game links, playtime tracking, and play history.
- Independent Windows installer (`Kestrel-Launcher-Setup-1.0.0.exe`) with Desktop/Start Menu shortcuts, uninstaller, separated `%LOCALAPPDATA%\Kestrel Launcher\data` storage, and seamless upgrade support (`--silent --upgrade`).
- Removed duplicate top-bar Library button, cleaned legacy unused assets, added safety-center empty-dir guards, throttled process sweeps, backup stats TTL caching, and debounced search.
