"""Tkinter 主窗口：选择目标窗口 → 录制 → 保存 → 回放。"""

from __future__ import annotations

import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional

from ..core.event_model import Script
from ..core.hotkey import HotkeyManager
from ..core.player import Player, WindowNotFoundError
from ..core.recorder import Recorder
from ..core.storage import default_scripts_dir, load_script, save_script
from ..platform import get_platform
from ..platform.base import WindowInfo


# macOS 上同时跑多个 pynput Listener + Tkinter 容易触发 ObjC 层 trace trap，
# 因此开发期在 mac 上暂不启用全局热键，仅用界面按钮控制。
ENABLE_GLOBAL_HOTKEYS = sys.platform != "darwin"


class MainWindow:
    def __init__(self) -> None:
        self.platform = get_platform()
        self.platform.enable_dpi_awareness()

        self.root = tk.Tk()
        self.root.title("ai-gamer · 录制回放工具")
        self.root.geometry("640x420")

        self._windows: List[WindowInfo] = []
        self._selected_window: Optional[WindowInfo] = None
        self._recorder: Optional[Recorder] = None
        self._player: Optional[Player] = None
        self._script: Optional[Script] = None

        self._build_ui()

        # 全局热键（macOS 上禁用，避免与录制 Listener 冲突触发 trace trap）
        self._hotkeys: Optional[HotkeyManager] = None
        if ENABLE_GLOBAL_HOTKEYS:
            self._hotkeys = HotkeyManager()
            self._hotkeys.bind("f9", self._on_hotkey_record)
            self._hotkeys.bind("f10", self._on_hotkey_play)
            self._hotkeys.bind("esc", self._on_hotkey_stop)
            self._hotkeys.start()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._refresh_windows()

    # ---------- UI ----------
    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 4}

        # 顶部：窗口选择
        frm_top = ttk.LabelFrame(self.root, text="目标窗口")
        frm_top.pack(fill="x", **pad)

        self.cmb_window = ttk.Combobox(frm_top, state="readonly")
        self.cmb_window.pack(side="left", fill="x", expand=True, padx=8, pady=8)
        self.cmb_window.bind("<<ComboboxSelected>>", self._on_window_selected)

        ttk.Button(frm_top, text="刷新", command=self._refresh_windows).pack(
            side="left", padx=4, pady=8
        )

        # 中部：录制 / 回放控制
        ctrl_title = (
            "操作 (热键: F9 录制 / F10 回放 / Esc 停止)"
            if ENABLE_GLOBAL_HOTKEYS
            else "操作 (macOS 暂不启用全局热键，请使用界面按钮)"
        )
        frm_ctrl = ttk.LabelFrame(self.root, text=ctrl_title)
        frm_ctrl.pack(fill="x", **pad)

        self.btn_record = ttk.Button(frm_ctrl, text="开始录制", command=self._toggle_record)
        self.btn_record.pack(side="left", padx=8, pady=8)

        self.btn_play = ttk.Button(frm_ctrl, text="回放", command=self._toggle_play)
        self.btn_play.pack(side="left", padx=8, pady=8)

        # 回放次数设置
        ttk.Label(frm_ctrl, text="次数:").pack(side="left", padx=(16, 2), pady=8)
        self.var_repeat = tk.StringVar(value="1")
        self.spn_repeat = ttk.Spinbox(
            frm_ctrl, from_=1, to=9999, width=5, textvariable=self.var_repeat
        )
        self.spn_repeat.pack(side="left", padx=2, pady=8)

        self.var_loop_forever = tk.BooleanVar(value=False)
        self.chk_loop = ttk.Checkbutton(
            frm_ctrl, text="无限循环", variable=self.var_loop_forever,
            command=self._on_loop_toggle
        )
        self.chk_loop.pack(side="left", padx=8, pady=8)

        ttk.Button(frm_ctrl, text="保存脚本…", command=self._save_script).pack(
            side="left", padx=8, pady=8
        )
        ttk.Button(frm_ctrl, text="加载脚本…", command=self._load_script).pack(
            side="left", padx=8, pady=8
        )

        # 底部：日志
        frm_log = ttk.LabelFrame(self.root, text="日志")
        frm_log.pack(fill="both", expand=True, **pad)

        self.txt_log = tk.Text(frm_log, height=10, state="disabled")
        self.txt_log.pack(fill="both", expand=True, padx=8, pady=8)

        # 状态栏
        self.var_status = tk.StringVar(value="就绪")
        ttk.Label(self.root, textvariable=self.var_status, anchor="w").pack(
            fill="x", side="bottom"
        )

    # ---------- 工具 ----------
    def _log(self, msg: str) -> None:
        def _do():
            self.txt_log.configure(state="normal")
            self.txt_log.insert("end", msg + "\n")
            self.txt_log.see("end")
            self.txt_log.configure(state="disabled")

        # 保证从其它线程调用也安全
        self.root.after(0, _do)

    def _set_status(self, s: str) -> None:
        self.root.after(0, lambda: self.var_status.set(s))

    def _on_loop_toggle(self) -> None:
        """勾选/取消「无限循环」时禁用/启用次数输入框。"""
        if self.var_loop_forever.get():
            self.spn_repeat.configure(state="disabled")
        else:
            self.spn_repeat.configure(state="normal")

    def _get_repeat_count(self) -> int:
        """获取用户设置的回放次数。0=无限循环。"""
        if self.var_loop_forever.get():
            return 0
        try:
            n = int(self.var_repeat.get())
            return max(n, 1)
        except ValueError:
            return 1

    # ---------- 窗口选择 ----------
    def _refresh_windows(self) -> None:
        try:
            self._windows = self.platform.list_windows()
        except Exception as e:
            messagebox.showerror("错误", f"枚举窗口失败: {e}")
            self._windows = []
        labels = [
            f"[{w.process or '?'}] {w.title}  ({w.width}x{w.height})"
            for w in self._windows
        ]
        self.cmb_window["values"] = labels
        if labels:
            self.cmb_window.current(0)
            self._on_window_selected()
        self._log(f"刷新窗口列表，共 {len(labels)} 个")

    def _on_window_selected(self, _evt=None) -> None:
        idx = self.cmb_window.current()
        if 0 <= idx < len(self._windows):
            self._selected_window = self._windows[idx]
            self._set_status(f"选中: {self._selected_window.title}")

    # ---------- 录制 ----------
    def _toggle_record(self) -> None:
        if self._recorder is None:
            if self._selected_window is None:
                messagebox.showwarning("提示", "请先选择一个目标窗口")
                return
            try:
                self._recorder = Recorder(self.platform, self._selected_window)
                self._recorder.start()
            except Exception as e:
                # 同时把异常打到终端，方便看到完整栈
                import traceback
                traceback.print_exc()
                self._log(f"启动录制失败: {e}")
                messagebox.showerror("错误", f"启动录制失败:\n{e}")
                self._recorder = None
                return
            self.btn_record.configure(text="停止录制")
            self._set_status("录制中…")
            self._log(f"开始录制: {self._selected_window.title}")
        else:
            script = self._recorder.stop()
            self._recorder = None
            self._script = script
            self.btn_record.configure(text="开始录制")
            self._set_status(f"录制完成，共 {len(script.events)} 个事件")
            self._log(f"录制结束，事件数 = {len(script.events)}")

    # ---------- 回放 ----------
    def _toggle_play(self) -> None:
        if self._player is not None and self._player.is_running:
            self._player.stop()
            return
        if self._script is None or not self._script.events:
            messagebox.showwarning("提示", "当前没有可用的脚本，请先录制或加载")
            return
        repeat = self._get_repeat_count()
        try:
            self._player = Player(
                self.platform,
                self._script,
                repeat=repeat,
                on_finish=self._on_play_done,
                on_loop=self._on_play_loop,
            )
            self._player.start()
        except WindowNotFoundError as e:
            messagebox.showerror("回放失败", str(e))
            self._player = None
            return
        except Exception as e:
            messagebox.showerror("错误", f"启动回放失败: {e}")
            self._player = None
            return
        self.btn_play.configure(text="停止回放")
        total_str = "无限" if repeat == 0 else str(repeat)
        self._set_status(f"回放中… (第 1/{total_str} 轮)")
        self._log(f"开始回放，共 {total_str} 轮")

    def _on_play_loop(self, current: int, total: int) -> None:
        total_str = "无限" if total == 0 else str(total)
        self._set_status(f"回放中… (第 {current}/{total_str} 轮)")
        self._log(f"回放第 {current}/{total_str} 轮")

    def _on_play_done(self, completed: bool) -> None:
        def _ui():
            self.btn_play.configure(text="回放")
            if completed:
                total = self._get_repeat_count()
                total_str = "无限" if total == 0 else str(total)
                self._set_status(f"回放完成 ({total_str} 轮)")
                self._log("回放完成")
            else:
                self._set_status("回放被中断")
                self._log("回放被中断")

        self.root.after(0, _ui)
        self._player = None

    # ---------- 脚本 IO ----------
    def _save_script(self) -> None:
        if self._script is None:
            messagebox.showwarning("提示", "当前没有可保存的脚本")
            return
        os.makedirs(default_scripts_dir(), exist_ok=True)
        path = filedialog.asksaveasfilename(
            initialdir=default_scripts_dir(),
            defaultextension=".json",
            filetypes=[("ai-gamer 脚本", "*.json")],
        )
        if not path:
            return
        save_script(self._script, path)
        self._log(f"脚本已保存: {path}")

    def _load_script(self) -> None:
        os.makedirs(default_scripts_dir(), exist_ok=True)
        path = filedialog.askopenfilename(
            initialdir=default_scripts_dir(),
            filetypes=[("ai-gamer 脚本", "*.json")],
        )
        if not path:
            return
        try:
            self._script = load_script(path)
        except Exception as e:
            messagebox.showerror("错误", f"加载脚本失败: {e}")
            return
        self._log(
            f"脚本已加载: {path} (事件数={len(self._script.events)}, "
            f"目标={self._script.target.title})"
        )

    # ---------- 热键回调 ----------
    def _on_hotkey_record(self) -> None:
        self.root.after(0, self._toggle_record)

    def _on_hotkey_play(self) -> None:
        self.root.after(0, self._toggle_play)

    def _on_hotkey_stop(self) -> None:
        def _stop():
            if self._recorder is not None:
                self._toggle_record()
            elif self._player is not None and self._player.is_running:
                self._player.stop()

        self.root.after(0, _stop)

    # ---------- 主循环 ----------
    def _on_close(self) -> None:
        try:
            if self._recorder is not None:
                self._recorder.stop()
            if self._player is not None:
                self._player.stop()
            if self._hotkeys is not None:
                self._hotkeys.stop()
        finally:
            self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
