"""pywebview JS API bridge exposing all Kestrel Launcher capabilities + Win32 borderless window controls."""

from __future__ import annotations

import logging
import base64
import ctypes
from ctypes import wintypes
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import uuid
import webbrowser
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import webview

from .ranking_search import search_ranking_catalog as _search_ranking_catalog
from .achievements import (
    add_custom_goal,
    delete_custom_goal,
    get_game_achievements,
    get_trophy_profile,
    import_trophy_list_json,
    link_progress_file,
    sync_achievements_for_game,
    toggle_custom_goal,
    toggle_manual_achievement,
)
from .cloud_sync import (
    cloud_pull,
    cloud_push,
    cloud_smart_sync,
    gdrive_sign_in,
    gdrive_sign_out,
    get_cloud_status,
    restore_local_snapshot,
)
from .config_fx import (
    apply_post_fx_changes,
    discover_config_files,
    read_raw_config,
    restore_config_backup,
    save_raw_config,
    scan_post_processing,
)
from .covers import (
    apply_cover_candidate,
    fetch_cover_art,
    search_cover_candidates,
    set_local_cover,
    set_url_cover,
)
from .dlss_manager import (
    apply_game_presets,
    download_dlss_swapper_dll,
    export_dlss_indicator_reg,
    fetch_dlss_swapper_manifest,
    import_dll_to_vault,
    remove_from_vault,
    replace_game_dll,
    revert_game_dll,
    scan_game_dlss,
)
from .genres import fetch_game_genres
from .hardware import get_hardware_info
from .launcher import GameLauncher
from .media import scan_game_media
from .nexus import resolve_nexus_url
from .optiscaler import (
    apply_scale_overrides,
    apply_unified_studio,
    download_optiscaler_release,
    fetch_optiscaler_releases,
    find_7z_exe,
    get_optiscaler_status,
    inspect_optiscaler_source,
    install_optiscaler,
    remove_optiscaler,
    save_optiscaler_ini,
)
from .saves import (
    browse_public_documents_saves,
    create_backup,
    delete_backup,
    discover_save_paths,
    get_total_backup_stats,
    list_backups,
    restore_backup,
    toggle_pin_backup,
    update_backup_note,
)
from .scanner import analyze_game_folder, clean_game_title, detect_engine, extract_steam_appid, find_game_executables, scan_library_root
from .hltb import fetch_hltb_estimate
from .perf_estimator import estimate_game_performance, rate_hardware, search_online_titles
from .storage import APP_NAME, APP_REPO_SLUG, APP_REPO_URL, APP_ROOT, APP_VERSION, BACKUPS_DIR, COVERS_DIR, DATA_DIR, DLSS_VAULT_DIR, LOGS_DIR, OPTISCALER_VAULT_DIR, RANKING_ASSETS_DIR, Storage
from .updater import apply_local_update_package, check_for_updates, download_and_apply_update
from .win_media import copy_image_to_clipboard, open_with_chooser

# Win32 constants & properly-typed 64-bit safe function bindings
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
SM_SWAPBUTTON = 23
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_DONOTROUND = 1
DWMWCP_ROUND = 2

_log = logging.getLogger("kestrel.api")

if os.name == "nt":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

    class _POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    class _RECT(ctypes.Structure):
        _fields_ = [
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG),
        ]

    _user32.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
    _user32.GetCursorPos.restype = wintypes.BOOL
    _user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(_RECT)]
    _user32.GetWindowRect.restype = wintypes.BOOL
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32.GetAsyncKeyState.restype = ctypes.c_short
    _user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    _user32.GetSystemMetrics.restype = ctypes.c_int
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.IsIconic.restype = wintypes.BOOL
    _user32.GetDpiForWindow.argtypes = [wintypes.HWND]
    _user32.GetDpiForWindow.restype = wintypes.UINT
    _dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    _dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long

LIGHT_THEMES = {"arctic", "paper", "matcha", "solarized", "sakura"}
THEME_BG_HEX = {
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
}


def _get_cursor_pos() -> tuple[int, int]:
    pt = _POINT()
    _user32.GetCursorPos(ctypes.byref(pt))
    return int(pt.x), int(pt.y)


def _get_window_rect(hwnd: int) -> tuple[int, int, int, int]:
    rc = _RECT()
    _user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rc))
    return int(rc.left), int(rc.top), int(rc.right - rc.left), int(rc.bottom - rc.top)


def _set_window_pos(hwnd: int, x: int, y: int, w: int, h: int) -> None:
    _user32.SetWindowPos(
        wintypes.HWND(hwnd),
        None,
        int(x),
        int(y),
        int(w),
        int(h),
        SWP_NOZORDER | SWP_NOACTIVATE,
    )


def _is_primary_button_down() -> bool:
    """Respect Windows SM_SWAPBUTTON (critical for left-handed swapped mouse buttons!)."""
    swapped = bool(_user32.GetSystemMetrics(SM_SWAPBUTTON))
    vk = VK_RBUTTON if swapped else VK_LBUTTON
    return bool(_user32.GetAsyncKeyState(vk) & 0x8000)


def _is_minimized(hwnd: int) -> bool:
    return bool(os.name == "nt" and hwnd and _user32.IsIconic(wintypes.HWND(hwnd)))


def _set_dwm_attr(hwnd: int, attr: int, val: int) -> None:
    if os.name != "nt" or not hwnd:
        return
    try:
        v = ctypes.c_int(val)
        _dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass


def _set_corner_pref(hwnd: int, rounded: bool) -> None:
    _set_dwm_attr(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND if rounded else DWMWCP_DONOTROUND)


