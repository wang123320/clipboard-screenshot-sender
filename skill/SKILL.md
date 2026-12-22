---
name: clipboard-screenshot-sender
description: This skill should be used when the user wants a Windows desktop floating-button tool that captures screen regions with the mouse and auto-sends them in batches into the current WorkBuddy chat — no keyboard steps required. Click the always-on-top button, drag to marquee-select an area (or double-click a window to auto-detect its bounds); screenshots are buffered and all pasted+sent once the batch is full (default 5). Trigger words: 截图自动发送, 悬浮按钮截图, 框选截图发送, 攒满5张发送, 批量截图发送, 不用键盘截图, 桌面截图按钮, screenshot auto send, mouse region capture.
agent_created: true
---

# Clipboard Screenshot Sender（桌面悬浮按钮 · 鼠标圈选 · 攒满 5 张批量发送）

## Overview

A Windows desktop tool (`scripts/screenshot_qa.py`, tkinter + ctypes + Pillow) that puts a small always-on-top rounded button on the desktop. It shows the live buffer progress, e.g. `截图 3/5 → 发送`. **No keyboard input is needed** for the whole flow:

1. Left-click the button → full-screen translucent marquee overlay appears.
2. Drag with the mouse to select a region (or double-click a target window to auto-detect its bounds).
3. The screenshot is archived and held in an in-memory buffer — nothing is sent yet.
4. Once `batch_size` images (default **5**) are buffered, each is written to the clipboard as CF_DIB, WorkBuddy is activated, simulated `Ctrl+V` appends them one by one into the input box, and a single Enter sends the whole batch.

The current WorkBuddy session performs recognition and answering — **no API key, no model calls**. This is the mouse-only, keyboard-free evolution of the earlier clipboard-polling version; the user explicitly requires a desktop button, mouse region selection, and batching before send.

## Quick Start (installation & launch)

1. Requirements: Windows 10/11, Python 3.10+, `Pillow>=10.0.0` (see `scripts/requirements.txt`); tkinter comes with Python. No admin rights needed.
2. Install dependency: `py -3 -m pip install -r scripts/requirements.txt`
3. Copy `scripts/` to a local folder; optionally copy `config.example.json` to `config.json` next to the script.
4. Launch via `scripts/run.bat` (or `py -3 screenshot_qa.py`). A 182x46 light rounded button labeled `截图 0/5 → 发送` appears on the desktop, draggable and position-persistent.
5. Ensure WorkBuddy is running and logged in.

Usage: click the button → drag over the area (or double-click a window) → repeat for 5 captures → the batch is pasted and sent automatically. Right-click the overlay cancels the current marquee; right-click the button opens its menu.

## Button right-click menu

- **立即发送已攒 N 张** — flush the buffer before reaching the threshold (disabled when empty/busy).
- **清空已攒 N 张** — discard buffered captures.
- **每批张数（当前 N）** — submenu: 1 / 3 / 5 / 8 / 10; choosing 1 restores single-image immediate send.
- **暂停截图 / 继续截图** — temporarily disable the button.
- **校准输入框位置** — 3 s countdown, then records mouse position as input-box coordinates; use if paste does not land in the input box.
- **退出** — stop the program.

## Configuration

Copy `scripts/config.example.json` to `config.json` beside the script. Defaults work without a config file.

| field | default | meaning |
| --- | --- | --- |
| `auto_send` | `true` | `true`: paste then auto-Enter; `false`: paste only. |
| `batch_size` | `5` | number of captures buffered before auto-send (1–20; `1` = immediate send). |
| `batch_paste_delay` | `0.55` | interval (s) between pastes inside a batch; raise if images are dropped. |
| `paste_delay` / `send_delay` | `0.35` / `0.45` | delays (s) before first paste / before Enter. |
| `save_dir` | `screenshots` | archive every captured image locally immediately; `""` disables. |
| `input_click` | `null` | optional `[x, y]` input-box coordinates; calibrate via button menu. |
| `button_x` / `button_y` | `null` | floating button position; dragging the button saves it automatically. |
| `target_process` / `target_title_hint` | `WorkBuddy-app.exe` / `WorkBuddy` | how the WorkBuddy window is located. |

## How it works (implementation notes for troubleshooting)

- Floating button: tkinter `Tk` with `overrideredirect(True)`, `-topmost`, and `-transparentcolor` key for rounded corners; canvas draws the pill, camera icon and live label; press/drag/release distinguishes moving the button from clicking it.
- Marquee overlay: `Toplevel` full-screen with alpha ~0.28; `ButtonPress-1`/`B1-Motion`/`ButtonRelease-1` draw the selection rect. A 420 ms deferred capture lets `Double-Button-1` cancel a stray first-click capture.
- Auto window bounds: double-click temporarily hides the overlay so `WindowFromPoint` + `GetAncestor(GA_ROOT)` hit the real window beneath, then `GetWindowRect` supplies the bbox.
- Buffering: `STATE["pending_images"]` guarded by `STATE["lock"]`; `enqueue_image()` triggers `flush_pending()` when count reaches `batch_size`. On delivery failure the batch is put back at the head of the buffer so no image is lost. `update_button_label()` marshals UI text changes onto the Tk main thread via `root.after`.
- Screenshot → clipboard: PIL `ImageGrab.grab(bbox)` → RGBA flipped bottom-up → BGRA → `BITMAPINFOHEADER` (32 bpp BI_RGB) → `GlobalAlloc`/`GlobalLock` → `SetClipboardData(CF_DIB)`. Do not free the global handle after a successful `SetClipboardData`.
- Delivery: `EnumWindows` → match process name via `QueryFullProcessImageNameW` (title hint fallback) → `SetForegroundWindow` + AttachThreadInput → for each image: `image_to_clipboard` + simulated `Ctrl+V` via `keybd_event` → one Enter at the end.
- Python 3.13+ note: `wintypes.LRESULT` no longer exists — script uses `ctypes.c_ssize_t` for LRESULT and `c_void_p` for HGLOBAL; preserve this when patching.
- Console prints `[buffer]` / `[ok]` / `[skip]` / `[error]` lines for diagnosing the pipeline.

## Known limitations & safety

- UI-level automation: if the WorkBuddy UI changes or focus lands elsewhere, recalibrate the input box or raise `paste_delay` / `batch_paste_delay`.
- If the chat input replaces rather than appends images on repeated pastes, raise `batch_paste_delay` to ≥0.8; if still unreliable set `batch_size` to 1.
- Double-click auto-detect depends on the target window's own bounds; borderless/custom windows may need manual marquee selection.
- The tool steals focus and presses Enter: use the pause menu if you need the desktop for other work.
- Captured images are archived to `save_dir` by default — set `""` if screenshots may contain sensitive content.
- Auto-start: place a shortcut to `run.bat` in `shell:startup` if wanted (not done by default).

## References

- `references/README.md` — full user-facing doc (功能范围、交互流程、权限、配置表、限制). Load when the user asks detailed usage questions.
- `scripts/` — deployable tool: `screenshot_qa.py` (main), `run.bat` (launcher), `requirements.txt`, `config.example.json`.
