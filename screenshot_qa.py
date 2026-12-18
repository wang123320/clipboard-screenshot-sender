"""剪贴板图片自动发送到 WorkBuddy（后台常驻，无悬浮按钮）。

工作方式是：你用任意截图工具（或复制）把图片放进剪贴板，本程序检测到
剪贴板里出现新图片后，自动激活 WorkBuddy 窗口、粘贴并回车发送。
托盘图标右键可以暂停/继续或退出。
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageGrab

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "auto_send": True,
    "paste_delay": 0.35,
    "send_delay": 0.45,
    "poll_interval_ms": 400,
    "image_settle": 0.25,
    "after_send_cooldown": 1.5,
    "save_dir": "screenshots",
    "input_click": None,
    "target_process": "WorkBuddy-app.exe",
    "target_title_hint": "WorkBuddy",
}

# ---- Win32 常量 ----
CF_DIB = 8
CF_DIBV5 = 17
CF_BITMAP = 2
GMEM_MOVEABLE = 0x0002
SW_RESTORE = 9
SW_SHOW = 5
VK_CONTROL = 0x11
VK_V = 0x56
VK_RETURN = 0x0D
KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
WM_TIMER = 0x0113
WM_RBUTTONUP = 0x0205
WM_LBUTTONDBLCLK = 0x0203
WM_USER = 0x0400
WM_TRAYICON = WM_USER + 1

NIM_ADD = 0
NIM_MODIFY = 1
NIM_DELETE = 2
NIF_ICON = 0x0002
NIF_MESSAGE = 0x0001
NIF_TIP = 0x0004

MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
MF_CHECKED = 0x0008
MF_UNCHECKED = 0x0000
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100

IDM_TOGGLE_PAUSE = 1001
IDM_CALIBRATE = 1002
IDM_EXIT = 1003
ID_TIMER_POLL = 1
IDI_APPLICATION = 32512

LRESULT = ctypes.c_ssize_t
HGLOBAL = ctypes.c_void_p
HICON = wintypes.HICON
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL
user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
user32.GetClipboardSequenceNumber.argtypes = []
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.AttachThreadInput.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.SetActiveWindow.argtypes = [wintypes.HWND]
user32.SetActiveWindow.restype = wintypes.HWND
user32.SetFocus.argtypes = [wintypes.HWND]
user32.SetFocus.restype = wintypes.HWND
user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
user32.keybd_event.restype = None
user32.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
user32.mouse_event.restype = None
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.SetCursorPos.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
user32.LoadIconW.restype = HICON
user32.CreatePopupMenu.argtypes = []
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.AppendMenuW.restype = wintypes.BOOL
user32.TrackPopupMenu.argtypes = [
    wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, ctypes.c_void_p,
]
user32.TrackPopupMenu.restype = ctypes.c_int
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.DestroyMenu.restype = wintypes.BOOL
user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
user32.SetTimer.restype = ctypes.c_size_t
user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
user32.KillTimer.restype = wintypes.BOOL
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.PostQuitMessage.restype = None

kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.c_void_p]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeout", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", HICON),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", HICON),
        ("hCursor", wintypes.HCURSOR),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


STATE: dict[str, Any] = {
    "cfg": {},
    "paused": False,
    "busy": False,
    "last_seq": 0,
    "hwnd": None,
    "tray": None,
    "window_class_atom": None,
    "hwnd_calibrate": None,
}


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def load_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                cfg.update({k: v for k, v in data.items() if k in DEFAULT_CONFIG})
        except Exception as exc:
            print(f"[warn] 无法读取 {CONFIG_PATH}: {exc}", file=sys.stderr)
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    payload = {key: cfg.get(key, default) for key, default in DEFAULT_CONFIG.items()}
    CONFIG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def resolve_save_dir(cfg: dict[str, Any]) -> Path:
    raw = Path(str(cfg.get("save_dir") or "screenshots"))
    return raw if raw.is_absolute() else APP_DIR / raw


def save_screenshot(image: Image.Image, cfg: dict[str, Any]) -> Path | None:
    raw = str(cfg.get("save_dir") or "").strip()
    if not raw:
        return None
    target_dir = resolve_save_dir(cfg)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = target_dir / f"clip_{stamp}.png"
    image.save(path, format="PNG")
    return path


def clipboard_has_image() -> bool:
    for fmt in (CF_DIB, CF_DIBV5, CF_BITMAP):
        if user32.IsClipboardFormatAvailable(fmt):
            return True
    return False


def process_name(pid: int) -> str:
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(4096)
        size = wintypes.DWORD(len(buffer))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return os.path.basename(buffer.value)
        return ""
    finally:
        kernel32.CloseHandle(handle)


def find_target_window(cfg: dict[str, Any]) -> int | None:
    wanted = str(cfg.get("target_process") or "WorkBuddy-app.exe").lower()
    title_hint = str(cfg.get("target_title_hint") or "WorkBuddy").lower()
    candidates: list[tuple[int, str]] = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd: int, _: Any) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        name = process_name(pid.value).lower()
        text_buffer = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, text_buffer, 512)
        title = text_buffer.value
        if (wanted and wanted in name) or (title_hint and title_hint in title.lower()):
            candidates.append((hwnd, title))
        return True

    user32.EnumWindows(enum_proc(callback), 0)
    return candidates[0][0] if candidates else None


def find_render_child(parent: int) -> int | None:
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    fallbacks: list[int] = []

    def callback(hwnd: int, _: Any) -> bool:
        buffer = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buffer, 256)
        class_name = buffer.value
        if class_name == "Chrome_RenderWidgetHostHWND":
            fallbacks.insert(0, hwnd)
        elif class_name:
            fallbacks.append(hwnd)
        return True

    user32.EnumChildWindows(parent, enum_proc(callback), 0)
    return fallbacks[0] if fallbacks else None


def focus_window(hwnd: int) -> None:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    else:
        user32.ShowWindow(hwnd, SW_SHOW)
    foreground = user32.GetForegroundWindow()
    foreground_tid = user32.GetWindowThreadProcessId(foreground, None)
    current_tid = kernel32.GetCurrentThreadId()
    attached = False
    if foreground_tid and foreground_tid != current_tid:
        attached = bool(user32.AttachThreadInput(current_tid, foreground_tid, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetActiveWindow(hwnd)
        child = find_render_child(hwnd)
        if child:
            user32.SetFocus(child)
    finally:
        if attached:
            user32.AttachThreadInput(current_tid, foreground_tid, False)


def key_tap(virtual_key: int) -> None:
    user32.keybd_event(virtual_key, 0, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(virtual_key, 0, KEYEVENTF_KEYUP, 0)


def send_paste() -> None:
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(VK_V, 0, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.03)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def click_at(x: int, y: int) -> None:
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.08)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.05)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def deliver_current_clipboard(cfg: dict[str, Any]) -> bool:
    """把当前剪贴板图片投递到 WorkBuddy。返回是否发出。"""
    image = None
    for _ in range(10):
        try:
            image = ImageGrab.grabclipboard()
            break
        except Exception:
            time.sleep(0.05)
    if not isinstance(image, Image.Image):
        print("[skip] 剪贴板没有可读图片", flush=True)
        return False

    hwnd = find_target_window(cfg)
    if not hwnd:
        print("[error] 没有找到 WorkBuddy 窗口，请确认它正在运行", flush=True)
        return False

    saved = save_screenshot(image, cfg)
    try:
        focus_window(hwnd)
        click = cfg.get("input_click")
        if isinstance(click, list) and len(click) == 2:
            click_at(int(click[0]), int(click[1]))
        time.sleep(max(0.05, float(cfg.get("paste_delay", 0.35))))
        send_paste()
        if cfg.get("auto_send", True):
            time.sleep(max(0.05, float(cfg.get("send_delay", 0.45))))
            key_tap(VK_RETURN)
            print(f"[ok] 已自动发送图片到 WorkBuddy，留档={saved}", flush=True)
        else:
            print(f"[ok] 已粘贴图片（未回车），留档={saved}", flush=True)
        return True
    except Exception as exc:
        print(f"[error] 投递失败: {exc}", file=sys.stderr, flush=True)
        return False


def poll_clipboard() -> None:
    if STATE["busy"] or STATE["paused"]:
        return
    seq = user32.GetClipboardSequenceNumber()
    if seq == STATE["last_seq"]:
        return

    cfg = STATE["cfg"]
    STATE["last_seq"] = seq

    if not clipboard_has_image():
        print(f"[skip] 剪贴板新内容不是图片 (seq={seq})", flush=True)
        return

    # 等图片数据写完整；若期间又被改写则本次跳过，下一轮再处理
    settle = max(0.0, float(cfg.get("image_settle", 0.25)))
    if settle:
        time.sleep(settle)
    seq_now = user32.GetClipboardSequenceNumber()
    if seq_now != seq:
        STATE["last_seq"] = seq_now
        return

    STATE["busy"] = True
    try:
        deliver_current_clipboard(cfg)
    finally:
        # 投递结束后重新对齐序列号，避免把自身动作误判为新图片
        STATE["last_seq"] = user32.GetClipboardSequenceNumber()
        cooldown = max(0.0, float(cfg.get("after_send_cooldown", 1.5)))
        if cooldown:
            time.sleep(cooldown)
            STATE["last_seq"] = user32.GetClipboardSequenceNumber()
        STATE["busy"] = False


def calibrate_input() -> None:
    """让用户点击 WorkBuddy 输入框位置，保存坐标。用控制台提示 + 3 秒倒计时。"""
    hwnd = find_target_window(STATE["cfg"])
    if not hwnd:
        print("[error] 没有找到 WorkBuddy 窗口", flush=True)
        return
    focus_window(hwnd)
    print("[calibrate] 3 秒后请把鼠标移到 WorkBuddy 输入框内并保持不动...", flush=True)
    for i in (3, 2, 1):
        time.sleep(1)
        print(f"[calibrate] {i}", flush=True)
    point = wintypes.POINT()
    if user32.GetCursorPos(ctypes.byref(point)):
        STATE["cfg"]["input_click"] = [int(point.x), int(point.y)]
        save_config(STATE["cfg"])
        print(f"[calibrate] 已记录输入框坐标 ({point.x}, {point.y})", flush=True)


def update_tray_tip() -> None:
    tray = STATE.get("tray")
    if not tray:
        return
    text = "剪贴板图片 → WorkBuddy（已暂停）" if STATE["paused"] else "剪贴板图片 → WorkBuddy（监听中）"
    tray.szTip = text
    shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(tray))


def show_tray_menu() -> None:
    hwnd = STATE["hwnd"]
    menu = user32.CreatePopupMenu()
    if not menu:
        return
    pause_label = "继续监听" if STATE["paused"] else "暂停监听"
    user32.AppendMenuW(menu, MF_STRING, IDM_TOGGLE_PAUSE, pause_label)
    user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
    user32.AppendMenuW(menu, MF_STRING, IDM_CALIBRATE, "校准输入框位置")
    user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
    user32.AppendMenuW(menu, MF_STRING, IDM_EXIT, "退出")
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    user32.SetForegroundWindow(hwnd)
    cmd = user32.TrackPopupMenu(
        menu, TPM_RIGHTBUTTON | TPM_RETURNCMD,
        int(point.x), int(point.y), 0, hwnd, None,
    )
    user32.DestroyMenu(menu)
    if cmd == IDM_TOGGLE_PAUSE:
        STATE["paused"] = not STATE["paused"]
        STATE["last_seq"] = user32.GetClipboardSequenceNumber()
        print("[state] 已暂停" if STATE["paused"] else "[state] 已恢复", flush=True)
        update_tray_tip()
    elif cmd == IDM_CALIBRATE:
        threading.Thread(target=calibrate_input, daemon=True).start()
    elif cmd == IDM_EXIT:
        user32.PostMessageW(hwnd, WM_DESTROY, 0, 0)


WND_PROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


def wnd_proc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
    if msg == WM_TRAYICON:
        event = lparam & 0xFFFF
        if event in (WM_RBUTTONUP, WM_LBUTTONDBLCLK):
            show_tray_menu()
        return 0
    if msg == WM_TIMER:
        if wparam == ID_TIMER_POLL:
            threading.Thread(target=poll_clipboard, daemon=True).start()
        return 0
    if msg == WM_DESTROY:
        tray = STATE.get("tray")
        if tray:
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(tray))
        user32.KillTimer(hwnd, ID_TIMER_POLL)
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterClassW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.restype = LRESULT


def run_tray_loop() -> int:
    cfg = load_config()
    STATE["cfg"] = cfg
    STATE["last_seq"] = user32.GetClipboardSequenceNumber()

    hinstance = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSW()
    wc.style = 0
    wc.lpfnWndProc = ctypes.cast(WND_PROC(wnd_proc), ctypes.c_void_p)
    wc.cbClsExtra = 0
    wc.cbWndExtra = 0
    wc.hInstance = hinstance
    wc.hIcon = None
    wc.hCursor = None
    wc.hbrBackground = None
    wc.lpszMenuName = None
    wc.lpszClassName = "ClipboardToWorkBuddyTray"
    atom = user32.RegisterClassW(ctypes.byref(wc))
    if not atom and ctypes.get_last_error() != 1410:  # ERROR_CLASS_ALREADY_EXISTS
        print("[error] 注册窗口类失败", file=sys.stderr, flush=True)
        return 1

    hwnd = user32.CreateWindowExW(
        0, "ClipboardToWorkBuddyTray", "ClipboardToWorkBuddy", 0,
        0, 0, 0, 0, None, None, hinstance, None,
    )
    if not hwnd:
        print("[error] 创建隐藏窗口失败", file=sys.stderr, flush=True)
        return 1
    STATE["hwnd"] = hwnd

    icon = user32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))
    tray = NOTIFYICONDATAW()
    tray.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    tray.hWnd = hwnd
    tray.uID = 1
    tray.uFlags = NIF_ICON | NIF_MESSAGE | NIF_TIP
    tray.uCallbackMessage = WM_TRAYICON
    tray.hIcon = icon
    tray.szTip = "剪贴板图片 → WorkBuddy（监听中）"
    if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(tray)):
        print("[error] 创建托盘图标失败", file=sys.stderr, flush=True)
        return 1
    STATE["tray"] = tray

    interval = int(cfg.get("poll_interval_ms", 400))
    interval = max(100, min(interval, 5000))
    user32.SetTimer(hwnd, ID_TIMER_POLL, interval, None)

    print("剪贴板图片监听已启动：截图/复制图片后会自动粘贴并发送到 WorkBuddy。", flush=True)
    print("托盘图标右键：暂停监听 / 校准输入框 / 退出。", flush=True)

    msg = MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    return 0


kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE


def main() -> int:
    enable_dpi_awareness()
    return run_tray_loop()


if __name__ == "__main__":
    raise SystemExit(main())
