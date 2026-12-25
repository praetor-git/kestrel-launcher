# Changelog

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