class LauncherAPI:
    """Exposed as window.pywebview.api inside the WebView2 UI."""

    def __init__(self, storage: Storage, port: int) -> None:
        self._storage = storage
        self._port = port
        self._window: webview.Window | None = None
        self._launcher = GameLauncher(storage, on_event=self._handle_launcher_event)
        self._is_maximized = False
        self._restore_bounds: tuple[int, int, int, int] | None = None
        self._drag_lock = threading.Lock()
        self._drag_token = 0
        self._drag_active = False
        self._events_lock = threading.Lock()
        self._pending_events: list[dict[str, Any]] = []

    def bind_window(self, window: webview.Window) -> None:
        self._window = window

    def _hwnd(self) -> int:
        if not self._window or not getattr(self._window, "native", None):
            return 0
        try:
            return int(self._window.native.Handle.ToInt64())
        except Exception:
            try:
                return int(self._window.native.Handle.ToInt32())
            except Exception:
                return 0

    def _push_js_event(self, payload: dict[str, Any]) -> None:
        with self._events_lock:
            self._pending_events.append(payload)
        if self._window:
            try:
                js = f"window.__agEvent && window.__agEvent({json.dumps(payload)});"
                self._window.evaluate_js(js)
            except Exception:
                pass

    def _handle_launcher_event(self, event: dict[str, Any]) -> None:
        settings = self._storage.get_settings()
        if event.get("type") == "game_started" and settings.get("minimize_on_launch"):
            try:
                if self._window:
                    self._window.minimize()
            except Exception:
                pass
        elif event.get("type") == "game_exited":
            if settings.get("restore_on_exit"):
                try:
                    if self._window:
                        self._window.restore()
                except Exception:
                    pass
            # Optional background Cloud Sync after game exits & post-exit backup completes
            if (settings.get("cloud_sync") or {}).get("auto_sync"):
                def _bg_sync() -> None:
                    res = cloud_push(self._storage)
                    if res.get("ok"):
                        self._push_js_event({"type": "toast", "level": "info", "message": "Auto-synced saves & stats to cloud."})
                    else:
                        self._push_js_event({"type": "toast", "level": "error", "message": f"Cloud auto-sync failed: {res.get('error', '')}"})
                threading.Thread(target=_bg_sync, daemon=True).start()
        self._push_js_event(event)

    def _media_url(self, local_path: str) -> str:
        if not local_path:
            return ""
        try:
            rel = Path(local_path).resolve().relative_to(COVERS_DIR.resolve())
            parts = [urllib.parse.quote(p) for p in rel.parts]
            mtime = int(Path(local_path).stat().st_mtime)
            return f"http://127.0.0.1:{self._port}/covers/{'/'.join(parts)}?v={mtime}"
        except Exception:
            return ""

    def _decorate_game(self, g: dict[str, Any]) -> dict[str, Any]:
        out = dict(g)
        out["cover_url"] = self._media_url(g.get("cover_path", ""))
        out["hero_url"] = self._media_url(g.get("hero_path", ""))
        out["logo_url"] = self._media_url(g.get("logo_path", ""))
        out["is_running"] = self._launcher.is_running(g["id"])
        return out

    # ==========================================================
    # Window Controls (Ultra-smooth Win32 GetCursorPos + SetWindowPos)
    # Works 100% reliably with WebView2 child HWND at full monitor Hz!
    # ==========================================================
    def _apply_theme_chrome(self, theme_id: str) -> None:
        hwnd = self._hwnd()
        is_dark = theme_id not in LIGHT_THEMES
        _set_dwm_attr(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, 1 if is_dark else 0)
        if self._window and getattr(self._window, "native", None):
            try:
                from System.Drawing import ColorTranslator
                from System import Action
                form = self._window.native
                hex_c = THEME_BG_HEX.get(theme_id, "#0c0e13")
                def _paint() -> None:
                    form.BackColor = ColorTranslator.FromHtml(hex_c)
                form.Invoke(Action(_paint))
            except Exception:
                pass

    def log_client_error(self, source: str, message: str, detail: str = "") -> dict[str, Any]:
        _log.error("[JS:%s] %s | %s", source, message, detail[:2000])
        return {"ok": True}

    def _safe_restore_rect(self) -> tuple[int, int, int, int]:
        if self._restore_bounds and self._restore_bounds[2] >= 880 and self._restore_bounds[3] >= 560:
            return self._restore_bounds
        try:
            import clr  # noqa: F401
            from System.Windows.Forms import Screen
            form = self._window.native if self._window else None
            wa = (Screen.FromHandle(form.Handle) if form else Screen.PrimaryScreen).WorkingArea
            rw = min(1340, max(880, wa.Width - 120))
            rh = min(840, max(560, wa.Height - 100))
            return (wa.X + (wa.Width - rw) // 2, wa.Y + (wa.Height - rh) // 2, rw, rh)
        except Exception:
            return (120, 80, 1280, 760)

    def _clamp_window_onscreen(self) -> None:
        hwnd = self._hwnd()
        if not hwnd or not self._window or not getattr(self._window, "native", None):
            return
        try:
            from System.Windows.Forms import Screen
            form = self._window.native
            x, y, w, h = _get_window_rect(hwnd)
            if x < -5000 or y < -5000:
                rx, ry, rw, rh = self._safe_restore_rect()
                _set_window_pos(hwnd, rx, ry, rw, rh)
                return
            wa = Screen.FromHandle(form.Handle).WorkingArea
            nw = min(max(880, w), wa.Width)
            nh = min(max(560, h), wa.Height)
            nx = max(wa.X, min(x, wa.X + wa.Width - 200))
            ny = max(wa.Y, min(y, wa.Y + wa.Height - 100))
            if (nx, ny, nw, nh) != (x, y, w, h):
                _set_window_pos(hwnd, nx, ny, nw, nh)
        except Exception as exc:
            _log.warning("clamp onscreen failed: %s", exc)

    def win_init_chrome(self) -> dict[str, Any]:
        hwnd = self._hwnd()
        _set_corner_pref(hwnd, rounded=True)
        settings = self._storage.get_settings()
        self._apply_theme_chrome(settings.get("theme", "obsidian"))
        ico_path = Path(__file__).resolve().parent.parent / "ui" / "assets" / "kestrel.ico"
        if ico_path.is_file() and self._window and getattr(self._window, "native", None):
            try:
                from System import Action
                from System.Drawing import Icon
                form = self._window.native
                def _set_ico() -> None:
                    form.Icon = Icon(str(ico_path))
                form.Invoke(Action(_set_ico))
            except Exception as exc:
                _log.warning("set icon failed: %s", exc)
        win_cfg = settings.get("window", {})
        if win_cfg.get("maximized") and not self._is_maximized:
            self.win_toggle_maximize()
        else:
            self._clamp_window_onscreen()
        return {"ok": True, "maximized": self._is_maximized}

    def win_set_theme_chrome(self, theme_id: str) -> dict[str, Any]:
        self._apply_theme_chrome(theme_id)
        return {"ok": True}

    def win_stop_drag(self) -> dict[str, Any]:
        with self._drag_lock:
            self._drag_active = False
            self._drag_token += 1
        return {"ok": True}

    def _run_drag_loop(self, token: int) -> None:
        """High-refresh native cursor-polling move loop supporting swapped mouse buttons & WebView2."""
        hwnd = self._hwnd()
        if not hwnd:
            return
        start_cx, start_cy = _get_cursor_pos()
        start_wx, start_wy, ww, wh = _get_window_rect(hwnd)

        # If dragging while maximized, smoothly un-maximize keeping cursor proportional on titlebar
        if self._is_maximized:
            _rx, _ry, rw, rh = self._safe_restore_rect()
            ratio_x = max(0.15, min(0.85, (start_cx - start_wx) / max(1, ww)))
            new_x = int(start_cx - rw * ratio_x)
            new_y = int(max(0, start_cy - 20))
            _set_window_pos(hwnd, new_x, new_y, rw, rh)
            _set_corner_pref(hwnd, rounded=True)
            self._is_maximized = False
            start_wx, start_wy, ww, wh = new_x, new_y, rw, rh
            self._push_js_event({"type": "window_state", "maximized": False})

        winmm = getattr(ctypes.windll, "winmm", None)
        if winmm:
            try:
                winmm.timeBeginPeriod(1)
            except Exception:
                pass
        last_pos = (start_wx, start_wy)
        started_at = time.monotonic()
        try:
            while True:
                with self._drag_lock:
                    if not self._drag_active or self._drag_token != token:
                        break
                # Short 60ms grace window so fast clicks / touchpad tap-drags register smoothly
                if not _is_primary_button_down() and (time.monotonic() - started_at) > 0.06:
                    break
                cx, cy = _get_cursor_pos()
                nx = start_wx + (cx - start_cx)
                ny = start_wy + (cy - start_cy)
                if (nx, ny) != last_pos:
                    _set_window_pos(hwnd, nx, ny, ww, wh)
                    last_pos = (nx, ny)
                time.sleep(0.004)
        except Exception as exc:
            _log.exception("drag loop error: %s", exc)
        finally:
            if winmm:
                try:
                    winmm.timeEndPeriod(1)
                except Exception:
                    pass
            with self._drag_lock:
                if self._drag_token == token:
                    self._drag_active = False

    def win_start_drag(self) -> dict[str, Any]:
        if os.name != "nt":
            return {"ok": False}
        with self._drag_lock:
            self._drag_token += 1
            tok = self._drag_token
            self._drag_active = True
        threading.Thread(target=self._run_drag_loop, args=(tok,), daemon=True).start()
        return {"ok": True}

    def _run_resize_loop(self, edge: str, token: int) -> None:
        """High-refresh native 8-edge resize loop supporting swapped mouse buttons & WebView2."""
        hwnd = self._hwnd()
        if not hwnd:
            return
        start_cx, start_cy = _get_cursor_pos()
        sx, sy, sw, sh = _get_window_rect(hwnd)
        scale = 1.0
        try:
            scale = max(1.0, _user32.GetDpiForWindow(wintypes.HWND(hwnd)) / 96.0)
        except Exception:
            pass
        min_w = int(880 * scale)
        min_h = int(560 * scale)

        winmm = getattr(ctypes.windll, "winmm", None)
        if winmm:
            try:
                winmm.timeBeginPeriod(1)
            except Exception:
                pass
        last_rect = (sx, sy, sw, sh)
        started_at = time.monotonic()
        try:
            while True:
                with self._drag_lock:
                    if not self._drag_active or self._drag_token != token:
                        break
                if not _is_primary_button_down() and (time.monotonic() - started_at) > 0.06:
                    break
                cx, cy = _get_cursor_pos()
                dx = cx - start_cx
                dy = cy - start_cy
                nx, ny, nw, nh = sx, sy, sw, sh
                if "e" in edge:
                    nw = max(min_w, sw + dx)
                if "s" in edge:
                    nh = max(min_h, sh + dy)
                if "w" in edge:
                    nw = max(min_w, sw - dx)
                    nx = sx + (sw - nw)
                if "n" in edge:
                    nh = max(min_h, sh - dy)
                    ny = sy + (sh - nh)
                cur_rect = (nx, ny, nw, nh)
                if cur_rect != last_rect:
                    _set_window_pos(hwnd, nx, ny, nw, nh)
                    last_rect = cur_rect
                time.sleep(0.004)
        except Exception as exc:
            _log.exception("resize loop error: %s", exc)
        finally:
            if winmm:
                try:
                    winmm.timeEndPeriod(1)
                except Exception:
                    pass
            with self._drag_lock:
                if self._drag_token == token:
                    self._drag_active = False

    def win_start_resize(self, edge: str) -> dict[str, Any]:
        if os.name != "nt" or self._is_maximized:
            return {"ok": False}
        e = (edge or "").lower()
        if e not in {"n", "s", "e", "w", "nw", "ne", "sw", "se"}:
            return {"ok": False}
        with self._drag_lock:
            self._drag_token += 1
            tok = self._drag_token
            self._drag_active = True
        threading.Thread(target=self._run_resize_loop, args=(e, tok), daemon=True).start()
        return {"ok": True}

    def win_toggle_maximize(self) -> dict[str, Any]:
        if not self._window or not getattr(self._window, "native", None):
            return {"ok": False, "maximized": False}
        form = self._window.native
        hwnd = self._hwnd()

        def _do() -> None:
            try:
                import clr  # noqa: F401
                from System.Windows.Forms import Screen

                if not self._is_maximized:
                    rect = _get_window_rect(hwnd)
                    if rect[0] > -5000 and rect[2] >= 880:
                        self._restore_bounds = rect
                    wa = Screen.FromHandle(form.Handle).WorkingArea
                    _set_window_pos(hwnd, wa.X, wa.Y, wa.Width, wa.Height)
                    self._is_maximized = True
                    _set_corner_pref(hwnd, rounded=False)
                else:
                    rx, ry, rw, rh = self._safe_restore_rect()
                    _set_window_pos(hwnd, rx, ry, rw, rh)
                    self._is_maximized = False
                    _set_corner_pref(hwnd, rounded=True)
            except Exception as exc:
                _log.exception("maximize toggle error: %s", exc)
                if not self._is_maximized:
                    self._window.maximize()
                    self._is_maximized = True
                else:
                    self._window.restore()
                    self._is_maximized = False

        try:
            from System import Action
            form.Invoke(Action(_do))
        except Exception:
            _do()
        self._push_js_event({"type": "window_state", "maximized": self._is_maximized})
        return {"ok": True, "maximized": self._is_maximized}

    def win_minimize(self) -> dict[str, Any]:
        if self._window:
            self._window.minimize()
        return {"ok": True}

    def win_save_geometry(self) -> None:
        hwnd = self._hwnd()
        if not hwnd or not self._window or not getattr(self._window, "native", None):
            return
        try:
            if _is_minimized(hwnd):
                return
            form = self._window.native
            scale = float(getattr(form, "_scale", 1.0) or 1.0)
            if self._is_maximized and self._restore_bounds:
                rx, ry, rw, rh = self._restore_bounds
            else:
                rx, ry, rw, rh = _get_window_rect(hwnd)
            if rx < -5000 or ry < -5000 or rw < 400 or rh < 300:
                return
            self._storage.update_settings({
                "window": {
                    "x": int(rx / scale),
                    "y": int(ry / scale),
                    "width": max(880, int(rw / scale)),
                    "height": max(560, int(rh / scale)),
                    "maximized": self._is_maximized,
                }
            })
        except Exception as exc:
            _log.warning("save geometry failed: %s", exc)

    def _ensure_tray_icon(self) -> None:
        if getattr(self, "_tray_icon", None) is not None:
            return
        if not self._window or not getattr(self._window, "native", None) or os.name != "nt":
            return
        try:
            import clr  # noqa: F401
            clr.AddReference("System.Windows.Forms")
            clr.AddReference("System.Drawing")
            from System import Action, EventHandler
            import System.Drawing as Drawing
            import System.Windows.Forms as WinForms

            form = self._window.native

            def _create() -> None:
                if getattr(self, "_tray_icon", None) is not None:
                    return
                ni = WinForms.NotifyIcon()
                ico_path = APP_ROOT / "ui" / "assets" / "kestrel.ico"
                try:
                    ni.Icon = Drawing.Icon(str(ico_path)) if ico_path.is_file() else Drawing.SystemIcons.Application
                except Exception:
                    ni.Icon = Drawing.SystemIcons.Application
                ni.Text = f"{APP_NAME} Launcher"
                menu = WinForms.ContextMenuStrip()
                open_item = WinForms.ToolStripMenuItem(f"Open {APP_NAME} Launcher")
                open_item.Click += EventHandler(lambda s, e: self.win_restore_from_tray())
                exit_item = WinForms.ToolStripMenuItem("Exit Completely")
                exit_item.Click += EventHandler(lambda s, e: self.win_close())
                menu.Items.Add(open_item)
                menu.Items.Add(WinForms.ToolStripSeparator())
                menu.Items.Add(exit_item)
                ni.ContextMenuStrip = menu
                ni.DoubleClick += EventHandler(lambda s, e: self.win_restore_from_tray())
                ni.Visible = True
                self._tray_icon = ni
                self._tray_menu = menu

            form.BeginInvoke(Action(_create))
        except Exception as exc:
            _log.warning("Could not create tray icon: %s", exc)

    def win_dispose_tray(self) -> None:
        ni = getattr(self, "_tray_icon", None)
        if ni is None:
            return
        self._tray_icon = None
        try:
            form = self._window.native if self._window else None
            if form is not None:
                from System import Action

                def _cleanup() -> None:
                    try:
                        ni.Visible = False
                        ni.Dispose()
                    except Exception:
                        pass

                if getattr(form, "InvokeRequired", False):
                    form.Invoke(Action(_cleanup))
                else:
                    _cleanup()
            else:
                ni.Visible = False
                ni.Dispose()
        except Exception:
            pass

    def win_hide_to_tray(self) -> dict[str, Any]:
        self.win_save_geometry()
        if not self._window or not getattr(self._window, "native", None) or os.name != "nt":
            return self.win_minimize()
        try:
            from System import Action
            self._ensure_tray_icon()
            form = self._window.native

            def _hide() -> None:
                form.ShowInTaskbar = False
                form.Hide()

            form.BeginInvoke(Action(_hide))
            return {"ok": True, "tray": True}
        except Exception as exc:
            _log.warning("hide_to_tray failed: %s", exc)
            return self.win_minimize()

    def win_restore_from_tray(self) -> dict[str, Any]:
        if not self._window or not getattr(self._window, "native", None) or os.name != "nt":
            return {"ok": False}
        try:
            from System import Action
            import System.Windows.Forms as WinForms
            form = self._window.native

            def _show() -> None:
                form.ShowInTaskbar = True
                form.Show()
                if form.WindowState == WinForms.FormWindowState.Minimized:
                    form.WindowState = WinForms.FormWindowState.Normal
                form.Activate()
                self.win_dispose_tray()

            form.BeginInvoke(Action(_show))
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def win_close(self) -> dict[str, Any]:
        self.win_save_geometry()
        self.win_dispose_tray()
        if self._window:
            self._window.destroy()
        return {"ok": True}

    # ==========================================================
    # Native File / Folder Dialogs & OS Actions
    # ==========================================================
    def pick_file(self, title: str = "Select file", file_types: list[str] | None = None) -> str:
        if not self._window:
            return ""
        fts = tuple(file_types) if file_types else ("All files (*.*)",)
        res = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False, file_types=fts)
        return str(res[0]) if res else ""

    def pick_folder(self, title: str = "Select folder") -> str:
        if not self._window:
            return ""
        res = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return str(res[0]) if res else ""

    def pick_save_file(self, default_name: str = "export.json", file_types: list[str] | None = None) -> str:
        if not self._window:
            return ""
        fts = tuple(file_types) if file_types else ("All files (*.*)",)
        res = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename=default_name, file_types=fts)
        if not res:
            return ""
        return str(res[0]) if isinstance(res, (list, tuple)) else str(res)

    def open_in_explorer(self, path: str) -> dict[str, Any]:
        if not path:
            return {"ok": False, "error": "Empty path."}
        p = Path(path)
        if not p.exists():
            return {"ok": False, "error": f"Path does not exist: {path}"}
        try:
            if p.is_file() and os.name == "nt":
                subprocess.Popen(["explorer", "/select,", str(p)])
            else:
                os.startfile(str(p))  # type: ignore[attr-defined]
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_url(self, url: str) -> dict[str, Any]:
        if not url or not url.startswith(("http://", "https://")):
            return {"ok": False, "error": "Invalid URL."}
        webbrowser.open(url)
        return {"ok": True}

    def copy_to_clipboard(self, text: str) -> dict[str, Any]:
        try:
            import pyperclip
            pyperclip.copy(text)
            return {"ok": True}
        except Exception:
            return {"ok": False}

    # ==========================================================
    # Bootstrap / State / Settings
    # ==========================================================
    def get_bootstrap(self) -> dict[str, Any]:
        lib = self._storage.get_library()
        games = [self._decorate_game(g) for g in lib["games"]]
        return {
            "app_name": APP_NAME,
            "app_version": APP_VERSION,
            "runtime": "python",
            "repo_slug": APP_REPO_SLUG,
            "repo_url": APP_REPO_URL,
            "settings": lib["settings"],
            "games": games,
            "collections": lib["collections"],
            "collection_colors": lib.get("collection_colors", {}),
            "running": self._launcher.get_running_games(),
            "backup_stats": get_total_backup_stats(),
            "dlss_vault": lib["dlss_vault"],
            "optiscaler_packages": lib["optiscaler_packages"],
            "rankings": self._storage.get_rankings(),
        }

    def get_game_record(self, game_id: str) -> dict[str, Any] | None:
        g = self._storage.get_game(game_id)
        return self._decorate_game(g) if g else None

    def get_dlss_vault(self) -> list[dict[str, Any]]:
        return self._storage.get_dlss_vault()

    def get_rankings(self) -> dict[str, Any]:
        return self._storage.get_rankings()

    def save_rankings(self, rankings: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "rankings": self._storage.set_rankings(rankings)}

    def search_ranking_catalog(self, query: str = "", genre: str = "", year: str = "") -> dict[str, Any]:
        return _search_ranking_catalog(query=query, genre=genre, year=year)

    def pick_custom_ranking_image(self) -> dict[str, Any]:
        path = self.pick_file("Select image for entry", ["Images (*.png;*.jpg;*.jpeg;*.webp)", "All files (*.*)"])
        if not path:
            return {"ok": False, "cancelled": True}
        src = Path(path)
        if not src.is_file():
            return {"ok": False, "error": "File not found."}
        RANKING_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
        ext = src.suffix.lower() if src.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} else ".png"
        fname = f"item_{uuid.uuid4().hex[:10]}{ext}"
        dest = RANKING_ASSETS_DIR / fname
        shutil.copy2(src, dest)
        return {"ok": True, "image_url": f"http://127.0.0.1:{self._port}/ranking_assets/{fname}"}

    def save_png_export(self, data_url: str, default_name: str = "kestrel_ranking.png") -> dict[str, Any]:
        if not data_url or "," not in data_url:
            return {"ok": False, "error": "Invalid image data."}
        safe = "".join(c for c in default_name if c not in r'\/:*?"<>|').strip() or "kestrel_ranking.png"
        if not safe.lower().endswith(".png"):
            safe += ".png"
        dest = self.pick_save_file(safe, ["PNG Image (*.png)", "All files (*.*)"])
        if not dest:
            return {"ok": False, "cancelled": True}
        try:
            b64 = data_url.split(",", 1)[1]
            raw = base64.b64decode(b64)
            Path(dest).write_bytes(raw)
            return {"ok": True, "path": dest}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def get_hardware(self, force: bool = False) -> dict[str, Any]:
        return get_hardware_info(force_refresh=force)

    def rate_hardware(self, force_online: bool = False) -> dict[str, Any]:
        hw = get_hardware_info(force_refresh=False)
        return rate_hardware(hw, force_online=force_online)

    def search_perf_titles(self, query: str) -> list[dict[str, Any]]:
        return search_online_titles(query)

    def estimate_game_perf(
        self,
        game_id: str = "",
        title: str = "",
        appid: str = "",
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        hw = get_hardware_info(force_refresh=False)
        eng = ""
        installed = False
        if game_id:
            g = self._storage.get_game(game_id)
            if g:
                title = title or str(g.get("title") or "")
                appid = appid or str(g.get("steam_appid") or "")
                eng = str(g.get("engine") or "")
                installed = True
        if not title and not appid:
            return {"ok": False, "error": "Enter a game title or select an installed game."}
        return estimate_game_performance(
            hw,
            title=title,
            appid=appid,
            engine=eng,
            installed=installed,
            force_refresh=force_refresh,
        )

    def build_bug_report(
        self,
        kind: str = "bug",
        summary: str = "",
        details: str = "",
        include_hw: bool = True,
        include_logs: bool = True,
    ) -> dict[str, Any]:
        """Build a privacy-sanitized bug report or feedback payload + pre-filled GitHub Issue URL."""
        import urllib.parse

        def _scrub(text: str) -> str:
            t = str(text or "")
            t = re.sub(r"(?i)([A-Z]:\\Users\\)[^\\/\s]+", r"\1<user>", t)
            t = re.sub(r"(?i)(/home/)[^/\s]+", r"\1<user>", t)
            return t

        is_feedback = str(kind).lower() == "feedback"
        label = "feedback" if is_feedback else "bug"
        clean_title = summary.strip() or ("Feature idea / feedback" if is_feedback else "Bug report")
        title_prefix = "[Feedback] " if is_feedback else "[Bug] "
        full_title = title_prefix + clean_title

        sections = [
            f"### {'Feedback / Suggestion' if is_feedback else 'Description'}",
            _scrub(details.strip() or "(Describe what happened or what you'd like to see.)"),
            "",
            "### App Info",
            f"- **Version:** `v{APP_VERSION}` (Python)",
            f"- **Mode:** `{'installed' if (APP_ROOT / 'installed.flag').is_file() else 'source/portable'}`",
        ]
        if include_hw:
            hw = get_hardware_info(force_refresh=False)
            gpu = hw.get("gpu") or {}
            disp = hw.get("display") or {}
            sections.extend([
                f"- **OS:** {hw.get('os', 'Unknown')}",
                f"- **GPU:** {gpu.get('name', 'Unknown')} ({gpu.get('vram_gb', '?')} GB VRAM, Driver {gpu.get('driver_version') or 'n/a'})",
                f"- **CPU:** {hw.get('cpu', 'Unknown')} ({hw.get('cpu_cores', '?')}C/{hw.get('cpu_threads', '?')}T)",
                f"- **RAM:** {hw.get('ram_gb', '?')} GB",
            ])
            if disp.get("resolution"):
                hz = f" @ {disp['refresh_hz']}Hz" if disp.get("refresh_hz") else ""
                sections.append(f"- **Display:** {disp['resolution']}{hz}")

        if include_logs and not is_feedback:
            log_path = LOGS_DIR / "app.log"
            if log_path.is_file():
                try:
                    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-25:]
                    if lines:
                        scrubbed_log = _scrub("\n".join(lines))[-1600:]
                        sections.extend(["", "### Recent Log Excerpt (sanitized)", "```text", scrubbed_log, "```"])
                except Exception:
                    pass

        body_md = "\n".join(sections)
        url_body = body_md[:4500]
        params = urllib.parse.urlencode({
            "title": full_title[:180],
            "body": url_body,
            "labels": label,
        })
        issue_url = f"{APP_REPO_URL}/issues/new?{params}"
        return {
            "ok": True,
            "title": full_title,
            "body": body_md,
            "issue_url": issue_url,
        }

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        updated = self._storage.update_settings(patch)
        if "theme" in patch:
            self._apply_theme_chrome(str(patch["theme"]))
        return updated

    def get_running_games(self) -> list[dict[str, Any]]:
        return self._launcher.get_running_games()

    def poll_events(self) -> list[dict[str, Any]]:
        with self._events_lock:
            out = list(self._pending_events)
            self._pending_events.clear()
        return out

    # ==========================================================
    # Games CRUD & Library Scanning
    # ==========================================================
    def add_game_from_exe(self, exe_path: str = "") -> dict[str, Any]:
        path = exe_path or self.pick_file("Select game executable", ["Executables (*.exe)", "All files (*.*)"])
        if not path:
            return {"ok": False, "cancelled": True}
        ep = Path(path)
        if not ep.is_file():
            return {"ok": False, "error": "Executable not found."}
        if self._storage.find_game_by_exe(str(ep)):
            return {"ok": False, "error": "This game is already in your library."}

        # Smart install dir heuristic (if exe is in Binaries/Win64, go up to project root!)
        install_dir = ep.parent
        parts_low = [p.lower() for p in ep.parts]
        if "binaries" in parts_low:
            b_idx = len(ep.parts) - 1 - parts_low[::-1].index("binaries")
            if b_idx >= 2:
                # Could be <Game>/<Project>/Binaries/Win64
                proj_root = Path(*ep.parts[:b_idx])
                if (proj_root.parent / "Engine").is_dir():
                    install_dir = proj_root.parent
                else:
                    install_dir = proj_root
        elif ep.parent.name.lower() in {"x64", "x64_dx12", "win64", "bin"} and ep.parent.parent.is_dir():
            install_dir = ep.parent.parent
            if install_dir.name.lower() == "bin" and install_dir.parent.is_dir():
                install_dir = install_dir.parent

        engine, engine_ver, bin_dir = detect_engine(install_dir, ep)
        title = clean_game_title(install_dir.name if install_dir != ep.parent else ep.stem)
        appid = extract_steam_appid(install_dir)
        nx = resolve_nexus_url(title, verify_online=False)

        record = self._storage.make_game_record(
            title=title,
            exe_path=str(ep),
            install_dir=str(install_dir),
            engine=engine,
            engine_version=engine_ver,
            steam_appid=appid,
            nexus_slug=nx["slug"],
            binary_dir=bin_dir,
        )
        # Auto-discover save paths (including Users/Public/Documents!)
        discovered = discover_save_paths(record, max_results=6)
        if discovered:
            top = [c for c in discovered if c["score"] >= 70][:3] or discovered[:1]
            record["save_paths"] = [
                {"path": c["path"], "label": c["reason"], "source": c["source"], "enabled": True}
                for c in top
            ]

        saved = self._storage.add_game(record)

        # Fetch cover art & detect DLSS in background so adding feels instant!
        threading.Thread(target=self._enrich_new_game_bg, args=(saved["id"],), daemon=True).start()
        return {"ok": True, "game": self._decorate_game(saved)}

    def add_game_from_folder(self, folder_path: str = "") -> dict[str, Any]:
        folder = folder_path or self.pick_folder("Select game installation folder")
        if not folder:
            return {"ok": False, "cancelled": True}
        info = analyze_game_folder(folder)
        if not info:
            return {"ok": False, "error": "No valid game executable found in that folder."}
        if self._storage.find_game_by_exe(info["exe_path"]):
            return {"ok": False, "error": f"{info['title']} is already in your library."}
        nx = resolve_nexus_url(info["title"], verify_online=False)
        record = self._storage.make_game_record(
            title=info["title"],
            exe_path=info["exe_path"],
            install_dir=info["install_dir"],
            engine=info["engine"],
            engine_version=info["engine_version"],
            steam_appid=info["steam_appid"],
            nexus_slug=nx["slug"],
            binary_dir=info["binary_dir"],
        )
        discovered = discover_save_paths(record, max_results=6)
        if discovered:
            top = [c for c in discovered if c["score"] >= 70][:3] or discovered[:1]
            record["save_paths"] = [
                {"path": c["path"], "label": c["reason"], "source": c["source"], "enabled": True}
                for c in top
            ]
        saved = self._storage.add_game(record)
        threading.Thread(target=self._enrich_new_game_bg, args=(saved["id"],), daemon=True).start()
        return {"ok": True, "game": self._decorate_game(saved)}

    def scan_folder_for_games(self, folder_path: str = "") -> dict[str, Any]:
        folder = folder_path or self.pick_folder("Select Games library folder to scan")
        if not folder:
            return {"ok": False, "cancelled": True}
        found = scan_library_root(folder)
        # Mark already added
        for item in found:
            item["already_added"] = bool(self._storage.find_game_by_exe(item["exe_path"]))
        # Remember scan folder
        settings = self._storage.get_settings()
        folders = list(settings.get("scan_folders", []))
        if folder not in folders:
            folders.append(folder)
            self._storage.update_settings({"scan_folders": folders})
        return {"ok": True, "folder": folder, "games": found}

    def add_scanned_games(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        added: list[dict[str, Any]] = []
        for info in items:
            exe = info.get("exe_path", "")
            if not exe or self._storage.find_game_by_exe(exe):
                continue
            title = info.get("title") or clean_game_title(Path(info.get("install_dir", exe)).name)
            nx = resolve_nexus_url(title, verify_online=False)
            record = self._storage.make_game_record(
                title=title,
                exe_path=exe,
                install_dir=info.get("install_dir", str(Path(exe).parent)),
                engine=info.get("engine", "Unknown"),
                engine_version=info.get("engine_version", ""),
                steam_appid=info.get("steam_appid", ""),
                nexus_slug=nx["slug"],
                binary_dir=info.get("binary_dir", ""),
            )
            discovered = discover_save_paths(record, max_results=5)
            if discovered:
                top = [c for c in discovered if c["score"] >= 70][:2] or discovered[:1]
                record["save_paths"] = [
                    {"path": c["path"], "label": c["reason"], "source": c["source"], "enabled": True}
                    for c in top
                ]
            saved = self._storage.add_game(record)
            added.append(self._decorate_game(saved))
            threading.Thread(target=self._enrich_new_game_bg, args=(saved["id"],), daemon=True).start()
        return {"ok": True, "added": added, "count": len(added)}

    def _enrich_new_game_bg(self, game_id: str) -> None:
        game = self._storage.get_game(game_id)
        if not game:
            return
        settings = self._storage.get_settings()
        patch: dict[str, Any] = {}

        # 1. Cover art
        if settings.get("auto_fetch_covers", True):
            res = fetch_cover_art(game, steamgriddb_api_key=settings.get("steamgriddb_api_key", ""))
            if res.get("ok"):
                patch["cover_path"] = res.get("cover_path", "")
                patch["hero_path"] = res.get("hero_path", "")
                patch["logo_path"] = res.get("logo_path", "")
                patch["accent_color"] = res.get("accent_color", "#58a6ff")
                if res.get("steam_appid") and not game.get("steam_appid"):
                    patch["steam_appid"] = res["steam_appid"]

        # 2. DLSS version scan
        dlss = scan_game_dlss(game)
        sr = next((d for d in dlss["dlls"] if d["kind"] == "sr"), None)
        if sr:
            patch["dlss_info"] = {"version": sr["file_version"], "product_version": sr["product_version"]}

        # 3. OptiScaler status check
        opti = get_optiscaler_status(game)
        if opti["installed"]:
            patch["optiscaler"] = {"installed": True, "dlss_nr": opti["has_dlss_nr"]}

        # 4. Online Genre metadata & auto-sorting
        if settings.get("auto_fetch_genres", True) and not game.get("genres"):
            gres = fetch_game_genres({**game, **patch})
            if gres.get("ok") and gres.get("genres"):
                patch["genres"] = gres["genres"]
                if gres.get("developer"):
                    patch["developer"] = gres["developer"]
                if gres.get("release_year"):
                    patch["release_year"] = gres["release_year"]
                if gres.get("short_description"):
                    patch["description"] = gres["short_description"]
                if gres.get("steam_appid") and not game.get("steam_appid"):
                    patch["steam_appid"] = gres["steam_appid"]
                # Auto-add genres to collections
                for gn in gres["genres"]:
                    self._storage.add_collection(gn)
                merged_cols = list(dict.fromkeys([*(game.get("collections") or []), *gres["genres"]]))
                patch["collections"] = merged_cols

        if patch:
            updated = self._storage.update_game(game_id, patch)
            if updated:
                self._push_js_event({"type": "game_updated", "game": self._decorate_game(updated)})

    def fetch_single_game_genres(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        gres = fetch_game_genres(game)
        if not gres.get("ok"):
            return gres
        for gn in gres["genres"]:
            self._storage.add_collection(gn)
        merged_cols = list(dict.fromkeys([*(game.get("collections") or []), *gres["genres"]]))
        patch = {
            "genres": gres["genres"],
            "collections": merged_cols,
            "developer": gres.get("developer", game.get("developer", "")),
            "release_year": gres.get("release_year", game.get("release_year", "")),
            "description": gres.get("short_description", game.get("description", "")),
        }
        if gres.get("steam_appid") and not game.get("steam_appid"):
            patch["steam_appid"] = gres["steam_appid"]
        updated = self._storage.update_game(game_id, patch)
        return {"ok": True, "genres": gres["genres"], "game": self._decorate_game(updated) if updated else None, "collections": self._storage.get_library()["collections"]}

    def auto_sort_all_genres(self, force: bool = False) -> dict[str, Any]:
        games = [g for g in self._storage.get_games() if force or not g.get("genres")]
        if not games:
            return {"ok": True, "queued": 0, "message": "All games already have genres."}

        def _worker() -> None:
            sorted_count = 0
            for g in games:
                gres = fetch_game_genres(g)
                if gres.get("ok") and gres.get("genres"):
                    for gn in gres["genres"]:
                        self._storage.add_collection(gn)
                    merged_cols = list(dict.fromkeys([*(g.get("collections") or []), *gres["genres"]]))
                    patch = {
                        "genres": gres["genres"],
                        "collections": merged_cols,
                        "developer": gres.get("developer", g.get("developer", "")),
                        "release_year": gres.get("release_year", g.get("release_year", "")),
                        "description": gres.get("short_description", g.get("description", "")),
                    }
                    if gres.get("steam_appid") and not g.get("steam_appid"):
                        patch["steam_appid"] = gres["steam_appid"]
                    upd = self._storage.update_game(g["id"], patch)
                    if upd:
                        self._push_js_event({"type": "game_updated", "game": self._decorate_game(upd)})
                    sorted_count += 1
            self._push_js_event({
                "type": "genres_sorted",
                "count": sorted_count,
                "collections": self._storage.get_library()["collections"],
            })
            self._push_js_event({
                "type": "toast",
                "level": "success" if sorted_count else "info",
                "message": f"Sorted {sorted_count} game(s) into genre folders!" if sorted_count else "Could not fetch genres online (check connection).",
            })

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "queued": len(games)}

    def update_game(self, game_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        # Re-normalize Nexus URL if slug changed without URL
        if "nexus_slug" in patch and "nexus_url" not in patch:
            slug = str(patch["nexus_slug"]).strip()
            patch["nexus_url"] = f"https://www.nexusmods.com/{slug}/mods/" if slug else ""
        updated = self._storage.update_game(game_id, patch)
        if not updated:
            return {"ok": False, "error": "Game not found."}
        return {"ok": True, "game": self._decorate_game(updated)}

    def delete_game(self, game_id: str) -> dict[str, Any]:
        ok = self._storage.delete_game(game_id)
        return {"ok": ok}

    def list_game_executables(self, game_id: str) -> list[dict[str, Any]]:
        game = self._storage.get_game(game_id)
        if not game:
            return []
        return find_game_executables(game["install_dir"])

    def add_collection(self, name: str, color: str = "") -> list[str]:
        return self._storage.add_collection(name, color=color)

    def rename_collection(self, old_name: str, new_name: str, color: str | None = None) -> dict[str, Any]:
        return self._storage.rename_collection(old_name, new_name, color=color)

    def delete_collection(self, name: str) -> dict[str, Any]:
        return self._storage.delete_collection(name)

    def set_collection_games(self, name: str, game_ids: list[str]) -> dict[str, Any]:
        return self._storage.set_collection_games(name, game_ids)

    def create_desktop_shortcut(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        desktop = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
        safe_name = "".join(c for c in game["title"] if c not in r'\/:*?"<>|').strip() or "Game"
        bat_path = desktop / f"Launch {safe_name}.bat"
        exe = game["exe_path"]
        wd = game.get("working_dir") or str(Path(exe).parent)
        args = game.get("launch_args") or ""
        bat_path.write_text(f'@echo off\r\ncd /d "{wd}"\r\nstart "" "{exe}" {args}\r\n', encoding="utf-8")
        return {"ok": True, "path": str(bat_path)}

    # ==========================================================
    # Launch / Stop
    # ==========================================================
    def launch_game(self, game_id: str, profile_id: str = "") -> dict[str, Any]:
        return self._launcher.launch(game_id, profile_id=profile_id)

    def stop_game(self, game_id: str) -> dict[str, Any]:
        return self._launcher.stop_game(game_id)

    def save_launch_profile(self, game_id: str, profile: dict[str, Any]) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        name = str(profile.get("name") or "").strip()
        if not name:
            return {"ok": False, "error": "Profile name is required."}
        exe_path = str(profile.get("exe_path") or game.get("exe_path") or "").strip()
        profiles = list(game.get("launch_profiles") or [])
        pid = str(profile.get("id") or "").strip() or uuid.uuid4().hex[:8]
        entry = {
            "id": pid,
            "name": name[:48],
            "exe_path": exe_path,
            "launch_args": str(profile.get("launch_args") or ""),
            "working_dir": str(profile.get("working_dir") or ""),
            "run_as_admin": bool(profile.get("run_as_admin", False)),
        }
        updated_list = []
        replaced = False
        for pr in profiles:
            if str(pr.get("id") or "") == pid:
                updated_list.append(entry)
                replaced = True
            else:
                updated_list.append(pr)
        if not replaced:
            updated_list.append(entry)
        upd = self._storage.update_game(game_id, {"launch_profiles": updated_list})
        return {"ok": True, "profile": entry, "game": self._decorate_game(upd) if upd else None}

    def delete_launch_profile(self, game_id: str, profile_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        profiles = [pr for pr in (game.get("launch_profiles") or []) if str(pr.get("id") or "") != str(profile_id)]
        upd = self._storage.update_game(game_id, {"launch_profiles": profiles})
        return {"ok": True, "game": self._decorate_game(upd) if upd else None}

    # ==========================================================
    # Cover Art
    # ==========================================================
    def fetch_game_cover(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        key = self._storage.get_settings().get("steamgriddb_api_key", "")
        res = fetch_cover_art(game, steamgriddb_api_key=key)
        patch = {
            "cover_path": res.get("cover_path", ""),
            "hero_path": res.get("hero_path", ""),
            "logo_path": res.get("logo_path", ""),
            "accent_color": res.get("accent_color", "#58a6ff"),
        }
        if res.get("steam_appid") and not game.get("steam_appid"):
            patch["steam_appid"] = res["steam_appid"]
        updated = self._storage.update_game(game_id, patch)
        return {"ok": True, "source": res.get("source", ""), "game": self._decorate_game(updated) if updated else None}

    def fetch_all_missing_covers(self) -> dict[str, Any]:
        games = [g for g in self._storage.get_games() if not g.get("cover_path") or "cover_generated.png" in g.get("cover_path", "")]
        if not games:
            return {"ok": True, "queued": 0}

        def _worker() -> None:
            key = self._storage.get_settings().get("steamgriddb_api_key", "")
            done = 0
            for g in games:
                res = fetch_cover_art(g, steamgriddb_api_key=key)
                if res.get("ok"):
                    patch = {
                        "cover_path": res.get("cover_path", ""),
                        "hero_path": res.get("hero_path", ""),
                        "logo_path": res.get("logo_path", ""),
                        "accent_color": res.get("accent_color", "#58a6ff"),
                    }
                    if res.get("steam_appid") and not g.get("steam_appid"):
                        patch["steam_appid"] = res["steam_appid"]
                    upd = self._storage.update_game(g["id"], patch)
                    if upd:
                        self._push_js_event({"type": "game_updated", "game": self._decorate_game(upd)})
                done += 1
            self._push_js_event({"type": "toast", "level": "success", "message": f"Updated cover art for {done} games."})

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "queued": len(games)}

    def search_covers(self, query: str) -> list[dict[str, Any]]:
        key = self._storage.get_settings().get("steamgriddb_api_key", "")
        return search_cover_candidates(query, steamgriddb_api_key=key)

    def apply_cover_candidate(self, game_id: str, candidate: dict[str, Any]) -> dict[str, Any]:
        res = apply_cover_candidate(game_id, candidate)
        if not res["ok"]:
            return {"ok": False, "error": "Failed to download selected cover art."}
        patch = {
            "cover_path": res.get("cover_path", ""),
            "hero_path": res.get("hero_path", ""),
            "logo_path": res.get("logo_path", ""),
            "accent_color": res.get("accent_color", "#58a6ff"),
        }
        if res.get("steam_appid"):
            patch["steam_appid"] = res["steam_appid"]
        updated = self._storage.update_game(game_id, patch)
        return {"ok": True, "game": self._decorate_game(updated) if updated else None}

    def pick_local_cover(self, game_id: str, kind: str = "cover") -> dict[str, Any]:
        path = self.pick_file("Select image file", ["Images (*.png;*.jpg;*.jpeg;*.webp)", "All files (*.*)"])
        if not path:
            return {"ok": False, "cancelled": True}
        res = set_local_cover(game_id, path, kind=kind)
        if not res["ok"]:
            return res
        patch: dict[str, Any] = {f"{kind}_path": res["path"]}
        if kind == "cover" and res.get("accent_color"):
            patch["accent_color"] = res["accent_color"]
        updated = self._storage.update_game(game_id, patch)
        return {"ok": True, "game": self._decorate_game(updated) if updated else None}

    def set_url_cover(self, game_id: str, url: str, kind: str = "cover") -> dict[str, Any]:
        res = set_url_cover(game_id, url, kind=kind)
        if not res["ok"]:
            return res
        patch: dict[str, Any] = {f"{kind}_path": res["path"]}
        if kind == "cover" and res.get("accent_color"):
            patch["accent_color"] = res["accent_color"]
        updated = self._storage.update_game(game_id, patch)
        return {"ok": True, "game": self._decorate_game(updated) if updated else None}

    # ==========================================================
    # Nexus Mods
    # ==========================================================
    def open_nexus_mods(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        url = (game.get("nexus_url") or "").strip()
        if not url:
            nx = resolve_nexus_url(game["title"], verify_online=True)
            url = nx["url"]
            self._storage.update_game(game_id, {"nexus_slug": nx["slug"], "nexus_url": url})
        webbrowser.open(url)
        return {"ok": True, "url": url}

    def resolve_nexus(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        nx = resolve_nexus_url(game["title"], verify_online=True)
        updated = self._storage.update_game(game_id, {"nexus_slug": nx["slug"], "nexus_url": nx["url"]})
        return {"ok": True, **nx, "game": self._decorate_game(updated) if updated else None}

    # ==========================================================
    # Save Discovery & Backups (including Users/Public/Documents!)
    # ==========================================================
    def discover_saves(self, game_id: str) -> list[dict[str, Any]]:
        game = self._storage.get_game(game_id)
        if not game:
            return []
        return discover_save_paths(game)

    def browse_public_saves(self) -> list[dict[str, Any]]:
        return browse_public_documents_saves()

    def get_game_backups(self, game_id: str) -> list[dict[str, Any]]:
        return list_backups(game_id)

    def backup_game_now(self, game_id: str, note: str = "", force: bool = True) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        retention = int(self._storage.get_settings().get("backup_retention", 15))
        res = create_backup(game, trigger="manual", note=note, force=force, retention=retention)
        return res

    def backup_all_games(self) -> dict[str, Any]:
        games = [g for g in self._storage.get_games() if g.get("save_paths")]
        retention = int(self._storage.get_settings().get("backup_retention", 15))
        created = 0
        skipped = 0
        for g in games:
            res = create_backup(g, trigger="batch", retention=retention)
            if res.get("ok") and not res.get("skipped"):
                created += 1
            else:
                skipped += 1
        return {"ok": True, "created": created, "skipped": skipped, "stats": get_total_backup_stats()}

    def restore_game_backup(self, game_id: str, backup_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return restore_backup(game, backup_id)

    def pin_game_backup(self, game_id: str, backup_id: str) -> dict[str, Any]:
        return toggle_pin_backup(game_id, backup_id)

    def note_game_backup(self, game_id: str, backup_id: str, note: str) -> dict[str, Any]:
        return update_backup_note(game_id, backup_id, note)

    def delete_game_backup(self, game_id: str, backup_id: str) -> dict[str, Any]:
        return delete_backup(game_id, backup_id)

    # ==========================================================
    # Stats & Play History
    # ==========================================================
    def get_history(self, game_id: str | None = None, limit: int = 300) -> list[dict[str, Any]]:
        return self._storage.get_history(game_id=game_id, limit=limit)

    def get_analytics(self) -> dict[str, Any]:
        games = self._storage.get_games()
        sessions = self._storage.get_history(limit=2000)
        total_sec = sum(int(g.get("playtime_sec", 0)) for g in games)
        longest_sec = max((int(s.get("duration_sec", 0)) for s in sessions), default=0)
        avg_sec = int(sum(int(s.get("duration_sec", 0)) for s in sessions) / len(sessions)) if sessions else 0

        # Last 7 days bar chart
        today = datetime.now().date()
        day_totals: dict[str, int] = defaultdict(int)
        for s in sessions:
            dt = datetime.fromtimestamp(s.get("started_at", 0)).date()
            day_totals[dt.isoformat()] += int(s.get("duration_sec", 0))

        week_bars = []
        for i in range(6, -1, -1):
            d = today - timedelta(days=i)
            week_bars.append({
                "date": d.isoformat(),
                "label": d.strftime("%a"),
                "seconds": day_totals.get(d.isoformat(), 0),
            })

        # 84-day (12 week) heatmap
        heatmap = []
        for i in range(83, -1, -1):
            d = today - timedelta(days=i)
            heatmap.append({"date": d.isoformat(), "seconds": day_totals.get(d.isoformat(), 0)})

        # Top games by playtime
        top_games = sorted(
            [
                {
                    "id": g["id"],
                    "title": g["title"],
                    "playtime_sec": int(g.get("playtime_sec", 0)),
                    "play_count": int(g.get("play_count", 0)),
                    "accent_color": g.get("accent_color", "#58a6ff"),
                    "cover_url": self._media_url(g.get("cover_path", "")),
                }
                for g in games
            ],
            key=lambda x: x["playtime_sec"],
            reverse=True,
        )[:8]

        return {
            "total_games": len(games),
            "total_playtime_sec": total_sec,
            "total_sessions": len(sessions),
            "longest_session_sec": longest_sec,
            "avg_session_sec": avg_sec,
            "week_bars": week_bars,
            "heatmap": heatmap,
            "top_games": top_games,
            "recent_sessions": sessions[:25],
            "backup_stats": get_total_backup_stats(),
        }

    # ==========================================================
    # DLSS Version & Preset Manager + Vault
    # ==========================================================
    def scan_dlss(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"dlls": [], "presets": {}, "indicator_enabled": False, "preset_options": []}
        res = scan_game_dlss(game)
        sr = next((d for d in res["dlls"] if d["kind"] == "sr"), None)
        if sr:
            self._storage.update_game(game_id, {"dlss_info": {"version": sr["file_version"], "product_version": sr["product_version"]}})
        return res

    def import_dlss_vault(self, source_path: str = "", mode: str = "file") -> dict[str, Any]:
        if not source_path:
            if mode == "folder":
                source_path = self.pick_folder("Select folder containing DLSS DLLs")
            else:
                source_path = self.pick_file("Select DLSS DLL or Zip", ["DLL or Zip (*.dll;*.zip)", "All files (*.*)"])
        if not source_path:
            return {"ok": False, "cancelled": True}
        return import_dll_to_vault(self._storage, source_path)

    def remove_dlss_vault(self, vault_id: str) -> dict[str, Any]:
        return remove_from_vault(self._storage, vault_id)

    def replace_dlss_dll(self, game_id: str, target_dll_path: str, source_dll_path: str = "") -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        src = source_dll_path or self.pick_file("Select replacement DLL", ["DLL files (*.dll)", "All files (*.*)"])
        if not src:
            return {"ok": False, "cancelled": True}
        auto_bak = bool(self._storage.get_settings().get("dlss_auto_backup_dll", True))
        return replace_game_dll(self._storage, game, target_dll_path, src, auto_backup=auto_bak)

    def rescan_all_dlss(self) -> dict[str, Any]:
        games = list(self._storage.get_games())
        if not games:
            return {"ok": True, "queued": 0}

        def _worker() -> None:
            found_count = 0
            for g in games:
                res = scan_game_dlss(g)
                sr = next((d for d in res.get("dlls", []) if d.get("kind") == "sr"), None)
                if sr and sr.get("file_version"):
                    found_count += 1
                    self._storage.update_game(g["id"], {"dlss_info": {"version": sr["file_version"], "product_version": sr["product_version"]}})
            self._push_js_event({"type": "dlss_rescanned", "count": found_count})
            self._push_js_event({
                "type": "toast",
                "level": "success",
                "message": f"Rescanned {len(games)} games — detected DLSS in {found_count}.",
            })

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "queued": len(games)}

    def open_vault_folder(self, kind: str = "dlss") -> dict[str, Any]:
        target_map = {
            "dlss": DLSS_VAULT_DIR,
            "optiscaler": OPTISCALER_VAULT_DIR,
            "backups": BACKUPS_DIR,
            "data": DATA_DIR,
        }
        p = target_map.get(kind, DLSS_VAULT_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return self.open_in_explorer(str(p))

    def revert_dlss_dll(self, game_id: str, target_dll_path: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return revert_game_dll(self._storage, game, target_dll_path)

    def apply_dlss_presets(self, game_id: str, cfg: dict[str, Any], target: str = "auto") -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return apply_game_presets(self._storage, game, cfg, target=target)

    def export_dlss_indicator(self, enable: bool) -> dict[str, Any]:
        default_name = "Enable_DLSS_Indicator.reg" if enable else "Disable_DLSS_Indicator.reg"
        dest = self.pick_save_file(default_name, ["Registry files (*.reg)", "All files (*.*)"])
        if not dest:
            return {"ok": False, "cancelled": True}
        return export_dlss_indicator_reg(enable, dest)

    # ==========================================================
    # OptiScaler (+ DLSS 5 Neural Rendering) Manager
    # ==========================================================
    def inspect_optiscaler(self, source_path: str = "", mode: str = "file") -> dict[str, Any]:
        if not source_path:
            if mode == "folder":
                source_path = self.pick_folder("Select extracted OptiScaler folder")
            else:
                source_path = self.pick_file("Select OptiScaler zip archive", ["Zip archives (*.zip)", "All files (*.*)"])
        if not source_path:
            return {"ok": False, "cancelled": True}
        insp = inspect_optiscaler_source(source_path)
        if insp["ok"]:
            self._storage.update_settings({"optiscaler_source_path": source_path})
            # Save into packages history if new
            pkgs = self._storage.get_optiscaler_packages()
            if not any(p.get("path") == source_path for p in pkgs):
                pkgs.append({
                    "id": uuid.uuid4().hex[:8],
                    "name": insp["name"],
                    "path": source_path,
                    "has_dlss_nr": insp["has_dlss_nr"],
                    "kind": insp["kind"],
                    "added_at": time.time(),
                })
                self._storage.set_optiscaler_packages(pkgs)
        return insp

    def get_optiscaler_releases(self, force_refresh: bool = False, include_prerelease: bool = False) -> dict[str, Any]:
        return fetch_optiscaler_releases(force_refresh=force_refresh, include_prerelease=include_prerelease)

    def download_optiscaler_release(self, version: str, asset_name: str, download_url: str, size_bytes: int = 0) -> dict[str, Any]:
        return download_optiscaler_release(
            self._storage,
            version=version,
            asset_name=asset_name,
            download_url=download_url,
            expected_size=int(size_bytes or 0),
        )

    def get_optiscaler_status(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"installed": False}
        return get_optiscaler_status(game)

    def install_optiscaler(self, game_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        settings = self._storage.get_settings()
        src = payload.get("source_path") or settings.get("optiscaler_source_path", "")
        nr = payload.get("dlss_nr_path") or settings.get("dlss_nr_source_path", "")
        proxy = payload.get("proxy_dll") or settings.get("default_proxy_dll", "dxgi.dll")
        if not src:
            return {"ok": False, "error": "Please select your downloaded OptiScaler folder or .zip first."}
        opts = dict(payload.get("options", {}) or {})
        if not opts.get("overlay_key") and settings.get("opti_default_overlay_key"):
            opts["overlay_key"] = settings["opti_default_overlay_key"]
        res = install_optiscaler(self._storage, game, src, proxy_dll=proxy, dlss_nr_path=nr, options=opts)
        return res

    def remove_optiscaler(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return remove_optiscaler(self._storage, game)

    def save_optiscaler_ini(self, game_id: str, updates: dict[str, dict[str, str]] | None = None, raw_text: str | None = None) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return save_optiscaler_ini(game, updates=updates, raw_text=raw_text)

    def get_dlss_swapper_manifest(self, force_refresh: bool = False) -> dict[str, Any]:
        return fetch_dlss_swapper_manifest(self._storage, force_refresh=force_refresh)

    def download_dlss_from_swapper(
        self,
        kind: str,
        version: str,
        download_url: str,
        zip_md5: str = "",
        dll_md5: str = "",
        is_dev: bool = False,
    ) -> dict[str, Any]:
        return download_dlss_swapper_dll(
            self._storage,
            kind=kind,
            version=version,
            download_url=download_url,
            expected_zip_md5=zip_md5,
            expected_dll_md5=dll_md5,
            is_dev=is_dev,
        )

    def apply_optiscaler_scale(self, game_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return apply_scale_overrides(game, payload)

    def apply_unified_opti_dlss(self, game_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return apply_unified_studio(self._storage, game, payload)

    # ==========================================================
    # Unreal Engine Tweaker (Ultra+ Manager inspired)
    # ==========================================================
    def get_ue_info(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"found": False}
        from .ue_tweaker import find_ue_config_info
        return find_ue_config_info(game)

    def apply_ue_tweaks(self, game_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        from .ue_tweaker import apply_ue_tweaks as _apply
        return _apply(
            self._storage,
            game,
            payload.get("values", {}),
            engine_ini_path=payload.get("engine_ini_path", ""),
            set_read_only=bool(payload.get("read_only", False)),
            target_custom_ini=bool(payload.get("target_custom_ini", False)),
        )

    def restore_ue_tweaks(self, game_id: str, engine_ini_path: str = "") -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        from .ue_tweaker import restore_ue_engine_ini
        return restore_ue_engine_ini(self._storage, game, engine_ini_path=engine_ini_path)

    def toggle_ue_readonly(self, engine_ini_path: str, read_only: bool) -> dict[str, Any]:
        from .ue_tweaker import toggle_ue_readonly as _tog
        return _tog(engine_ini_path, read_only)

    # ==========================================================
    # Config Scanner & Post-Processing (Chromatic Aberration!)
    # ==========================================================
    def scan_configs_fx(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"files": [], "effects": [], "is_ue": False}
        return scan_post_processing(game)

    def apply_post_fx(self, game_id: str, effect_ids: list[str], disable: bool = True, inject_ue: bool = True) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return apply_post_fx_changes(self._storage, game, effect_ids, disable=disable, inject_ue_if_missing=inject_ue)

    def read_config_file(self, file_path: str) -> dict[str, Any]:
        return read_raw_config(file_path)

    def save_config_file(self, game_id: str, file_path: str, content: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return save_raw_config(game, file_path, content)

    def restore_config_file(self, game_id: str, file_path: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return restore_config_backup(game, file_path)

    # ==========================================================
    # Game Media (NVIDIA & Captures folders in Users\Videos)
    # ==========================================================
    def get_game_media(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"items": [], "screenshots": [], "videos": [], "counts": {"total": 0, "screenshots": 0, "videos": 0, "hdr": 0}, "matched_folders": []}
        custom_roots = self._storage.get_settings().get("media_folders", [])
        return scan_game_media(game, self._storage.get_games(), self._port, custom_roots=custom_roots)

    def delete_media_file(self, file_path: str) -> dict[str, Any]:
        if not file_path:
            return {"ok": False, "error": "Empty path."}
        p = Path(file_path).resolve()
        allowed_roots = [(Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Videos").resolve()]
        for cr in (self._storage.get_settings().get("media_folders") or []):
            if cr and Path(cr).is_dir():
                allowed_roots.append(Path(cr).resolve())
        if not any(str(p).startswith(str(r)) for r in allowed_roots):
            return {"ok": False, "error": "Safety guard: can only delete files inside your Videos or configured capture folders."}
        if not p.is_file():
            return {"ok": False, "error": "File not found."}
        try:
            p.unlink()
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def copy_image_clipboard(self, file_path: str) -> dict[str, Any]:
        return copy_image_to_clipboard(file_path)

    def open_file_with_chooser(self, file_path: str) -> dict[str, Any]:
        return open_with_chooser(file_path)

    def link_achievement_file(self, game_id: str) -> dict[str, Any]:
        src = self.pick_file("Select emulator achievement file", ["Achievement files (*.json;*.ini;*.txt)", "All files (*.*)"])
        if not src:
            return {"ok": False, "cancelled": True}
        return link_progress_file(game_id, src)

    # ==========================================================
    # Safety Center & Export/Import
    # ==========================================================
    # ==========================================================
    # PlayStation-Style Trophy System (Steam-Synced + Local)
    # ==========================================================
    def get_achievements(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "items": [], "custom": [], "total": 0, "unlocked": 0, "percent": 0, "platinum": None}
        return get_game_achievements(game)

    def sync_achievements(self, game_id: str, appid_override: str = "") -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        api_key = str(self._storage.get_settings().get("steam_api_key", "") or "")
        clean_id = str(appid_override or "").strip()
        if clean_id and clean_id.isdigit():
            self._storage.update_game(game_id, {"steam_appid": clean_id})
            game = self._storage.get_game(game_id) or game
        res = sync_achievements_for_game(game, api_key=api_key, appid_override=clean_id)
        if res.get("ok") and res.get("appid") and not game.get("steam_appid"):
            self._storage.update_game(game_id, {"steam_appid": res["appid"]})
        return res

    def sync_all_trophies(self) -> dict[str, Any]:
        games = list(self._storage.get_games())
        if not games:
            return {"ok": True, "queued": 0}
        api_key = str(self._storage.get_settings().get("steam_api_key", "") or "")

        def _worker() -> None:
            synced = 0
            for g in games:
                res = sync_achievements_for_game(g, api_key=api_key)
                if res.get("ok"):
                    synced += 1
                    if res.get("appid") and not g.get("steam_appid"):
                        self._storage.update_game(g["id"], {"steam_appid": res["appid"]})
            self._push_js_event({"type": "trophies_synced", "count": synced})
            self._push_js_event({
                "type": "toast",
                "level": "success" if synced else "info",
                "message": f"Synced trophies for {synced} game(s) from Steam!" if synced else "Could not sync any trophy lists from Steam (check connection or AppIDs).",
            })

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "queued": len(games)}

    def import_trophies_json(self, game_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        src = self.pick_file("Select Trophy / Achievement JSON", ["JSON files (*.json)", "All files (*.*)"])
        if not src:
            return {"ok": False, "cancelled": True}
        return import_trophy_list_json(game, src)

    def toggle_achievement(self, game_id: str, ach_id: str, currently_unlocked: bool) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return toggle_manual_achievement(game, ach_id, currently_unlocked)

    def add_custom_achievement(self, game_id: str, name: str, description: str = "", grade: str = "bronze") -> dict[str, Any]:
        return add_custom_goal(game_id, name, description, grade=grade)

    def toggle_custom_achievement(self, game_id: str, goal_id: str) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        return toggle_custom_goal(game, goal_id)

    def delete_custom_achievement(self, game_id: str, goal_id: str) -> dict[str, Any]:
        return delete_custom_goal(game_id, goal_id)

    def get_trophy_profile(self) -> dict[str, Any]:
        return get_trophy_profile(self._storage.get_games(), media_url_fn=self._media_url)

    def get_safety_center(self) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for g in self._storage.get_games():
            raw_dir = str(g.get("install_dir") or "").strip()
            if not raw_dir:
                continue
            bak_root = Path(raw_dir) / ".antigravity_backup"
            if not bak_root.is_dir():
                continue
            for cat in ("optiscaler", "dlss", "ue_config", "configs", "keybinds"):
                cd = bak_root / cat
                if not cd.is_dir():
                    continue
                files: list[Path] = []
                total_sz = 0
                try:
                    for f in cd.rglob("*"):
                        if f.is_file():
                            try:
                                total_sz += f.stat().st_size
                                files.append(f)
                            except OSError:
                                continue
                except OSError:
                    continue
                if files:
                    entries.append({
                        "game_id": g["id"],
                        "game_title": g["title"],
                        "category": cat,
                        "path": str(cd),
                        "file_count": len(files),
                        "size_bytes": total_sz,
                    })
        return entries

    def export_library_bundle(self) -> dict[str, Any]:
        stamp = time.strftime("%Y%m%d")
        dest = self.pick_save_file(f"kestrel_backup_{stamp}.json", ["JSON files (*.json)", "All files (*.*)"])
        if not dest:
            return {"ok": False, "cancelled": True}
        return self._storage.export_bundle(dest)

    def import_library_bundle(self) -> dict[str, Any]:
        src = self.pick_file("Select Kestrel backup JSON", ["JSON files (*.json)", "All files (*.*)"])
        if not src:
            return {"ok": False, "cancelled": True}
        return self._storage.import_bundle(src)

    # ==========================================================
    # Cloud Sync (Google Drive / OneDrive / Dropbox / Custom Folder)
    # ==========================================================
    def get_cloud_sync_status(self) -> dict[str, Any]:
        return get_cloud_status(self._storage)

    def update_cloud_sync_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "provider", "folder_path", "auto_sync", "include_saves",
            "include_achievements", "include_covers", "include_rankings",
            "include_dlss_vault", "gdrive_client_id", "gdrive_client_secret",
        }
        clean = {k: v for k, v in (patch or {}).items() if k in allowed}
        self._storage.update_settings({"cloud_sync": clean})
        return get_cloud_status(self._storage)

    def pick_cloud_folder(self) -> dict[str, Any]:
        p = self.pick_folder("Select Google Drive / OneDrive / Cloud Sync folder")
        if not p:
            return {"ok": False, "cancelled": True}
        self._storage.update_settings({"cloud_sync": {"provider": "folder", "folder_path": p}})
        return {"ok": True, "path": p, "status": get_cloud_status(self._storage)}

    def open_cloud_folder(self) -> dict[str, Any]:
        cfg = self._storage.get_settings().get("cloud_sync", {})
        fp = str(cfg.get("folder_path") or "").strip()
        if fp and Path(fp).is_dir():
            sub = Path(fp) / "Kestrel Launcher Sync"
            return self.open_in_explorer(str(sub if sub.is_dir() else Path(fp)))
        return {"ok": False, "error": "No cloud folder configured."}

    def cloud_sync_push(self) -> dict[str, Any]:
        return cloud_push(self._storage)

    def cloud_sync_pull(self) -> dict[str, Any]:
        return cloud_pull(self._storage)

    def cloud_sync_smart(self) -> dict[str, Any]:
        return cloud_smart_sync(self._storage)

    def cloud_gdrive_sign_in(self, client_id: str, client_secret: str = "") -> dict[str, Any]:
        return gdrive_sign_in(self._storage, client_id=client_id, client_secret=client_secret)

    def cloud_gdrive_sign_out(self) -> dict[str, Any]:
        return gdrive_sign_out(self._storage)

    def cloud_gdrive_pick_secrets(self) -> dict[str, Any]:
        p = self.pick_file("Select Google OAuth client_secret.json", ["JSON files (*.json)", "All files (*.*)"])
        if not p:
            return {"ok": False, "cancelled": True}
        try:
            data = json.loads(Path(p).read_text(encoding="utf-8"))
            block = data.get("installed") or data.get("web") or {}
            cid = str(block.get("client_id") or "").strip()
            csec = str(block.get("client_secret") or "").strip()
            if not cid:
                return {"ok": False, "error": "No client_id found inside that JSON file."}
            self._storage.update_settings({"cloud_sync": {"gdrive_client_id": cid, "gdrive_client_secret": csec}})
            return {"ok": True, "client_id": cid, "has_secret": bool(csec)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def cloud_restore_snapshot(self, snapshot_path: str) -> dict[str, Any]:
        return restore_local_snapshot(self._storage, snapshot_path)

    # ==========================================================
    # Seamless Software Updates & App Info
    # ==========================================================
    def get_app_info(self) -> dict[str, Any]:
        return {
            "app_name": APP_NAME,
            "app_version": APP_VERSION,
            "repo_slug": APP_REPO_SLUG,
            "repo_url": APP_REPO_URL,
            "install_dir": str(APP_ROOT),
            "data_dir": str(DATA_DIR),
            "is_installed": (APP_ROOT / "installed.flag").is_file(),
            "is_standalone": (APP_ROOT / "runtime" / "pythonw.exe").is_file(),
            "runtime": "python",
            "has_7z": bool(find_7z_exe()),
        }

    def check_app_updates(self) -> dict[str, Any]:
        return check_for_updates(self._storage)

    def install_app_update(self, download_url: str, sha256: str = "", version: str = "") -> dict[str, Any]:
        res = download_and_apply_update(self._storage, download_url, expected_sha256=sha256, version=version)
        if res.get("ok") and res.get("restart_required") and self._window:
            threading.Timer(0.6, lambda: self._window and self._window.destroy()).start()
        return res

    def apply_local_update(self) -> dict[str, Any]:
        p = self.pick_file("Select Kestrel update (.exe or .zip)", ["Update packages (*.exe;*.zip)", "All files (*.*)"])
        if not p:
            return {"ok": False, "cancelled": True}
        res = apply_local_update_package(self._storage, p)
        if res.get("ok") and res.get("restart_required") and self._window:
            threading.Timer(0.6, lambda: self._window and self._window.destroy()).start()
        return res

    def open_data_folder(self) -> dict[str, Any]:
        return self.open_in_explorer(str(DATA_DIR))

    def open_app_log(self) -> dict[str, Any]:
        log_path = LOGS_DIR / "app.log"
        if log_path.is_file():
            return self.open_in_explorer(str(log_path))
        return self.open_in_explorer(str(LOGS_DIR))

    # ==========================================================
    # HowLongToBeat Estimates (v1.2.0)
    # ==========================================================
    def fetch_game_hltb(self, game_id: str, force_refresh: bool = False) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        res = fetch_hltb_estimate(game["title"], force_refresh=force_refresh)
        if res.get("ok"):
            upd = self._storage.update_game(game_id, {"hltb": res})
            return {"ok": True, "hltb": res, "game": self._decorate_game(upd) if upd else None}
        return res

    def save_game_hltb(
        self,
        game_id: str,
        main_hrs: float = 0,
        extra_hrs: float = 0,
        comp_hrs: float = 0,
    ) -> dict[str, Any]:
        game = self._storage.get_game(game_id)
        if not game:
            return {"ok": False, "error": "Game not found."}
        entry = {
            "ok": True,
            "source": "Manual",
            "matched_name": game["title"],
            "main_hrs": max(0.0, round(float(main_hrs or 0), 1)),
            "extra_hrs": max(0.0, round(float(extra_hrs or 0), 1)),
            "comp_hrs": max(0.0, round(float(comp_hrs or 0), 1)),
            "fetched_at": int(time.time()),
            "manual": True,
        }
        upd = self._storage.update_game(game_id, {"hltb": entry})
        return {"ok": True, "hltb": entry, "game": self._decorate_game(upd) if upd else None}
