# clipboard-screenshot-sender · 截图即提问

> Windows 托盘常驻小工具：**截图放进剪贴板，自动粘贴并发送到 WorkBuddy 聊天框**。
> 你的操作只有一步：`Win+Shift+S` 截图 → 题目自动出现在对话里 → AI 直接作答。

## 它解决什么问题

平时用 AI 做看图问答（刷题、读图表、识别界面），每次都要「截图 → 切到聊天窗 → Ctrl+V → 回车」。这个小工具把后面三步全部自动化：

- **剪贴板监听**：约 0.4 秒内检测到新图片，自动激活 WorkBuddy、模拟 `Ctrl+V` 粘贴、回车发送。
- **托盘后台常驻**：没有悬浮按钮，不打断工作；右键托盘图标可暂停/继续、校准输入框、退出。
- **零 API 依赖**：识别与回答由当前 WorkBuddy 会话完成，不需要任何 API Key。
- **防误发**：只响应图片（文字/文件复制不触发）；同图去重、发送后冷却防循环。
- **本地留档**：每张投递的图自动存到 `screenshots/clip_时间.png`（可关闭）。

## 快速开始

```bash
# Windows 10/11，Python 3.10+，无需管理员
pip install -r requirements.txt
python screenshot_qa.py        # 或双击 run.bat
```

1. 启动后托盘出现小箭头图标（WorkBuddy 保持运行并登录）。
2. 用任意截图工具截图（图片进入剪贴板）。
3. 约 0.4 秒后图片自动被发送到 WorkBuddy 对话框。

## 托盘菜单

| 菜单项 | 用途 |
| --- | --- |
| 暂停监听 / 继续监听 | 复制图片做别的事时临时停用 |
| 校准输入框位置 | 粘贴没落进输入框时，3 秒倒计时后点一下输入框校准 |
| 退出 | 结束程序 |

## 配置

复制 `config.example.json` 为 `config.json`（不配置也有默认值）：

```jsonc
{
  "auto_send": true,            // false = 只粘贴不自动回车
  "poll_interval_ms": 400,      // 剪贴板轮询间隔
  "after_send_cooldown": 1.5,   // 发送后冷却，防自触发
  "paste_delay": 0.35,          // 激活窗口后等多久粘贴
  "save_dir": "screenshots",    // 本地留档目录，"" 关闭
  "input_click": null,          // 可选：输入框坐标 [x, y]
  "target_process": "WorkBuddy-app.exe"
}
```

完整字段说明见 [`skill/references/README.md`](skill/references/README.md)。

## 技术实现

纯 Python（~600 行），`ctypes` 调用 Win32 API + Pillow，无 GUI 框架、无第三方窗口库：

- 剪贴板：`GetClipboardSequenceNumber` 轮询 + `CF_DIB/CF_DIBV5` 读取，Pillow 解码
- 窗口定位：`EnumWindows` + `QueryFullProcessImageNameW` 按进程名匹配，标题兜底
- 模拟输入：`SendInput` 粘贴、`keybd_event` 回车
- 托盘：原生 `NOTIFYICONDATAW`（不需要 tkinter）
- 去重防循环：序列号 + 忙碌标志 + 发送后冷却

> 兼容性提示：Python 3.13+ 已移除 `wintypes.LRESULT`，本脚本用 `ctypes.c_ssize_t` 替代，补丁时请保持。

## 已知限制

- 这是 UI 层自动化：WorkBuddy 界面改版或焦点变化时，需要重新校准输入框或调大 `paste_delay`。
- 工具会抢焦点并回车发送——正在别处打字时复制图片会被切走，此时先从托盘暂停。
- 只适配 WorkBuddy；改 `target_process` / `target_title_hint` 理论上可适配其他聊天窗口。

## 作为 WorkBuddy Skill 安装

本仓库同时提供打包好的 Skill（`skill/` 目录，或直接下载 `clipboard-screenshot-sender.zip`）：

1. 下载 zip。
2. 在 WorkBuddy 中通过「安装本地技能」导入 zip，或解压到 `~/.workbuddy/skills/clipboard-screenshot-sender/`。
3. 之后对 WorkBuddy 说「帮我装/配置截图自动发送」，它会按照 SKILL.md 的流程帮你部署。

## 许可证

MIT
