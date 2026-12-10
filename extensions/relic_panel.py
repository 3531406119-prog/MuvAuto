"""extensions/relic_panel.py -- 圣遗物进度面板（只读，不点游戏）

这是「预留扩展位」的第一个真实用例：一行核心代码都不改，就把
  * 一个只读任务（看一眼当前画面是什么，不做任何点击）
  * 右栏一个进度面板（从 run.log 里读圣遗物三属性的 LvMAX 进度）
挂进 MuvAuto。

为什么做成只读：红线是「绝不动钻石、不买每日页」。这个扩展全程只抓帧、
只读日志，不发送任何鼠标事件 —— 即使误点开始也伤不到账号。

日志路径默认 data/maze.log，可用 settings["relic_log"] 覆盖；
没有日志时面板只显示「没有日志」，不报错。
"""
from __future__ import annotations

import os
import re

# 用 unicode 转义而不是中文字面量：本机写中文 .py 会把编码写坏。
_RELIC_RE = re.compile(
    "\u5723\u9057\u7269/([^:]+): \u65e0\u53ef\u6295\u5165\u69fd\u4f4d LvMAX (\\d+)/(\\d+)"
)

_ATTR_ORDER = ["\u7269\u7406\u578b", "EN\u578b", "\u654f\u6377\u578b"]


def _default_log_path():
    """默认读 MuvAuto/data/maze.log（headless 跑迷宫时把日志写到这儿）。"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(here, "data", "maze.log")


def parse_progress(path):
    """返回 {属性: (当前最大, 槽位总数, 行首时间)}，每个属性只留最后一次读数。"""
    out = {}
    if not os.path.exists(path):
        return out
    try:
        with open(path, "rb") as fh:
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except Exception:
        return out
    for line in lines:
        m = _RELIC_RE.search(line)
        if not m:
            continue
        attr = m.group(1).strip()
        out[attr] = (int(m.group(2)), int(m.group(3)), line[1:17])
    return out


def _short_path(p):
    """面板里显示相对路径，别把整条本机绝对路径摊出来。"""
    try:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.relpath(p, root)
    except Exception:
        return p


def register(api):
    log_path = api.settings.get("relic_log") or _default_log_path()

    @api.task("relic_peek", "只看一眼当前画面", description="抓帧分类，不发送任何点击")
    def relic_peek(ctx):
        im = api.win.grab()
        kind = "unknown"
        try:
            from muvauto.tasks.maze import classify, build_vision
            kind = classify(im, build_vision())
        except Exception as exc:
            kind = "unknown (%s)" % exc
        ctx.log(f"当前画面: {kind}")
        for attr, (now, total, when) in parse_progress(log_path).items():
            ctx.log(f"  \u5723\u9057\u7269/{attr}: {now}/{total}  ({when})")
        return ctx.stop_requested

    def panel(parent, app):
        import tkinter as tk

        bg = "#1a1f29"
        tk.Label(parent, text="圣遗物进度", bg=bg, fg="#e6e9ef",
                 font=("Microsoft YaHei", 10, "bold")).pack(
            anchor="w", padx=12, pady=(18, 2))
        body = tk.Label(parent, text="读取中…", bg=bg, fg="#8b93a3",
                        justify="left", anchor="w",
                        font=("Microsoft YaHei", 9))
        body.pack(anchor="w", padx=12, pady=(0, 4))

        def refresh():
            prog = parse_progress(log_path)
            if not prog:
                body.config(text="没有日志: " + _short_path(log_path))
                return
            rows = []
            for attr in _ATTR_ORDER:
                if attr in prog:
                    now, total, when = prog[attr]
                    rows.append("%s %s %d/%d" % (attr, "#" * now + "." * (total - now), now, total))
            for attr, (now, total, when) in prog.items():
                if attr not in _ATTR_ORDER:
                    rows.append("%s %d/%d" % (attr, now, total))
            body.config(text="\n".join(rows))
            app.after(5000, refresh)

        refresh()

        def open_log():
            if os.path.exists(log_path):
                os.startfile(os.path.dirname(log_path))

        tk.Button(parent, text="打开日志目录", command=open_log,
                  bg="#263042", fg="#c8d2e4", relief="flat",
                  font=("Microsoft YaHei", 9), activebackground="#33415c").pack(
            anchor="w", padx=12, pady=(0, 8), fill="x")

    api.register_panel(panel)
