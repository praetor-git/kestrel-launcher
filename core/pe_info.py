"""Native Windows PE version info reader (zero external tools required)."""

from __future__ import annotations

import ctypes
import hashlib
import os
from ctypes import wintypes
from pathlib import Path
from typing import Any


class _VS_FIXEDFILEINFO(ctypes.Structure):
    _fields_ = [
        ("dwSignature", wintypes.DWORD),
        ("dwStrucVersion", wintypes.DWORD),
        ("dwFileVersionMS", wintypes.DWORD),
        ("dwFileVersionLS", wintypes.DWORD),
        ("dwProductVersionMS", wintypes.DWORD),
        ("dwProductVersionLS", wintypes.DWORD),
        ("dwFileFlagsMask", wintypes.DWORD),
        ("dwFileFlags", wintypes.DWORD),
        ("dwFileOS", wintypes.DWORD),
        ("dwFileType", wintypes.DWORD),
        ("dwFileSubtype", wintypes.DWORD),
        ("dwFileDateMS", wintypes.DWORD),
        ("dwFileDateLS", wintypes.DWORD),
    ]


def get_pe_version(file_path: str | Path) -> dict[str, Any]:
    """Read FileVersion, ProductVersion, and basic string metadata from a Windows PE (.exe/.dll)."""
    p = Path(file_path)
    info: dict[str, Any] = {
        "file_version": "",
        "product_version": "",
        "product_name": "",
        "company_name": "",
        "file_description": "",
        "internal_name": "",
        "size": 0,
        "mtime": 0.0,
    }
    if not p.is_file():
        return info
    try:
        st = p.stat()
        info["size"] = st.st_size
        info["mtime"] = st.st_mtime
    except OSError:
        return info

    if os.name != "nt":
        return info

    try:
        version_dll = ctypes.WinDLL("version", use_last_error=True)
        handle = wintypes.DWORD(0)
        size = version_dll.GetFileVersionInfoSizeW(str(p), ctypes.byref(handle))
        if not size:
            return info

        buf = ctypes.create_string_buffer(size)
        if not version_dll.GetFileVersionInfoW(str(p), 0, size, buf):
            return info

        # Fixed file info
        lp_buf = ctypes.c_void_p()
        u_len = wintypes.UINT(0)
        if version_dll.VerQueryValueW(buf, "\\", ctypes.byref(lp_buf), ctypes.byref(u_len)) and u_len.value:
            ffi = ctypes.cast(lp_buf, ctypes.POINTER(_VS_FIXEDFILEINFO)).contents
            if ffi.dwSignature == 0xFEEF04BD:
                info["file_version"] = (
                    f"{(ffi.dwFileVersionMS >> 16) & 0xFFFF}."
                    f"{ffi.dwFileVersionMS & 0xFFFF}."
                    f"{(ffi.dwFileVersionLS >> 16) & 0xFFFF}."
                    f"{ffi.dwFileVersionLS & 0xFFFF}"
                )
                info["product_version"] = (
                    f"{(ffi.dwProductVersionMS >> 16) & 0xFFFF}."
                    f"{ffi.dwProductVersionMS & 0xFFFF}."
                    f"{(ffi.dwProductVersionLS >> 16) & 0xFFFF}."
                    f"{ffi.dwProductVersionLS & 0xFFFF}"
                )

        # StringFileInfo translation lookup
        translations: list[tuple[int, int]] = []
        if version_dll.VerQueryValueW(buf, r"\VarFileInfo\Translation", ctypes.byref(lp_buf), ctypes.byref(u_len)):
            count = u_len.value // 4
            arr = (wintypes.WORD * (count * 2)).from_address(lp_buf.value)
            for i in range(count):
                translations.append((arr[i * 2], arr[i * 2 + 1]))
        if not translations:
            translations = [(0x0409, 0x04B0), (0x0409, 0x04E4), (0x0000, 0x04B0)]

        field_map = {
            "ProductName": "product_name",
            "CompanyName": "company_name",
            "FileDescription": "file_description",
            "InternalName": "internal_name",
            "FileVersion": "file_version_str",
            "ProductVersion": "product_version_str",
        }
        for lang, codepage in translations:
            found_any = False
            for key, dest in field_map.items():
                sub = rf"\StringFileInfo\{lang:04x}{codepage:04x}\{key}"
                if version_dll.VerQueryValueW(buf, sub, ctypes.byref(lp_buf), ctypes.byref(u_len)) and u_len.value:
                    val = ctypes.wstring_at(lp_buf.value).strip()
                    if val:
                        found_any = True
                        if dest == "file_version_str" and not info["file_version"]:
                            info["file_version"] = val
                        elif dest == "product_version_str" and not info["product_version"]:
                            info["product_version"] = val
                        elif dest in info and not info[dest]:
                            info[dest] = val
            if found_any:
                break
    except Exception:
        pass
    return info


def short_sha256(file_path: str | Path, length: int = 12) -> str:
    h = hashlib.sha256()
    try:
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()[:length]
    except OSError:
        return ""
