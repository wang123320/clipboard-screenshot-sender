"""桌面悬浮按钮 → 鼠标圈选截图 → 攒满 N 张后一次性发送到 WorkBuddy（全程不用键盘）。

工作方式：
  1. 桌面右上角常驻一个浅色圆角悬浮按钮（可拖动位置），按钮实时显示已攒张数；
  2. 左键点一下按钮：进入全屏半透明遮罩，按住鼠标左键圈选区域，松开即截图；
     （在任意窗口上双击：自动识别该窗口边界作为截图区域）
  3. 截图先进入缓冲，不立即发送；攒满 batch_size 张（默认 5 张）后，
     依次写剪贴板 → Ctrl+V 追加到 WorkBuddy 输入框 → 最后一次回车发送。
  4. 右键悬浮按钮：立即发送已攒截图、清空缓冲、设置每批张数、暂停/继续、
     校准输入框位置、退出。

识别与回答由当前 WorkBuddy 会话完成，不需要 API Key。
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageGrab

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "auto_send": True,            # True: 粘贴后自动回车发送；False: 只粘贴
    "batch_size": 5,              # 攒满几张后自动发送（设为 1 即恢复单张即发）
    "batch_paste_delay": 0.55,    # 批量粘贴时每张之间的间隔（秒）
    "paste_delay": 0.35,          # 激活窗口后等待多久开始粘贴（秒）
    "send_delay": 0.45,           # 最后一张粘贴后等待多久按回车（秒）
    "save_dir": "screenshots",    # 本地留档目录；"" 关闭
    "input_click": None,          # 可选：输入框坐标 [x, y]
    "button_x": None,             # 悬浮按钮位置（屏幕坐标）
    "button_y": None,
    "target_process": "WorkBuddy-app.exe",
    "target_title_hint": "WorkBuddy",
}

# ---- Win32 常量 ----
CF_DIB = 8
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
GA_ROOT = 2
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020

LRESULT = ctypes.c_ssize_t  # Python 3.13+ wintypes 无 LRESULT
HGLOBAL = ctypes.c_void_p
HICON = wintypes.HICON
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL
user32.SetClipboardData.argtypes = [wintypes.UINT, HGLOBAL]
user32.SetClipboardData.restype = HGLOBAL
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
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.SetWindowLongW.restype = ctypes.c_long
user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
user32.keybd_event.restype = None
user32.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
user32.mouse_event.restype = None
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.SetCursorPos.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL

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
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = HGLOBAL
kernel32.GlobalLock.argtypes = [HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


STATE: dict[str, Any] = {
    "cfg": {},
    "paused": False,
    "busy": False,
    "root": None,
    "overlay": None,
    "canvas": None,
    "drag_start": None,
    "rect_id": None,
    "win_start": None,
    "pending_after_id": None,
    "pending_images": [],          # 已截但未发送的缓冲图片
    "lock": threading.Lock(),      # 保护缓冲队列
    "button_canvas": None,
    "button_label_id": None,
}

# 悬浮按钮外观（简约浅色卡片）
BTN_W, BTN_H = 182, 46
BTN_BG = "#F4F7FB"
BTN_EDGE = "#C7D2DE"
BTN_TEXT = "#223042"
BTN_ACCENT = "#2E7CF6"
TRANSPARENT_KEY = "#010203"  # 窗口透明色键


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


def image_to_clipboard(image: Image.Image) -> bool:
    """把 PIL 图片以 CF_DIB（32bpp BGRA，自下而上）写入剪贴板。"""
    img = image.convert("RGBA")
    width, height = img.size
    flipped = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    pixels = bytearray(flipped.tobytes())  # RGBA
    # RGBA -> BGRA
    pixels[0::4], pixels[2::4] = pixels[2::4], pixels[0::4]
    header = BITMAPINFOHEADER(
        ctypes.sizeof(BITMAPINFOHEADER), width, height, 1, 32, 0,
        len(pixels), 0, 0, 0, 0,
    )
    blob = bytes(header) + bytes(pixels)
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(blob))
    if not handle:
        return False
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        kernel32.GlobalUnlock(handle)
        return False
    ctypes.memmove(ptr, blob, len(blob))
    kernel32.GlobalUnlock(handle)
    if not user32.OpenClipboard(None):
        return False
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_DIB, handle):
            return False
        return True  # 成功后句柄归系统所有，不要 GlobalFree
    finally:
        user32.CloseClipboard()


def batch_size(cfg: dict[str, Any]) -> int:
    try:
        return max(1, min(20, int(cfg.get("batch_size", 5))))
    except (TypeError, ValueError):
        return 5


def update_button_label(text: str | None = None) -> None:
    """在主线程刷新悬浮按钮文字，显示缓冲进度。"""
    root = STATE.get("root")
    canvas = STATE.get("button_canvas")
    label_id = STATE.get("button_label_id")
    if root is None or canvas is None or label_id is None:
        return
    if text is None:
        with STATE["lock"]:
            count = len(STATE["pending_images"])
        text = f"截图 {count}/{batch_size(STATE['cfg'])} → 发送"
    try:
        root.after(0, lambda: canvas.itemconfigure(label_id, text=text))
    except Exception:
        pass


def deliver_images(images: list[Image.Image], cfg: dict[str, Any]) -> bool:
    """把一组截图依次粘贴进 WorkBuddy 输入框，最后统一回车发送。"""
    if not images:
        return True
    hwnd = find_target_window(cfg)
    if not hwnd:
        print("[error] 没有找到 WorkBuddy 窗口，请确认它正在运行", flush=True)
        return False
    try:
        focus_window(hwnd)
        click = cfg.get("input_click")
        if isinstance(click, list) and len(click) == 2:
            click_at(int(click[0]), int(click[1]))
        time.sleep(max(0.05, float(cfg.get("paste_delay", 0.35))))
        gap = max(0.15, float(cfg.get("batch_paste_delay", 0.55)))
        for idx, img in enumerate(images):
            if not image_to_clipboard(img):
                print(f"[error] 第 {idx + 1} 张写入剪贴板失败", file=sys.stderr, flush=True)
                return False
            time.sleep(0.08)
            send_paste()
            if idx < len(images) - 1:
                time.sleep(gap)
        if cfg.get("auto_send", True):
            time.sleep(max(0.05, float(cfg.get("send_delay", 0.45))))
            key_tap(VK_RETURN)
            print(f"[ok] 已发送 {len(images)} 张截图到 WorkBuddy", flush=True)
        else:
            print(f"[ok] 已粘贴 {len(images)} 张截图（未回车）", flush=True)
        return True
    except Exception as exc:
        print(f"[error] 投递失败: {exc}", file=sys.stderr, flush=True)
        return False


def flush_pending(force: bool = False) -> bool:
    """把缓冲中的截图一次性投递出去。force=True 时忽略张数阈值。"""
    if STATE["busy"]:
        return False
    with STATE["lock"]:
        count = len(STATE["pending_images"])
        limit = batch_size(STATE["cfg"])
        if count == 0 or (not force and count < limit):
            return False
        batch = list(STATE["pending_images"])
        STATE["pending_images"].clear()
    STATE["busy"] = True
    update_button_label(f"发送中 {len(batch)} 张…")
    try:
        ok = deliver_images(batch, STATE["cfg"])
        if not ok:
            with STATE["lock"]:
                STATE["pending_images"] = batch + STATE["pending_images"]
            return False
        return True
    finally:
        STATE["busy"] = False
        update_button_label()


def enqueue_image(image: Image.Image) -> None:
    """把截图加入缓冲；攒满 batch_size 张时自动触发批量发送。"""
    with STATE["lock"]:
        STATE["pending_images"].append(image)
        count = len(STATE["pending_images"])
        limit = batch_size(STATE["cfg"])
    if count < limit:
        print(f"[buffer] 已攒 {count}/{limit} 张，暂不发送", flush=True)
        update_button_label(f"截图 {count}/{limit} → 发送")
        return
    print(f"[buffer] 已攒满 {count}/{limit} 张，开始批量发送", flush=True)
    flush_pending(force=True)


def clear_pending() -> None:
    with STATE["lock"]:
        count = len(STATE["pending_images"])
        STATE["pending_images"].clear()
    print(f"[skip] 已清空缓冲中的 {count} 张截图", flush=True)
    update_button_label()


def capture_region(bbox: tuple[int, int, int, int]) -> None:
    """截图 → 加入缓冲（攒满后在工作线程内批量投递）"""
    if STATE["busy"]:
        return
    STATE["busy"] = True
    try:
        x0, y0, x1, y1 = bbox
        width, height = x1 - x0, y1 - y0
        if width < 5 or height < 5:
            print("[skip] 选区太小，已取消", flush=True)
            return
        time.sleep(0.15)  # 等遮罩窗口真正消失，避免把遮罩拍进去
        try:
            image = ImageGrab.grab(bbox=bbox)
        except Exception as exc:
            print(f"[error] 截图失败: {exc}", file=sys.stderr, flush=True)
            return
        if not isinstance(image, Image.Image):
            print("[error] 截图未返回图片", file=sys.stderr, flush=True)
            return
        # 截图成功即留档，即使稍后未发送也不丢
        save_screenshot(image, STATE["cfg"])
    finally:
        STATE["busy"] = False
    enqueue_image(image)


def start_capture(bbox: tuple[int, int, int, int]) -> None:
    """关闭遮罩后启动截图线程。"""
    overlay = STATE.get("overlay")
    if overlay is not None:
        try:
            overlay.destroy()
        except Exception:
            pass
        STATE["overlay"] = None
        STATE["canvas"] = None
    threading.Thread(target=capture_region, args=(bbox,), daemon=True).start()


def window_bbox_at(x: int, y: int, ignore_hwnd: int | None = None) -> tuple[int, int, int, int] | None:
    """双击自动识别：取鼠标下窗口的根窗口边界。"""
    point = wintypes.POINT(int(x), int(y))
    target = user32.WindowFromPoint(point)
    root = user32.GetAncestor(target, GA_ROOT) or target if target else None
    if ignore_hwnd and root and root == ignore_hwnd:
        # 遮罩本身挡住了命中测试：临时改为鼠标穿透，取下方真实窗口
        style = user32.GetWindowLongW(ignore_hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(ignore_hwnd, GWL_EXSTYLE, style | WS_EX_TRANSPARENT)
        try:
            time.sleep(0.02)
            target = user32.WindowFromPoint(point)
            root = user32.GetAncestor(target, GA_ROOT) or target if target else None
        finally:
            user32.SetWindowLongW(ignore_hwnd, GWL_EXSTYLE, style)
    if not root:
        return None
    rect = wintypes.RECT()
    if not user32.GetWindowRect(root, ctypes.byref(rect)):
        return None
    screen_w = user32.GetSystemMetrics(0)
    screen_h = user32.GetSystemMetrics(1)
    left = max(0, rect.left)
    top = max(0, rect.top)
    right = min(screen_w, rect.right)
    bottom = min(screen_h, rect.bottom)
    if right - left < 5 or bottom - top < 5:
        return None
    return (left, top, right, bottom)


def cancel_overlay() -> None:
    overlay = STATE.get("overlay")
    if overlay is not None:
        try:
            overlay.destroy()
        except Exception:
            pass
    STATE["overlay"] = None
    STATE["canvas"] = None
    STATE["drag_start"] = None
    STATE["rect_id"] = None


def show_overlay() -> None:
    if STATE["busy"] or STATE["paused"]:
        print("[skip] 忙碌或已暂停", flush=True)
        return
    if STATE.get("overlay") is not None:
        return
    root = STATE["root"]
    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    overlay = tk.Toplevel(root)
    overlay.overrideredirect(True)
    overlay.attributes("-topmost", True)
    overlay.attributes("-alpha", 0.28)
    overlay.geometry(f"{screen_w}x{screen_h}+0+0")
    overlay.configure(bg="#0B1220")
    canvas = tk.Canvas(overlay, width=screen_w, height=screen_h, bg="#0B1220",
                       highlightthickness=0, cursor="crosshair")
    canvas.pack(fill="both", expand=True)
    limit = batch_size(STATE["cfg"])
    canvas.create_text(screen_w // 2, 34,
                       text=f"按住左键圈选截图区域   ·   双击窗口自动识别   ·   攒满 {limit} 张自动发送   ·   右键取消",
                       fill="#FFFFFF", font=("Microsoft YaHei UI", 14))
    STATE["overlay"] = overlay
    STATE["canvas"] = canvas
    STATE["drag_start"] = None
    STATE["rect_id"] = None

    def on_press(event: tk.Event) -> None:
        STATE["drag_start"] = (event.x, event.y)

    def on_drag(event: tk.Event) -> None:
        start = STATE.get("drag_start")
        if not start:
            return
        x0, y0 = start
        rect_id = STATE.get("rect_id")
        if rect_id is None:
            rect_id = canvas.create_rectangle(x0, y0, event.x, event.y,
                                              outline="#FFFFFF", width=2,
                                              stipple="gray50", fill="#3B82F6")
            STATE["rect_id"] = rect_id
        else:
            canvas.coords(rect_id, x0, y0, event.x, event.y)

    def on_release(event: tk.Event) -> None:
        start = STATE.get("drag_start")
        if not start:
            return
        x0, y0 = start
        STATE["drag_start"] = None
        bbox = (min(x0, event.x), min(y0, event.y),
                max(x0, event.x), max(y0, event.y))
        # 延后执行，若紧接着收到双击事件则取消
        STATE["pending_after_id"] = overlay.after(
            420, lambda: start_capture(bbox)
        )

    def on_double(event: tk.Event) -> None:
        pending = STATE.get("pending_after_id")
        if pending:
            try:
                overlay.after_cancel(pending)
            except Exception:
                pass
        STATE["pending_after_id"] = None
        # 临时隐藏遮罩，否则命中测试会落到遮罩自身
        overlay.withdraw()
        overlay.update_idletasks()
        time.sleep(0.05)
        bbox = window_bbox_at(event.x_root, event.y_root)
        if bbox:
            print(f"[ok] 自动识别窗口区域 {bbox}", flush=True)
            start_capture(bbox)
        else:
            overlay.deiconify()
            overlay.lift()
            print("[skip] 未能识别窗口，请手动圈选", flush=True)

    def on_cancel(_: tk.Event) -> None:
        pending = STATE.get("pending_after_id")
        if pending:
            try:
                overlay.after_cancel(pending)
            except Exception:
                pass
        STATE["pending_after_id"] = None
        cancel_overlay()
        print("[skip] 已取消截图", flush=True)

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    canvas.bind("<Double-Button-1>", on_double)
    canvas.bind("<Button-3>", on_cancel)
    canvas.bind("<Escape>", on_cancel)
    canvas.focus_set()
    overlay.lift()
    print("[state] 圈选模式：左键拖拽圈选 / 双击窗口自动识别 / 右键取消", flush=True)


def round_rect(canvas: tk.Canvas, x1: int, y1: int, x2: int, y2: int,
               radius: int, **kwargs: Any) -> int:
    """用平滑多边形近似圆角矩形。"""
    points = [
        x1 + radius, y1, x2 - radius, y1,
        x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2,
        x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius,
        x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


def calibrate_input() -> None:
    """通过悬浮按钮右键菜单校准输入位置：鼠标移到输入框后点按钮。"""
    hwnd = find_target_window(STATE["cfg"])
    if not hwnd:
        print("[error] 没有找到 WorkBuddy 窗口", file=sys.stderr, flush=True)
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


def toggle_pause() -> None:
    STATE["paused"] = not STATE["paused"]
    print("[state] 已暂停" if STATE["paused"] else "[state] 已恢复", flush=True)
    root = STATE.get("root")
    if root is not None:
        root.title("截图发送（已暂停）" if STATE["paused"] else "截图发送")


def set_batch_size(value: int) -> None:
    STATE["cfg"]["batch_size"] = value
    save_config(STATE["cfg"])
    print(f"[config] 每批张数已设为 {value}", flush=True)
    update_button_label()


def show_button_menu(event: tk.Event) -> None:
    root = STATE["root"]
    with STATE["lock"]:
        count = len(STATE["pending_images"])
    limit = batch_size(STATE["cfg"])
    menu = tk.Menu(root, tearoff=0)
    menu.add_command(
        label=f"立即发送已攒 {count} 张" if count else "暂无待发截图",
        state="normal" if count and not STATE["busy"] else "disabled",
        command=lambda: threading.Thread(target=flush_pending, args=(True,), daemon=True).start(),
    )
    menu.add_command(
        label=f"清空已攒 {count} 张" if count else "清空缓冲",
        state="normal" if count and not STATE["busy"] else "disabled",
        command=clear_pending,
    )
    menu.add_separator()
    sub = tk.Menu(menu, tearoff=0)
    for value in (1, 3, 5, 8, 10):
        sub.add_radiobutton(
            label=f"每批 {value} 张",
            variable=tk.IntVar(value=limit),
            value=value,
            command=lambda v=value: set_batch_size(v),
        )
    menu.add_cascade(label=f"每批张数（当前 {limit}）", menu=sub)
    menu.add_separator()
    menu.add_command(label="继续截图" if STATE["paused"] else "暂停截图", command=toggle_pause)
    menu.add_command(label="校准输入框位置", command=lambda: threading.Thread(
        target=calibrate_input, daemon=True).start())
    menu.add_separator()
    menu.add_command(label="退出", command=root.destroy)
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()


def build_button(root: tk.Tk) -> None:
    cfg = STATE["cfg"]
    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    bx = cfg.get("button_x")
    by = cfg.get("button_y")
    if not isinstance(bx, int) or not isinstance(by, int):
        bx, by = max(20, screen_w - BTN_W - 40), 120
    bx = max(0, min(bx, screen_w - BTN_W))
    by = max(0, min(by, screen_h - BTN_H))

    root.geometry(f"{BTN_W}x{BTN_H}+{bx}+{by}")
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=TRANSPARENT_KEY)
    try:
        root.attributes("-transparentcolor", TRANSPARENT_KEY)
    except Exception:
        root.configure(bg=BTN_BG)

    canvas = tk.Canvas(root, width=BTN_W, height=BTN_H, bg=TRANSPARENT_KEY,
                       highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    round_rect(canvas, 3, 3, BTN_W - 3, BTN_H - 3, 12,
               fill=BTN_BG, outline=BTN_EDGE, width=2)
    # 简约“相机/截取”图标
    canvas.create_rectangle(14, 15, 32, 30, outline=BTN_ACCENT, width=2)
    canvas.create_polygon([18, 15, 21, 11, 26, 11, 29, 15],
                          outline=BTN_ACCENT, fill="")
    canvas.create_oval(21, 19, 26, 24, outline=BTN_ACCENT, width=2)
    label_id = canvas.create_text(41, BTN_H // 2, anchor="w",
                                  text=f"截图 0/{batch_size(cfg)} → 发送",
                                  fill=BTN_TEXT, font=("Microsoft YaHei UI", 12, "bold"))
    STATE["button_canvas"] = canvas
    STATE["button_label_id"] = label_id

    drag: dict[str, tuple[int, int] | bool] = {"offset": (0, 0), "moved": False}

    def on_press(event: tk.Event) -> None:
        drag["offset"] = (event.x, event.y)
        drag["moved"] = False

    def on_drag(event: tk.Event) -> None:
        ox, oy = drag["offset"]  # type: ignore[misc]
        nx = root.winfo_x() + event.x - ox
        ny = root.winfo_y() + event.y - oy
        if abs(event.x - ox) + abs(event.y - oy) > 3:
            drag["moved"] = True
        root.geometry(f"+{nx}+{ny}")

    def on_release(event: tk.Event) -> None:
        if drag["moved"]:
            cfg["button_x"] = int(root.winfo_x())
            cfg["button_y"] = int(root.winfo_y())
            save_config(cfg)
            return
        show_overlay()

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    canvas.bind("<Button-3>", show_button_menu)


def main() -> int:
    enable_dpi_awareness()
    if sys.platform != "win32":
        print("[error] 本工具仅支持 Windows", file=sys.stderr, flush=True)
        return 1
    cfg = load_config()
    STATE["cfg"] = cfg
    root = tk.Tk()
    root.title("截图发送")
    STATE["root"] = root
    build_button(root)
    print(f"桌面悬浮按钮已启动：左键点击 → 拖拽圈选 → 攒满 {batch_size(cfg)} 张自动发送到 WorkBuddy。", flush=True)
    print("双击目标窗口可自动识别边界；右键按钮可立即发送/清空/调整每批张数/暂停/校准/退出。", flush=True)
    root.mainloop()
    cancel_overlay()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
