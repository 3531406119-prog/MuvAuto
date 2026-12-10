"""muvauto/ui/app.py -- tkinter 外壳

设计要点：
  * 三栏：左「任务」、中「日志」、右「状态 / 扩展」；
  * 日志一律从 LogBus 订阅，绝不自己在任务里 print —— 这样扩展写的东西也能出现在这里；
  * 所有长动作（启动游戏、跑任务）都在线程里，UI 只管画；
  * 「预留空间」体现在：右下角扩展页是动态生成的，扩展 register_panel 就能长出来。
"""
from __future__ import annotations

import os
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

from ..core import win as winmod
from ..core.engine import Engine
from ..core.logbus import LogBus, LogEvent
from ..core.settings import Settings
from ..tasks import register_all

BG = "#12151c"
BG2 = "#1a1f29"
FG = "#e6e9ef"
FG2 = "#8b93a3"
ACCENT = "#ff5c8a"
OK = "#39d98a"
WARN = "#ffb020"
ERR = "#ff4d4d"


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        # 自检/冒烟测试用：设 MUVAUTO_HIDDEN=1 时窗口一开始就 withdraw，
        # 不压到游戏上（抓的是屏幕像素，压上去判据全会失效）。
        self._hidden = bool(os.environ.get("MUVAUTO_HIDDEN"))
        if self._hidden:
            self.withdraw()
        self.title("MuvAuto - マブラヴ ガールズガーデン")
        self.geometry("1120x720")
        self.minsize(900, 560)
        self.configure(bg=BG)

        here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.settings = Settings(os.path.join(here, "data", "settings.json"), {
            "task": "maze",
            "target_cycles": 400,
            "window_raise": True,
        })
        self.bus = LogBus()
        self.engine = Engine(self.bus, self.settings.as_dict())
        self.panels: list = []
        self.log_queue: queue.Queue[LogEvent] = queue.Queue()

        self.bus.on("*", self.log_queue.put)
        self.bus.on("state", self._on_state)

        register_all(self.engine)
        self._load_extensions()
        self._build_ui()
        self._pump()

    # ---------- 扩展 ----------
    def _load_extensions(self) -> None:
        from ..core.plugin import PluginAPI, load_all

        here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.ext_dirs = [os.path.join(here, "extensions")]
        self.ext_dirs = [d for d in self.ext_dirs if os.path.isdir(d)]
        if not self.ext_dirs:
            return
        from ..core import vision
        api = PluginAPI(self.engine, self.bus, winmod, vision, self.settings, self.panels)
        self.ext_loaded = load_all(self.ext_dirs, api, self.bus)

    # ---------- UI ----------
    def _build_ui(self) -> None:
        top = tk.Frame(self, bg=BG, height=56)
        top.pack(fill="x", side="top")
        tk.Label(top, text="MuvAuto", bg=BG, fg=ACCENT,
                 font=("Microsoft YaHei", 16, "bold")).pack(side="left", padx=16, pady=12)
        self.win_lbl = tk.Label(top, text="窗口未连接", bg=BG, fg=FG2,
                                font=("Microsoft YaHei", 9))
        self.win_lbl.pack(side="left", padx=8)
        tk.Button(top, text="重连窗口", command=self._detect_window,
                  bg=BG2, fg=FG, relief="flat", bd=0, padx=12, pady=4,
                  font=("Microsoft YaHei", 9)).pack(side="right", padx=6, pady=12)
        self.auto_min_var = tk.BooleanVar(value=bool(self.settings.get("auto_min", True)))
        tk.Checkbutton(top, text="开始后最小化", variable=self.auto_min_var,
                       command=lambda: self.settings.set("auto_min", self.auto_min_var.get()),
                       bg=BG, fg=FG2, selectcolor=BG2, activebackground=BG,
                       activeforeground=FG, bd=0, highlightthickness=0,
                       font=("Microsoft YaHei", 9)).pack(side="right", padx=4, pady=12)
        self.btn_start = tk.Button(top, text="▶ 开始", command=self._start,
                                   bg=ACCENT, fg="#fff", relief="flat", bd=0,
                                   padx=16, pady=4,
                                   font=("Microsoft YaHei", 10, "bold"))
        self.btn_start.pack(side="right", padx=6, pady=12)
        self.btn_stop = tk.Button(top, text="■ 停止", command=self._stop,
                                  bg=BG2, fg=FG, relief="flat", bd=0,
                                  padx=14, pady=4, state="disabled",
                                  font=("Microsoft YaHei", 10))
        self.btn_stop.pack(side="right", padx=6, pady=12)

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        # 左：任务列表
        left = tk.Frame(body, bg=BG2, width=230)
        left.pack(side="left", fill="y", padx=(0, 10))
        left.pack_propagate(False)
        tk.Label(left, text="任务", bg=BG2, fg=FG,
                 font=("Microsoft YaHei", 11, "bold")).pack(anchor="w", padx=12, pady=(12, 6))
        self.task_var = tk.StringVar(value=self.settings.get("task", "maze"))
        for meta in self.engine.list_tasks():
            rb = tk.Radiobutton(left, text=meta.label, variable=self.task_var,
                                value=meta.name, bg=BG2, fg=FG, selectcolor=BG,
                                activebackground=BG2, activeforeground=ACCENT,
                                anchor="w", font=("Microsoft YaHei", 10))
            rb.pack(fill="x", padx=8, pady=1)
            if meta.description:
                tk.Label(left, text=meta.description, bg=BG2, fg=FG2,
                         wraplength=200, justify="left",
                         font=("Microsoft YaHei", 8)).pack(anchor="w", padx=26, pady=(0, 6))

        tk.Label(left, text="预留扩展页", bg=BG2, fg=FG2,
                 font=("Microsoft YaHei", 9)).pack(anchor="w", padx=12, pady=(18, 2))
        self.ext_lbl = tk.Label(left, text="（暂无扩展）", bg=BG2, fg=FG2,
                                wraplength=200, justify="left",
                                font=("Microsoft YaHei", 8))
        self.ext_lbl.pack(anchor="w", padx=12)
        loaded = getattr(self, "ext_loaded", [])
        if loaded:
            self.ext_lbl.configure(text="已加载: " + ", ".join(loaded))

        # 参数区：现在只有迷宫用得上「目标局数」，以后任务多了按任务名展开即可
        tk.Frame(left, bg="#2a3140", height=1).pack(fill="x", padx=12, pady=(16, 8))
        tk.Label(left, text="目标局数", bg=BG2, fg=FG2,
                 font=("Microsoft YaHei", 9)).pack(anchor="w", padx=12)
        row = tk.Frame(left, bg=BG2)
        row.pack(fill="x", padx=12, pady=(2, 2))
        self.cycles_var = tk.StringVar(value=str(self.settings.get("target_cycles", 400)))
        tk.Spinbox(row, from_=1, to=9999, width=6, textvariable=self.cycles_var,
                   bg=BG, fg=FG, insertbackground=FG, relief="flat", bd=0,
                   buttonbackground=BG2, justify="center",
                   font=("Consolas", 10)).pack(side="left")
        tk.Label(row, text="局", bg=BG2, fg=FG2,
                 font=("Microsoft YaHei", 9)).pack(side="left", padx=4)
        tk.Label(left, text="8 小时后自动收工", bg=BG2, fg=FG2,
                 font=("Microsoft YaHei", 8)).pack(anchor="w", padx=12)

        # 中：日志
        mid = tk.Frame(body, bg=BG2)
        mid.pack(side="left", fill="both", expand=True)
        tk.Label(mid, text="运行日志", bg=BG2, fg=FG,
                 font=("Microsoft YaHei", 11, "bold")).pack(anchor="w", padx=12, pady=(12, 6))
        wrap = tk.Frame(mid, bg=BG2)
        wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.log_txt = tk.Text(wrap, bg="#0d1016", fg=FG, insertbackground=FG,
                               relief="flat", bd=0, wrap="word",
                               font=("Consolas", 9), state="disabled")
        sb = tk.Scrollbar(wrap, command=self.log_txt.yview, bg=BG2, troughcolor=BG,
                          activebackground=FG2, relief="flat", bd=0,
                          highlightthickness=0, width=10)
        self.log_txt.configure(yscrollcommand=sb.set)
        self.log_txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.log_txt.tag_config("info", foreground=FG)
        self.log_txt.tag_config("warn", foreground=WARN)
        self.log_txt.tag_config("error", foreground=ERR)
        self.log_txt.tag_config("state", foreground=OK)

        # 右：状态
        right = tk.Frame(body, bg=BG2, width=250)
        right.pack(side="right", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="状态", bg=BG2, fg=FG,
                 font=("Microsoft YaHei", 11, "bold")).pack(anchor="w", padx=12, pady=(12, 6))
        self.state_lbl = tk.Label(right, text="空闲", bg=BG2, fg=FG2,
                                  font=("Microsoft YaHei", 10))
        self.state_lbl.pack(anchor="w", padx=12)
        self.stat_lbl = tk.Label(right, text="", bg=BG2, fg=FG2, justify="left",
                                 font=("Consolas", 9))
        self.stat_lbl.pack(anchor="w", padx=12, pady=(8, 0))

        # 扩展自带的页
        for factory in self.panels:
            try:
                factory(right, self)
            except Exception as exc:  # 单个扩展页画不出来不影响主界面
                self.bus.warn(f"扩展页加载失败: {exc}")

        self._detect_window()
        if self._hidden:
            self.withdraw()      # 冒烟模式下不要真弹出来压住游戏

    # ---------- 动作 ----------
    def _detect_window(self) -> None:
        h = winmod.find_window()
        if h:
            self.hwnd = h
            self.win_lbl.configure(text=f"已连接 hwnd={h}", fg=OK)
        else:
            self.hwnd = 0
            self.win_lbl.configure(text="窗口未找到：先启动游戏", fg=WARN)

    def _start(self) -> None:
        name = self.task_var.get()
        self.settings.set("task", name)
        params: dict = {}
        try:
            cycles = int(self.cycles_var.get())
        except ValueError:
            cycles = int(self.settings.get("target_cycles", 400))
        cycles = max(1, min(cycles, 9999))
        self.cycles_var.set(str(cycles))
        self.settings.set("target_cycles", cycles)
        params["target_cycles"] = cycles
        if not self.engine.start(name, params):
            return
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.state_lbl.configure(text="运行中", fg=ACCENT)
        # 抓的是屏幕像素：本窗口压着游戏会让判据全失效，所以默认自埋。
        if self.auto_min_var.get():
            self.after(400, self.iconify)

    def _stop(self) -> None:
        self.engine.stop()

    def _on_state(self, ev: LogEvent) -> None:
        def upd() -> None:
            if ev.text in ("idle", "stopped"):
                self.btn_start.configure(state="normal")
                self.btn_stop.configure(state="disabled")
                self.state_lbl.configure(text="空闲", fg=FG2)
                # 任务结束时把游戏从「总在最前」放下来，否则界面一直被压着
                h = getattr(self, "hwnd", 0)
                if h:
                    try:
                        winmod.unraise_window(h)
                    except Exception:
                        pass
                if self.auto_min_var.get():
                    self.deiconify()
                    self.lift()
            else:
                self.state_lbl.configure(text=ev.text, fg=ACCENT)
        self.after(0, upd)

    # ---------- 日志泵 ----------
    def _pump(self) -> None:
        written = 0
        while written < 80:
            try:
                ev = self.log_queue.get_nowait()
            except queue.Empty:
                break
            self.log_txt.configure(state="normal")
            self.log_txt.insert("end", ev.line() + "\n", ev.level)
            self.log_txt.see("end")
            self.log_txt.configure(state="disabled")
            written += 1
        if self.engine.is_running():
            st = self.engine.stats
            el = time.time() - st.get("started", time.time())
            self.stat_lbl.configure(
                text=f"task   {st.get('task', '-')}\nelapsed {el:6.0f}s")
        self.after(60, self._pump)


def _hide_own_console() -> None:
    """把自己那个控制台窗口藏起来。

    事故实录（2026-12-10 03:1x）：用 python.exe 启动界面时，Windows 会给它配一个
    控制台窗口，正好压在游戏上。抓屏拿到一片黑（mean≈72），runner 连判 unknown
    空转。pythonw.exe 启动就没有这个窗口，但别人用 python.exe 启动时也得能自保，
    所以这里主动把自己控制台藏起来。
    """
    try:
        import ctypes

        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)   # SW_HIDE
    except Exception:
        pass


def main() -> None:
    _hide_own_console()
    app = App()
    # 冒烟测试模式：只建界面、跑一轮日志泵，然后 2 秒后自动退出
    if os.environ.get("MUVAUTO_SMOKE"):
        app.after(2000, lambda: (app.bus.log("smoke ok"), app.destroy()))
    app.mainloop()

