# 划词助手

选中文字后按下快捷键，在鼠标附近弹出一个悬浮窗，用 AI 解释这段内容；可以继续追问、固定窗口，也可以随时复制答案。
Windows 版常驻系统托盘；Linux 版没有托盘，但快捷键同样全局生效，设置、历史、暂停和退出都在设置窗口里。程序平时不占屏幕，只在你按快捷键时出现。

## 下载

- [最新版本（GitHub Releases）](https://github.com/rzc156/xuanci-agent/releases/latest)
  - `XuanCiAgent-Windows.zip`（Windows 推荐）：解压后双击 `划词助手.exe`，免安装
  - `XuanCiAgent.exe`（Windows 单文件）：直接双击运行
  - `XuanCiAgent-Linux-x86_64.tar.gz`（Ubuntu / Linux）：解压后运行 `./install.sh` 或直接执行 `xuanci-agent`

## Windows 直接使用（推荐，免安装）

1. 解压后双击 **`划词助手.exe`**。不需要安装 Python，也不需要额外的运行库。
2. 第一次启动会自动读取 OpenCode 配置：
   `%APPDATA%\opencode\opencode.json`
   （应用会读取其中的 provider、baseURL、apiKey 和模型列表，不需要另外申请 Key。）
3. 启动后右下角托盘会出现应用图标。选中一段文字，按 `Ctrl+Alt+E` 试试。

> 第一次启动会自动导入 OpenCode 的配置，并默认选择 `deepseek-flash-2` 模型。
> 如果 OpenCode 配置不可用，会自动打开设置窗口，让你手动填写接口地址、Key 和模型。
> 如果 Windows 提示“已保护你的电脑”，点「更多信息 → 仍要运行」即可（程序没有购买代码签名证书）。

## Linux 直接使用（推荐，免安装）

支持 Ubuntu 22.04 / 24.04 及大多数使用 GNOME 的 Linux 桌面，X11 和 Wayland 都可以。

1. 解压 `XuanCiAgent-Linux-x86_64.tar.gz`，进入解压出的 `xuanci-agent-linux` 目录。
2. 直接运行：
   ```bash
   chmod +x xuanci-agent
   ./xuanci-agent
   ```
   也可以运行 `./install.sh` 安装到 `~/.local/share/xuanci-agent`，
   并创建 `~/.local/bin/xuanci-agent` 命令和桌面菜单项。
3. 第一次启动会自动读取 OpenCode 配置：
   `~/.config/opencode/opencode.json`
   （或 `$XDG_CONFIG_HOME/opencode/opencode.json`；读不到时会打开设置窗口让你手动填写）。
4. 选中一段文字，按 `Ctrl+Alt+E` 试试。Linux 版读取的是 X11 的 PRIMARY 选区，
   松开鼠标后不需要再按 `Ctrl+C`；`Ctrl+Alt+X` 仍然读取剪贴板。

> Ubuntu 的 GNOME 默认使用 Wayland。此时程序会自动把三组快捷键写进
> 「系统设置 → 键盘 → 自定义快捷键」，名称以「划词助手：」开头，可以自行查看或调整。
> 如果快捷键没有生效，请确认系统设置里没有同名的快捷键冲突，或在设置窗口里换一组组合键后保存。
>
> 导出图片卡片时会尝试把 PNG 写入剪贴板：Wayland 需要安装 `wl-clipboard`，X11 需要安装 `xclip`
> （`sudo apt install wl-clipboard` 或 `sudo apt install xclip`）。没有安装时会提示，但图片仍会正常保存。

## Windows 从源码运行（开发/修改用）

1. 安装 **Python 3.10+**（开发环境为 Python 3.14），并加入 PATH。
2. 确保 OpenCode 的配置文件存在且可正常使用（路径同上）。
3. 双击 **`windows\启动（无控制台）.vbs`**（推荐，完全无窗口），或双击 **`windows\启动.bat`**；
   也可以在仓库根目录运行 `python windows\run.py`。
4. 修改代码后如需重新打包 exe，运行 `python windows\build.py`（需要先 `pip install pyinstaller`）。

## Linux 从源码运行（开发/修改用）

1. 安装 Python 3.10+ 和 Tk：
   ```bash
   sudo apt install python3 python3-tk
   ```
2. 确保 OpenCode 的配置文件存在且可正常使用：`~/.config/opencode/opencode.json`。
3. 在仓库根目录运行：
   ```bash
   python3 linux/run.py
   ```
   也可以直接执行 `linux/start.sh`。常用的调试参数：`--settings` 直接打开设置，`--demo` 用示例文字弹窗，`--no-hook` 不启用鼠标选区监听。
4. 打包 Linux 单文件版本：
   ```bash
   python3 -m pip install pyinstaller
   python3 linux/build.py
   ```
   产物在 `release/XuanCiAgent-Linux-x86_64.tar.gz`。


## 怎么用

| 操作 | 效果 |
| --- | --- |
| 选中文字后按 `Ctrl+Alt+E` | 解释当前选中的文字并弹出窗口（默认方式） |
| `Ctrl+Alt+X` | 解释当前剪贴板里的文字 |
| `Ctrl+Alt+S` | 打开设置 |
| 在弹窗底部输入内容后回车 | 基于当前选中文字继续追问，自动滚到最新回答 |
| 在弹窗回答里拖动选中文字 | 选中后按 `Ctrl+C` 或右键复制，不会触发新的划词解释 |
| 右键选中文字 →「用选中文字追问」 | 把这段文字直接作为下一个问题发送 |
| 右键选中文字 →「解释选中文字（新对话）」 | 用这段文字重新发起一次解释，不会污染当前追问上下文 |
| 点标题栏的「复制」 | 复制当前答案（没有答案时复制选中的原文） |
| 点标题栏的「固定」 | 固定窗口：点外部不再关闭，方便边看边追问；再点「已固定」取消 |
| 点标题栏的「⋯」 | 生成图片卡片、用 AI 生成示意图、打开历史记录、打开图片文件夹 |
| 托盘右键 →「历史记录…」 | 查看过去的解释；单击选中，双击记录或点「继续追问」回到当时的对话 |
| 点弹窗外部 / 点「✕」 | 关闭弹窗（固定状态下点外部不关闭；「✕」始终可以关闭） |
| 弹窗获得焦点后按 `Esc` | 关闭弹窗 |
| 拖动标题栏 | 移动弹窗位置 |
| 拖动右下角 `◢` | 调整弹窗大小（会自动记住） |
| 托盘图标右键 | 暂停划词、解释剪贴板、设置、开机自启、退出（仅 Windows） |
| 托盘图标双击 | 打开设置（仅 Windows） |
| 设置窗口底部按钮 | 暂停 / 启用划词、历史记录、退出（仅 Linux） |
| Linux 选中文字后按快捷键 | 直接读取 PRIMARY 选区，不需要先按 `Ctrl+C` |

> 快捷键都可以改：设置 →「快捷键」，点进输入框后直接按新的组合键即可。
> 如果录入了重复的组合键，保存时会提示。
> Linux Wayland 下保存快捷键后会同步到 GNOME 的「自定义快捷键」，由系统负责触发。

## 设置说明

- **模型服务 → 使用 OpenCode 中配置的接口**（默认）
  自动读取 OpenCode 配置。可以切换服务提供方和模型，「测试连接」会真实发一个最小请求。
- **模型服务 → 手动填写**
  可填写任意 OpenAI 兼容接口：Base URL（到 `/v1` 为止）、API Key、模型名。
- **解释方式**
  可修改系统提示词（比如改成「翻译成中文」「只给结论」），以及单次最多解释多少字。
- **触发与行为**
  默认只有按快捷键才弹出窗口。这里的「拖拽划词 / 双击选词」是可选功能，勾选后松开鼠标或双击也会自动弹出；
  还可以关闭剪贴板恢复、调整复制前等待时间、开启开机自启。
- **快捷键**
  点进输入框后直接按组合键录制（例如 `Ctrl+Alt+Q`），三组快捷键都可以改，点「恢复默认」可还原。
  `F1`–`F24` 可以单独使用，其他按键需要搭配 Ctrl / Alt / Shift / Win。
- **公式、图片与历史**
  默认开启 LaTeX 公式渲染：行内 `$...$` 会显示为紧凑公式，独立 `$$...$$` 会单独成块。
  「图片卡片宽度」控制导出 PNG 的宽度，越大越清晰。
  「AI 示意图模型」留空时会自动从当前服务里挑选图片模型；接口不支持 `/images/generations` 时会提示，
  但不影响本地图片卡片导出。「保存解释历史」可以关闭，历史条数也可调整。

## 公式、图片与历史

- **追问与固定**：在弹窗底部输入内容后按回车即可连续追问，发送后会自动滚到最新回答。
  点标题栏的「固定」后，点击窗口外部不会再自动关闭，可以一边看原文一边追问；
  固定状态下仍可用「✕」或 `Esc` 主动关闭，关闭后下次弹窗恢复默认的「点击外部关闭」。
- **选中复制与追问**：回答区可以用鼠标拖动选中文字；按 `Ctrl+C` 复制选中内容，没有选中时复制整段回答。
  右键菜单提供「复制选中文字 / 用选中文字追问 / 解释选中文字（新对话） / 复制全部回答 / 全选 / 取消选择」。
  弹窗内的选择不会被当成新的划词选区，所以复制窗口里的文字不会又弹出一次解释。
- **公式渲染**：回答中的 `$a^2+b^2=c^2$`、`$$\int_0^1 x^2 dx$$` 等 LaTeX 公式会直接排版显示，
  支持分式、根式、上下标、求和/积分、矩阵、`\text{}`、`\mathrm{}` 等常见写法，不依赖任何第三方库。
- **图片卡片**：点弹窗右上角「⋯ → 生成图片卡片」，会把选中的文字和整段解释（含追问）排成一张 PNG，
  自动保存到「图片\\划词助手」，并复制到剪贴板，可以直接粘贴到聊天窗口或文档里。
- **AI 示意图**：点「⋯ → 用 AI 生成示意图」，会根据选中文字和解释要点请求图片生成接口；
  成功后自动打开预览窗口。是否自动打开可以在设置里关闭。
- **历史记录**：每次解释完成后自动保存（可在设置里关闭）。托盘右键 →「历史记录…」，
  支持搜索、复制解释、重新生成图片卡片、删除单条或清空；进入时会自动选中最近一条，
  双击记录或点底部「继续追问」即可回到浮窗继续对话。
  搜索会同时匹配选中原文、回答、模型和所有追问内容；列表里会显示最近 3 条追问摘要，
  其余追问可以双击记录查看完整对话。历史保存在本机，不会上传。

## 数据与日志

Windows：

- 配置：`%APPDATA%\XuanCiAgent\config.json`
- 历史：`%APPDATA%\XuanCiAgent\history.jsonl`
- 图片：`图片\划词助手`（用户图片文件夹下）
- 日志：`%APPDATA%\XuanCiAgent\logs\app.log`

Linux（遵循 XDG 目录）：

- 配置：`~/.config/xuanci-agent/config.json`
- 历史：`~/.config/xuanci-agent/history.jsonl`
- 图片：`~/图片/划词助手`（或 `xdg-user-dir PICTURES` 下的「划词助手」）
- 日志：`~/.config/xuanci-agent/logs/app.log`
- 开机自启：`~/.config/autostart/xuanci-agent.desktop`

遇到问题先看日志。日志按 1MB 轮转，保留最近 3 份。

## 常见问题

**选中文字按快捷键没反应？**

- 按下快捷键后可以直接松开，程序会先等你松开 Ctrl/Alt，再模拟复制；如果一直按着不放，超过 2 秒会按普通复制处理。
- 某些应用（部分游戏、终端、以管理员身份运行的程序）会拦截模拟的 `Ctrl+C`，或者与普通权限程序不在同一层级。可以选中文字后按你设置的「解释选中的文字」快捷键，或按「解释剪贴板」快捷键处理已经复制到剪贴板的内容。
- 如果刚刚点过弹窗或设置窗口，鼠标钩子会忽略这些区域，避免把窗口里的文字当成新选区。
- 快捷键可能被其他程序占用：设置 →「快捷键」换一个组合键；日志里会记录注册失败的原因。
- 托盘右键 →「暂停划词」如果被勾选，也会不响应；再点一次「启用划词」。
- Linux 版：确认快捷键没有被 GNOME 系统设置里的其他自定义快捷键占用。X11 会话下日志会记录 `XGrabKey` 失败原因；Wayland 下请在「系统设置 → 键盘 → 自定义快捷键」里检查「划词助手：」开头的三项。

**Linux 下选中文字后按快捷键没反应？**

- Linux 读取的是 X11 PRIMARY 选区（鼠标选中后自动复制到主选区），不需要再按 `Ctrl+C`。如果应用本身不支持 PRIMARY 选区（少数 Electron / 终端程序），可以改用 `Ctrl+Alt+X` 解释剪贴板。
- Wayland 下全局快捷键由 GNOME 托管，修改快捷键后请稍等一两秒再试；如果仍然无效，注销后重新登录。
- 设置窗口底部可以暂停/启用划词、打开历史记录或退出程序；Linux 版没有托盘图标。

**第一次回答很慢？**

不同模型延迟差异很大。可以在设置里换模型。应用默认选 `deepseek-flash-2`；
它是推理模型，通常先思考十几秒到两三分钟，弹窗状态栏会显示「正在推理… 已思考 N 字」。
设置里点「测试连接」可以快速比较其他模型。

**弹窗挡住内容 / 位置不合适？**

弹窗会尽量出现在鼠标右下方，并自动避开屏幕边缘；可以拖动标题栏移动，拖动右下角改大小。

**提示「没有找到可用的模型服务」？**

检查 OpenCode 配置文件路径和 JSON 格式，或在设置里点「重新读取 OpenCode 配置」，
也可以切换到「手动填写」。

**想彻底退出？**

Windows：托盘图标右键 →「退出」。Linux：打开设置 → 底部「退出」按钮。
之后开机自启也不会再生效（如果开启过，请在设置里取消）。

## 技术细节

- 纯 Python 标准库实现：`tkinter` + `ctypes`，不需要 `pip install` 任何依赖。
- 划词捕获：
  - Windows：按快捷键时模拟 `Ctrl+C` 读取当前选区，读取完成后会把剪贴板恢复成原来的内容（可在设置里关闭）；
    可选的鼠标钩子（`WH_MOUSE_LL`）仍保留，用于手动开启的拖拽/双击自动弹出。
  - Linux：读取 X11 的 PRIMARY 选区（Tk `selection_get`），不模拟 `Ctrl+C`，也不改动剪贴板；
    拖拽/双击自动弹出同样通过 `XQueryPointer` 轮询实现。
- 全局快捷键：
  - Windows：`RegisterHotKey`。
  - Linux X11：`XGrabKey`（`ctypes` 调用 libX11）。
  - Linux Wayland + GNOME：通过 `gsettings` 安装 GNOME 自定义快捷键，按键由系统触发
    单次命令（`--explain-selection` / `--explain-clipboard` / `--settings`），再经 Unix socket IPC
    交给常驻实例。
- 模型调用：OpenAI 兼容的 `/chat/completions` 流式接口（SSE），边生成边显示。
- 公式排版：`mathfmt.py` 用纯标准库把 LaTeX 解析为绘制指令，`mathview.py` 在 Tk Canvas 上渲染；
  导出图片时复用同一套排版结果，Windows 用 GDI 绘制，Linux 用 libcairo 绘制，再自行编码 PNG。
- 图片卡片：共用排版在 `common/card_base.py`；`windows/card.py` 使用 GDI，`linux/card.py` 使用 cairo。
  Windows 下可直接写入剪贴板（CF_DIB）；Linux 下调用 `wl-copy` 或 `xclip`。
- AI 配图：调用 OpenAI 兼容的 `/images/generations`，兼容 `b64_json` 和图片 URL 两种返回格式。
- 历史：`history.py` 使用 JSONL 保存在本机配置目录，支持增删改查和条数上限。
- 托盘图标：Windows 直接调用 `Shell_NotifyIconW`；Ubuntu GNOME 不支持 XEmbed 托盘，
  因此 Linux 版把暂停、历史、退出放到设置窗口底部，并用 `notify-send` 发送提示。
- 单实例运行：Windows 用命名互斥量，Linux 用 Unix socket；重复启动会把命令转给已运行实例。

## 文件结构

源码按平台拆分：`common/` 放共用代码，`windows/` 与 `linux/` 只放各自平台的实现和启动脚本。

```
划词助手/
├─ README.md
├─ assets/                     # 各平台共用的应用图标
├─ common/                     # 各平台共用代码
│  ├─ main.py                  # 程序入口、事件循环、问答流程
│  ├─ config.py                # 配置读写、OpenCode 配置解析、开机自启
│  ├─ ai.py                    # 流式 API 客户端
│  ├─ ipc.py                   # Linux Unix socket 单实例（其他平台自动跳过）
│  ├─ platform_util.py         # XDG 目录、通知、打开文件、启动命令
│  ├─ hotkeys.py               # 快捷键解析、格式化、默认值
│  ├─ ui_popup.py              # 悬浮解释窗
│  ├─ ui_settings.py           # 设置窗口
│  ├─ ui_history.py            # 解释历史窗口
│  ├─ ui_preview.py            # AI 示意图预览窗口
│  ├─ card_base.py             # 平台无关的 Markdown / 公式排版与 PNG 编码
│  ├─ history.py               # 解释历史存取（JSONL）
│  ├─ mathfmt.py               # LaTeX 解析与排版
│  ├─ mathview.py              # Tk Canvas 公式渲染
│  ├─ theme.py                 # 配色、字体、DPI、Markdown 渲染
│  └─ icons.py                 # 图标生成
├─ windows/                    # Windows 专用代码与启动脚本
│  ├─ run.py                   # Windows 入口
│  ├─ capture.py               # 鼠标钩子、Ctrl+C、剪贴板快照/恢复
│  ├─ tray.py                  # 托盘图标、菜单、RegisterHotKey
│  ├─ card.py                  # GDI 绘制与 CF_DIB 剪贴板
│  ├─ build.py                 # 打包 Windows exe
│  ├─ 启动.bat                 # 从源码启动（会短暂出现控制台）
│  └─ 启动（无控制台）.vbs     # 从源码启动（推荐，无窗口）
└─ linux/                      # Linux 专用代码与启动脚本
   ├─ run.py                   # Linux 入口
   ├─ capture.py               # PRIMARY 选区、鼠标轮询
   ├─ tray.py                  # X11 / GNOME Wayland 快捷键与通知
   ├─ card.py                  # cairo 绘制与 wl-copy / xclip
   ├─ x11.py                   # X11 ctypes 后端（光标、工作区、XGrabKey）
   ├─ build.py                 # 打包 Linux 单文件
   └─ start.sh                 # 从源码启动
```
