"""muvauto/tasks/probe.py -- 只读任务：认页面，不点任何键

它的存在有两个用处：
  1. 调试新页面时先跑这个，确认 classify 认对了再动手；
  2. 当作「扩展怎么写」的最小范例 —— 它和 extensions/ 里那个例子同一套写法。

【重要】MuvAuto 和所有同类工具一样，抓的是**屏幕像素**（ImageGrab 全屏 + 裁窗口）。
任何窗口压在游戏上面都会让判据失效（实测：自家的界面盖住游戏，
route 页被判成 unknown，脚本连等三次 30 秒）。所以：
    * 跑任务前把别的窗口挪开或最小化；
    * 界面自己也别停在游戏正上方。
"""
from __future__ import annotations

import os
from datetime import datetime

from ..core.win import find_window, grab, imwrite, raise_window
from .maze import build_vision, classify


def run_probe(ctx, *, save: bool = True):
    h = find_window()
    if not h:
        ctx.error("找不到游戏窗口")
        return False
    raise_window(h)
    tv = build_vision()
    im = grab(h)
    st = classify(im, tv)
    ctx.log(f"当前画面判定: {st}")
    if save:
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "data", "shots")
        os.makedirs(root, exist_ok=True)
        p = os.path.join(root, f"probe_{datetime.now():%H%M%S}_{st}.png")
        try:
            imwrite(p, im)
            ctx.log(f"帧已存: {p}")
        except Exception as exc:
            ctx.warn(f"存帧失败: {exc}")
    return not ctx.stop_requested


def register(engine):
    @engine.register_task("probe", "查看当前画面状态",
                          description="只认页面，不点任何键")
    def _probe(ctx):
        return run_probe(ctx)
