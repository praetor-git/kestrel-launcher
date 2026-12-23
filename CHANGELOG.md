# Changelog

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
