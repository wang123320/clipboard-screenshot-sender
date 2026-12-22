# clipboard-screenshot-sender · 截图即提问

> Windows 桌面悬浮按钮小工具：**点一下按钮 → 鼠标圈选屏幕区域 → 截图自动粘贴并发送到 WorkBuddy 聊天框**。
> 全程不用键盘——不用 `Win+Shift+S`，不用 `Ctrl+V`，也不用回车。

## 它解决什么问题

平时用 AI 做看图问答（刷题、读图表、识别界面），每次都要「截图 → 切到聊天窗 → Ctrl+V → 回车」。这个小工具把整个流程压缩成纯鼠标操作：

- **悬浮按钮**：桌面置顶的浅色圆角按钮（150×46），可拖动、位置记忆；右键可暂停/校准/退出。
- **鼠标圈选**：点按钮 → 全屏半透明遮罩 → 按住左键拖出区域 → 松开即截图。
- **自动划分**：在目标窗口上双击，自动识别该窗口边界作为截图区域。
- **零 API 依赖**：识别与回答由当前 WorkBuddy 会话完成，不需要任何 API Key。
- **本地留档**：每张截图自动存到 `screenshots/clip_时间.png`（可关闭）。

## 快速开始

```bash
# Windows 10/11，Python 3.10+，无需管理员
pip install -r requirements.txt
python screenshot_qa.py        # 或双击 run.bat
```

1. 启动后桌面出现「截图 → 发送」按钮（WorkBuddy 保持运行并登录）。
2. 左键点击按钮，屏幕变暗。
3. 按住左键拖出区域后松开，或在目标窗口上双击。
4. 截图自动出现在 WorkBuddy 对话框并发送；AI 直接作答。

## 右键菜单

| 菜单项 | 用途 |
| --- | --- |
| 暂停截图 / 继续截图 | 临时停用按钮 |
| 校准输入框位置 | 粘贴没落进输入框时，3 秒倒计时后把鼠标放到输入框校准 |
| 退出 | 结束程序 |

遮罩上点右键（或按 Esc）可取消当前圈选。

## 配置

复制 `config.example.json` 为 `config.json`（不配置也有默认值）：

```jsonc
{
  "auto_send": true,            // false = 只粘贴不自动回车
  "paste_delay": 0.35,          // 激活窗口后等多久粘贴
  "send_delay": 0.45,           // 粘贴后等多久回车
  "save_dir": "screenshots",    // 本地留档目录，"" 关闭
  "input_click": null,          // 可选：输入框坐标 [x, y]
  "button_x": null,             // 按钮位置，拖动后自动保存
  "button_y": null,
  "target_process": "WorkBuddy-app.exe"
}
```

完整字段说明见 [`skill/references/README.md`](skill/references/README.md)。

## 技术实现

Python + tkinter（按钮/遮罩）+ ctypes（Win32）+ Pillow（截图）：

- 悬浮按钮：`overrideredirect` + `-topmost` + `-transparentcolor` 圆角卡片
- 圈选遮罩：全屏 Toplevel + Canvas 矩形绘制；延时捕获让双击自动识别能取消首次点击
- 自动窗口识别：临时隐藏遮罩 → `WindowFromPoint` + `GetAncestor(GA_ROOT)` → `GetWindowRect`
- 截图入剪贴板：`ImageGrab.grab(bbox)` → RGBA 翻转为自下而上 BGRA → `BITMAPINFOHEADER` → `SetClipboardData(CF_DIB)`
- 窗口定位：`EnumWindows` + `QueryFullProcessImageNameW` 按进程名匹配，标题兜底
- 模拟输入：`keybd_event` 完成 Ctrl+V 与回车

> 兼容性提示：Python 3.13+ 已移除 `wintypes.LRESULT`，本脚本用 `ctypes.c_ssize_t` 替代，补丁时请保持。

## 已知限制

- 这是 UI 层自动化：WorkBuddy 界面改版或焦点变化时，需要重新校准输入框或调大 `paste_delay`。
- 双击自动识别依赖目标窗口自己的边界；无边框/异形窗口可能识别不准，手动圈选即可。
- 截图留档含屏幕内容，不想要时把 `save_dir` 设为 `""`。
- 只适配 WorkBuddy；改 `target_process` / `target_title_hint` 理论上可适配其他聊天窗口。

## 作为 WorkBuddy Skill 安装

本仓库同时提供打包好的 Skill（`skill/` 目录，或直接下载 `clipboard-screenshot-sender.zip`）：

1. 下载 zip。
2. 在 WorkBuddy 中通过「安装本地技能」导入 zip，或解压到 `~/.workbuddy/skills/clipboard-screenshot-sender/`。
3. 之后对 WorkBuddy 说「帮我启动截图自动发送」，它会按照 SKILL.md 的流程部署。

## 许可证

MIT
