---
name: clipboard-screenshot-sender
description: This skill should be used when the user wants to set up or use a "screenshot auto-delivery" tool on Windows — a tray-resident background program that watches the clipboard and automatically pastes+send any newly copied image into the current WorkBuddy chat input box, so the user only needs to press a screenshot hotkey (e.g. Win+Shift+S) and the image is sent for AI to answer. Trigger words: 截图自动发送, 剪贴板投递, 一键截图问答, screenshot auto send, clipboard watcher, 托盘常驻截图工具.
agent_created: true
---

# Clipboard Screenshot Sender（截图自动投递）

## Overview

A Windows tray-resident Python tool (`scripts/screenshot_qa.py`, ~600 lines, pure ctypes + Pillow, no GUI framework) that watches the clipboard. When a **new image** appears in the clipboard (from any screenshot tool or file copy), it automatically:

1. finds the WorkBuddy window (by process name / title hint),
2. brings it to the foreground and pastes with simulated `Ctrl+V`,
3. presses Enter to send (configurable).

Recognition and answering are done by the current WorkBuddy session itself — **no API key, no model calls**. The user workflow becomes: screenshot → (nothing else) → the question appears in the chat.

## Quick Start (installation & launch)

1. Requirements: Windows 10/11, Python 3.10+, `Pillow>=10.0.0` (see `scripts/requirements.txt`). No admin rights needed.
2. Install dependency: `py -3 -m pip install -r scripts/requirements.txt`
3. Copy `scripts/` to any local folder, optionally copy `config.example.json` to `config.json` next to the script.
4. Launch via `scripts/run.bat` (or `py -3 screenshot_qa.py`). A tray icon appears (bottom-right, may be under hidden icons).
5. Ensure WorkBuddy is running and logged in.

Usage flow: user takes any screenshot → within ~0.4 s the tool activates WorkBuddy, pastes, and sends.

## Tray menu

- **暂停监听 / 继续监听** — pause auto-send (e.g. when copying images for other work).
- **校准输入框位置** — 3 s countdown, then records mouse coordinates as the input-box position; use if paste does not land in the input box.
- **退出** — stop the program.

## Configuration

Copy `scripts/config.example.json` to `config.json` beside the script. Defaults work without a config file. Key fields:

| field | default | meaning |
| --- | --- | --- |
| `auto_send` | `true` | `true`: paste then auto-Enter; `false`: paste only. |
| `poll_interval_ms` | `400` | clipboard polling interval (ms). |
| `image_settle` | `0.25` | seconds to wait for image data to finish writing. |
| `after_send_cooldown` | `1.5` | cooldown after sending; clipboard changes are ignored, prevents self-trigger loops. |
| `paste_delay` / `send_delay` | `0.35` / `0.45` | delays (s) before paste / before Enter after window activation. |
| `save_dir` | `screenshots` | archive every delivered image locally; `""` disables. |
| `input_click` | `null` | optional `[x, y]` input-box coordinates; calibrate via tray menu otherwise. |
| `target_process` / `target_title_hint` | `WorkBuddy-app.exe` / `WorkBuddy` | how the WorkBuddy window is located. |

## How it works (implementation notes for troubleshooting)

- Clipboard polling via `GetClipboardSequenceNumber` + `OpenClipboard`/`GetClipboardData(CF_DIB/CF_DIBV5)`; images are parsed with Pillow (`ImageGrab`-independent DIB decoding). Text/file copies are ignored.
- Window location: `EnumWindows` → match `target_process` via `QueryFullProcessImageNameW`, fallback to title hint. `SetForegroundWindow` + simulated `SendInput` for paste, `keybd_event` for Enter.
- Deduplication: last sequence number + busy flag + post-send cooldown ensure each image is delivered once and the tool's own paste does not re-trigger.
- Tray: native `NOTIFYICONDATAW` (no tkinter needed). Python 3.13+ compatibility note: `wintypes.LRESULT` no longer exists — the script uses `ctypes.c_ssize_t` for LRESULT and `c_void_p` for HGLOBAL; keep these when patching.
- Console prints `[ok]` / `[skip]` / `[error]` lines for verifying the pipeline.

## Known limitations & safety

- UI-level automation: if the WorkBuddy UI changes, or focus lands elsewhere, recalibrate the input box or raise `paste_delay`.
- The tool steals focus and presses Enter: pause it via the tray menu before typing elsewhere while copying images. Any image copied (including sensitive ones) goes to the current WorkBuddy chat.
- Paste appends to unsent draft text in the input box.
- Auto-start: place a shortcut to `run.bat` in `shell:startup` if wanted (not done by default).

## References

- `references/README.md` — the full user-facing documentation (功能范围、交互流程、权限说明、配置表、已知限制). Load when the user asks detailed usage questions.
- `scripts/` — the deployable tool itself: `screenshot_qa.py` (main program), `run.bat` (launcher), `requirements.txt`, `config.example.json`.
