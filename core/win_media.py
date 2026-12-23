"""Native Windows media utilities: direct clipboard bitmap copy and reliable Windows 10/11 Open With app chooser."""

from __future__ import annotations

import ctypes
import os
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

_CLIPBOARD_PS = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$img = [System.Drawing.Image]::FromFile($env:AG_CLIP_PATH)
try {
    [System.Windows.Forms.Clipboard]::SetImage($img)
    Write-Output "OK:$($img.Width)x$($img.Height)"
} finally {
    $img.Dispose()
}
"""


def copy_image_to_clipboard(image_path: str) -> dict[str, Any]:
    """Copy a supported screenshot directly to the Windows clipboard as bitmap image data."""
    if os.name != "nt":
        return {"ok": False, "error": "Clipboard image copy requires Windows."}
    src = Path(image_path)
    if not src.is_file():
        return {"ok": False, "error": "Image file not found."}
    if src.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}:
        return {"ok": False, "error": f"Unsupported image format: {src.suffix}"}

    tmp_png: Path | None = None
    target = src
    try:
        if src.suffix.lower() == ".webp":
            from PIL import Image
            tmp_fd, tmp_name = tempfile.mkstemp(suffix=".png")
            os.close(tmp_fd)
            tmp_png = Path(tmp_name)
            with Image.open(src) as im:
                im.convert("RGBA").save(tmp_png, "PNG")
            target = tmp_png

        env = os.environ.copy()
        env["AG_CLIP_PATH"] = str(target.resolve())
        proc = subprocess.run(
            ["powershell", "-STA", "-NoProfile", "-NonInteractive", "-Command", _CLIPBOARD_PS],
            env=env,
            capture_output=True,
            text=True,
            timeout=25,
            creationflags=_NO_WINDOW,
        )
        out = (proc.stdout or "").strip()
        if proc.returncode == 0 and "OK:" in out:
            return {"ok": True, "dimensions": out.split("OK:", 1)[1].strip()}
        return {"ok": False, "error": (proc.stderr or proc.stdout or "Clipboard copy failed.").strip()[:300]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        if tmp_png and tmp_png.is_file():
            try:
                tmp_png.unlink()
            except OSError:
                pass


def _launch_open_with_sta(win_path: str) -> None:
    """Launch native Windows 10/11 OpenWith.exe, with STA Win32 SHOpenWithDialog fallback."""
    sys32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    openwith_exe = os.path.join(sys32, "OpenWith.exe")
    if os.path.exists(openwith_exe):
        try:
            subprocess.Popen([openwith_exe, win_path])
            return
        except OSError:
            pass

    class _OPENASINFO(ctypes.Structure):
        _fields_ = [
            ("pcszFile", ctypes.c_wchar_p),
            ("pcszClass", ctypes.c_wchar_p),
            ("oaifInFlags", ctypes.c_uint),
        ]

    ole32 = ctypes.windll.ole32
    shell32 = ctypes.windll.shell32
    hr = ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
    try:
        info = _OPENASINFO(win_path, None, 0x05)  # OAIF_ALLOW_REGISTRATION | OAIF_EXEC
        shell32.SHOpenWithDialog(0, ctypes.byref(info))
    finally:
        if hr in (0, 1):
            ole32.CoUninitialize()


def open_with_chooser(file_path: str) -> dict[str, Any]:
    """Open the native Windows 10/11 'Open with...' app chooser dialog for a file."""
    if os.name != "nt":
        return {"ok": False, "error": "Windows App Chooser is only available on Windows."}
    fp = Path(file_path)
    if not fp.is_file():
        return {"ok": False, "error": "File not found."}
    win_path = os.path.normpath(str(fp.resolve()))
    try:
        threading.Thread(target=_launch_open_with_sta, args=(win_path,), daemon=True).start()
        return {"ok": True, "path": win_path}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
