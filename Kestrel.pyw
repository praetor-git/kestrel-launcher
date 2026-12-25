"""Kestrel Launcher — Borderless resizable desktop entry point."""

from __future__ import annotations

import logging
import mimetypes
import socket
import sys
import threading
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import webview

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from core.api import LauncherAPI  # noqa: E402
from core.media import get_or_build_thumbnail, resolve_media_token  # noqa: E402
from core.storage import COVERS_DIR, LOGS_DIR, RANKING_ASSETS_DIR, Storage  # noqa: E402

UI_DIR = APP_DIR / "ui"
ICON_PATH = UI_DIR / "assets" / "kestrel.ico"
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("font/woff", ".woff")


def _setup_logging() -> None:
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=str(LOGS_DIR / "app.log"),
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            encoding="utf-8",
        )
    except Exception:
        pass


class _LauncherHTTPHandler(SimpleHTTPRequestHandler):
    """Serves ui/ static assets, /covers/, and /ranking_assets/ cleanly on 127.0.0.1."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(UI_DIR), **kwargs)

    def log_message(self, format: str, *args) -> None:  # silence console noise
        pass

    def _serve_from_dir(self, base_dir: Path, rel_encoded: str) -> bool:
        rel = urllib.parse.unquote(rel_encoded)
        target = (base_dir / rel).resolve()
        if str(target).startswith(str(base_dir.resolve())) and target.is_file():
            st = target.stat()
            last_mod = self.date_time_string(st.st_mtime)
            if self.headers.get("If-Modified-Since") == last_mod:
                self.send_response(304)
                self.send_header("Cache-Control", "max-age=3600")
                self.end_headers()
                return True
            ctype, _ = mimetypes.guess_type(str(target))
            try:
                self.send_response(200)
                self.send_header("Content-Type", ctype or "application/octet-stream")
                self.send_header("Content-Length", str(st.st_size))
                self.send_header("Last-Modified", last_mod)
                self.send_header("Cache-Control", "max-age=3600")
                self.end_headers()
                with target.open("rb") as f:
                    while True:
                        chunk = f.read(256 * 1024)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            return True
        return False

    def _serve_file_ranged(self, target: Path, cache_max_age: int = 3600) -> None:
        """Serve full file or HTTP 206 Partial Content Range response for instant video seeking."""
        ctype, _ = mimetypes.guess_type(str(target))
        ctype = ctype or "application/octet-stream"
        size = target.stat().st_size
        range_hdr = self.headers.get("Range")
        if range_hdr and range_hdr.startswith("bytes="):
            try:
                spec = range_hdr[6:].split(",")[0].strip()
                s_str, e_str = spec.split("-", 1)
                start = int(s_str) if s_str else 0
                end = int(e_str) if e_str else min(size - 1, start + 4 * 1024 * 1024 - 1)
                start = max(0, min(start, size - 1))
                end = max(start, min(end, size - 1))
                length = end - start + 1
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(length))
                self.send_header("Cache-Control", f"max-age={cache_max_age}")
                self.end_headers()
                with target.open("rb") as f:
                    f.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = f.read(min(256 * 1024, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                return
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                return
            except Exception:
                pass
        try:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", f"max-age={cache_max_age}")
            self.end_headers()
            with target.open("rb") as f:
                while True:
                    chunk = f.read(256 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/covers/"):
            if not self._serve_from_dir(COVERS_DIR, parsed.path[len("/covers/"):]):
                self.send_error(404)
            return
        if parsed.path.startswith("/ranking_assets/"):
            if not self._serve_from_dir(RANKING_ASSETS_DIR, parsed.path[len("/ranking_assets/"):]):
                self.send_error(404)
            return
        if parsed.path.startswith("/media_thumb/"):
            tok = parsed.path[len("/media_thumb/"):].split("?")[0]
            thumb = get_or_build_thumbnail(tok)
            if thumb and thumb.is_file():
                self._serve_file_ranged(thumb, cache_max_age=86400)
            else:
                self.send_error(404)
            return
        if parsed.path.startswith("/media/"):
            tok = parsed.path[len("/media/"):].split("?")[0]
            target = resolve_media_token(tok)
            if target and target.is_file():
                self._serve_file_ranged(target, cache_max_age=3600)
            else:
                self.send_error(404)
            return
        return super().do_GET()


def _start_local_server() -> tuple[ThreadingHTTPServer, int]:
    # Bind strictly to loopback on an ephemeral port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = ThreadingHTTPServer(("127.0.0.1", port), _LauncherHTTPHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, port


def _sanitize_initial_geometry(win_cfg: dict) -> tuple[int, int, int | None, int | None]:
    """Ensure saved window coordinates are visible on a connected display."""
    width = max(880, int(win_cfg.get("width", 1340) or 1340))
    height = max(560, int(win_cfg.get("height", 840) or 840))
    x = win_cfg.get("x")
    y = win_cfg.get("y")
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        return width, height, None, None
    ix, iy = int(x), int(y)
    # Reject minimized / obviously off-screen coordinates
    if ix < -5000 or iy < -5000:
        return width, height, None, None
    try:
        import clr  # noqa: F401
        clr.AddReference("System.Windows.Forms")
        import System.Windows.Forms as WinForms
        screens = list(WinForms.Screen.AllScreens)
        # Keep window only if at least its titlebar center sits inside some screen's WorkingArea
        probe_x = ix + min(width, 400) // 2
        probe_y = iy + 24
        for s in screens:
            wa = s.WorkingArea
            if wa.X <= probe_x <= wa.X + wa.Width and wa.Y <= probe_y <= wa.Y + wa.Height:
                clamped_w = min(width, wa.Width)
                clamped_h = min(height, wa.Height)
                clamped_x = max(wa.X, min(ix, wa.X + wa.Width - 200))
                clamped_y = max(wa.Y, min(iy, wa.Y + wa.Height - 100))
                return clamped_w, clamped_h, clamped_x, clamped_y
        # Otherwise center cleanly on primary monitor
        wa = WinForms.Screen.PrimaryScreen.WorkingArea
        cw = min(width, wa.Width - 40)
        ch = min(height, wa.Height - 40)
        return cw, ch, wa.X + (wa.Width - cw) // 2, wa.Y + (wa.Height - ch) // 2
    except Exception:
        return width, height, max(0, ix), max(0, iy)


def main() -> None:
    _setup_logging()
    storage = Storage()
    server, port = _start_local_server()
    api = LauncherAPI(storage, port)

    settings = storage.get_settings()
    win_cfg = settings.get("window", {})
    width, height, x, y = _sanitize_initial_geometry(win_cfg)

    theme_bg = {
        "obsidian": "#0c0e13",
        "ember": "#110c0a",
        "graphite": "#131315",
        "emerald": "#0a110e",
        "oled": "#000000",
        "arctic": "#f1f4f9",
        "paper": "#f6f2ea",
        "matcha": "#f1f5ef",
        "solarized": "#fdf6e3",
        "sakura": "#f9f5f7",
    }.get(settings.get("theme", "obsidian"), "#0c0e13")

    window = webview.create_window(
        title="Kestrel Launcher",
        url=f"http://127.0.0.1:{port}/index.html",
        js_api=api,
        width=width,
        height=height,
        x=x,
        y=y,
        min_size=(880, 560),
        resizable=True,
        frameless=True,
        easy_drag=False,
        shadow=True,
        background_color=theme_bg,
        text_select=True,
    )
    api.bind_window(window)

    def _on_closing() -> None:
        api.win_save_geometry()

    window.events.closing += _on_closing

    start_kwargs = {"gui": "edgechromium", "debug": False}
    if ICON_PATH.is_file():
        start_kwargs["icon"] = str(ICON_PATH)

    try:
        webview.start(**start_kwargs)
    finally:
        api.win_dispose_tray()
        server.shutdown()


if __name__ == "__main__":
    main()
