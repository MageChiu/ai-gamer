# ai-gamer · Python 实现

跨平台（重 Windows / macOS 仅作开发测试）的窗口键鼠**录制 / 回放**工具。

## 目录结构

```
py/
├── app/
│   ├── main.py                 # 入口
│   ├── core/
│   │   ├── event_model.py      # 事件 / 脚本数据结构
│   │   ├── storage.py          # JSON 存取
│   │   ├── recorder.py         # 录制器（pynput 监听）
│   │   ├── player.py           # 回放器（pynput 注入）
│   │   └── hotkey.py           # 全局热键
│   ├── platform/
│   │   ├── base.py             # 抽象接口 + WindowInfo
│   │   ├── win.py              # Windows 实现（pywin32）
│   │   └── mac.py              # macOS 实现（Quartz / AppKit）
│   └── gui/
│       └── main_window.py      # Tkinter 主界面
├── build/
│   └── pyinstaller.spec        # Windows 打包配置
├── scripts/                    # 录制脚本默认存放目录
├── requirements.txt            # 公共依赖
└── requirements-win.txt        # Windows 专属依赖
```

## 安装

### macOS（开发期）

```bash
cd py
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# macOS 还需要 pyobjc 提供 Quartz / AppKit；系统 Python 通常自带，
# 若 import 失败再装：
# pip install pyobjc-framework-Quartz pyobjc-framework-Cocoa
```

首次运行会被系统拦截，需在 **系统设置 → 隐私与安全 → 辅助功能 / 输入监控** 里把当前终端 / Python 加入白名单。

### Windows（运行 / 发布）

```bat
cd py
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt -r requirements-win.txt
```

## 运行

```bash
python -m app.main
```

操作流程：
1. 选择「目标窗口」（可点"刷新"重新枚举）。
2. **F9**：开始 / 停止录制（也可点界面按钮）。
3. **F10**：开始 / 停止回放。
4. **Esc**：紧急中止当前录制 / 回放。
5. 录制后可"保存脚本"，下次"加载脚本"再回放。

脚本是一份普通 JSON，便于查看与二次编辑。

## Windows 打包

在 Windows 机器上：

```bat
pip install pyinstaller
pyinstaller build/pyinstaller.spec
```

产物位于 `dist/ai-gamer/ai-gamer.exe`。
后续可用 Inno Setup / NSIS 制作安装器，按需做代码签名。

## 已知限制

- 部分 DirectInput 游戏不响应 pynput 注入，后续可接入 `pydirectinput` 备选注入路径。
- macOS 上的窗口前置只激活进程，不强制把目标窗口放最前；这对开发测试已够用。
- 高 DPI：Windows 上启动时已设置 Per-Monitor V2，仍建议在录制 / 回放使用相同的缩放设置。
