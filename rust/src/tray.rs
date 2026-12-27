//! Native Win32 system tray icon (Shell_NotifyIconW) with double-click restore & context menu.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::thread;
use tao::event_loop::EventLoopProxy;
use windows_sys::Win32::Foundation::{HINSTANCE, HWND, LPARAM, LRESULT, POINT, WPARAM};
use windows_sys::Win32::UI::Shell::{
    Shell_NotifyIconW, NIF_ICON, NIF_MESSAGE, NIF_TIP, NIM_ADD, NIM_DELETE, NOTIFYICONDATAW,
};
use windows_sys::Win32::UI::WindowsAndMessaging::{
    AppendMenuW, CreatePopupMenu, CreateWindowExW, DefWindowProcW, DestroyMenu, DestroyWindow,
    DispatchMessageW, GetCursorPos, GetMessageW, LoadIconW, LoadImageW, PostMessageW,
    PostQuitMessage, RegisterClassW, SetForegroundWindow, TrackPopupMenu, TranslateMessage,
    IDI_APPLICATION, IMAGE_ICON, LR_DEFAULTSIZE, LR_LOADFROMFILE, MF_SEPARATOR, MF_STRING, MSG,
    TPM_LEFTALIGN, TPM_RETURNCMD, TPM_RIGHTBUTTON, WM_APP, WM_CLOSE, WM_DESTROY,
    WM_LBUTTONDBLCLK, WM_RBUTTONUP, WNDCLASSW,
};

use crate::api::WinCmd;

const WM_TRAY: u32 = WM_APP + 17;
const CMD_OPEN: usize = 1001;
const CMD_EXIT: usize = 1002;

static TRAY_ACTIVE: AtomicBool = AtomicBool::new(false);
static TRAY_HWND: Mutex<isize> = Mutex::new(0);
static TRAY_PROXY: Mutex<Option<EventLoopProxy<WinCmd>>> = Mutex::new(None);

fn to_wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

unsafe extern "system" fn tray_wnd_proc(hwnd: HWND, msg: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    match msg {
        WM_TRAY => {
            let ev = (lparam as u32) & 0xFFFF;
            if ev == WM_LBUTTONDBLCLK {
                if let Some(p) = TRAY_PROXY.lock().unwrap_or_else(|e| e.into_inner()).as_ref() {
                    let _ = p.send_event(WinCmd::RestoreFromTray);
                }
                return 0;
            }
            if ev == WM_RBUTTONUP {
                let menu = CreatePopupMenu();
                if !menu.is_null() {
                    let open_w = to_wide("Open Kestrel Launcher");
                    let exit_w = to_wide("Exit Completely");
                    AppendMenuW(menu, MF_STRING, CMD_OPEN, open_w.as_ptr());
                    AppendMenuW(menu, MF_SEPARATOR, 0, std::ptr::null());
                    AppendMenuW(menu, MF_STRING, CMD_EXIT, exit_w.as_ptr());
                    let mut pt = POINT { x: 0, y: 0 };
                    GetCursorPos(&mut pt);
                    SetForegroundWindow(hwnd);
                    let sel = TrackPopupMenu(menu, TPM_LEFTALIGN | TPM_RIGHTBUTTON | TPM_RETURNCMD, pt.x, pt.y, 0, hwnd, std::ptr::null());
                    DestroyMenu(menu);
                    if let Some(p) = TRAY_PROXY.lock().unwrap_or_else(|e| e.into_inner()).as_ref() {
                        if sel as usize == CMD_OPEN {
                            let _ = p.send_event(WinCmd::RestoreFromTray);
                        } else if sel as usize == CMD_EXIT {
                            let _ = p.send_event(WinCmd::Close);
                        }
                    }
                }
                return 0;
            }
        }
        WM_CLOSE => {
            DestroyWindow(hwnd);
            return 0;
        }
        WM_DESTROY => {
            let mut nid: NOTIFYICONDATAW = std::mem::zeroed();
            nid.cbSize = std::mem::size_of::<NOTIFYICONDATAW>() as u32;
            nid.hWnd = hwnd;
            nid.uID = 1;
            Shell_NotifyIconW(NIM_DELETE, &nid);
            PostQuitMessage(0);
            return 0;
        }
        _ => {}
    }
    DefWindowProcW(hwnd, msg, wparam, lparam)
}

pub fn show_tray_icon(proxy: EventLoopProxy<WinCmd>, ico_path: Option<std::path::PathBuf>) {
    if TRAY_ACTIVE.swap(true, Ordering::SeqCst) {
        return;
    }
    *TRAY_PROXY.lock().unwrap_or_else(|e| e.into_inner()) = Some(proxy);
    thread::spawn(move || unsafe {
        let cls_name = to_wide("KestrelTrayHiddenWnd");
        let wc = WNDCLASSW {
            lpfnWndProc: Some(tray_wnd_proc),
            lpszClassName: cls_name.as_ptr(),
            ..std::mem::zeroed()
        };
        RegisterClassW(&wc);
        let hwnd = CreateWindowExW(
            0,
            cls_name.as_ptr(),
            cls_name.as_ptr(),
            0,
            0, 0, 0, 0,
            std::ptr::null_mut(),
            std::ptr::null_mut(),
            std::ptr::null_mut() as HINSTANCE,
            std::ptr::null(),
        );
        if hwnd.is_null() {
            TRAY_ACTIVE.store(false, Ordering::SeqCst);
            return;
        }
        *TRAY_HWND.lock().unwrap_or_else(|e| e.into_inner()) = hwnd as isize;

        let mut hicon = std::ptr::null_mut();
        if let Some(ref p) = ico_path {
            if p.is_file() {
                let pw = to_wide(&p.to_string_lossy());
                hicon = LoadImageW(
                    std::ptr::null_mut(),
                    pw.as_ptr(),
                    IMAGE_ICON,
                    0,
                    0,
                    LR_LOADFROMFILE | LR_DEFAULTSIZE,
                );
            }
        }
        if hicon.is_null() {
            hicon = LoadIconW(std::ptr::null_mut(), IDI_APPLICATION);
        }

        let mut nid: NOTIFYICONDATAW = std::mem::zeroed();
        nid.cbSize = std::mem::size_of::<NOTIFYICONDATAW>() as u32;
        nid.hWnd = hwnd;
        nid.uID = 1;
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP;
        nid.uCallbackMessage = WM_TRAY;
        nid.hIcon = hicon;
        let tip = to_wide("Kestrel Launcher");
        let copy_len = tip.len().min(nid.szTip.len());
        nid.szTip[..copy_len].copy_from_slice(&tip[..copy_len]);
        Shell_NotifyIconW(NIM_ADD, &nid);

        let mut msg: MSG = std::mem::zeroed();
        while GetMessageW(&mut msg, std::ptr::null_mut(), 0, 0) > 0 {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        *TRAY_HWND.lock().unwrap_or_else(|e| e.into_inner()) = 0;
        TRAY_ACTIVE.store(false, Ordering::SeqCst);
    });
}

pub fn hide_tray_icon() {
    let h = *TRAY_HWND.lock().unwrap_or_else(|e| e.into_inner());
    if h != 0 {
        unsafe {
            PostMessageW(h as HWND, WM_CLOSE, 0, 0);
        }
    }
}
