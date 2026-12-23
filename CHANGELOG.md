# Changelog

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
