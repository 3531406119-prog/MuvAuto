"""run.py -- 启动入口

双击这个文件，或者：
    python run.py            正常启动界面
    python run.py doctor     只做自检：窗口 / 模板 / 依赖
"""
from __future__ import annotations

import os
import sys


def _fix_stdio() -> None:
    """--windowed 打包后 sys.stdout/stderr 是 None，任何 print 都会抛
    AttributeError 并静默退出。先补一个 /dev/null 兜底。"""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8", errors="ignore")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="ignore")


def _ensure_path() -> str:
    from muvauto.core.paths import app_root, asset
    here = app_root()
    if here not in sys.path:
        sys.path.insert(0, here)
    return here


def doctor(here: str) -> int:
    from muvauto.core.paths import asset

    print("== MuvAuto 自检 ==")
    try:
        import cv2, numpy  # noqa: F401
        print(f"  cv2      {cv2.__version__}")
        print(f"  numpy    {numpy.__version__}")
    except Exception as exc:
        print(f"  !! 依赖缺失: {exc}")
        return 1
    try:
        import tkinter
        print(f"  tkinter  {tkinter.TkVersion}")
    except Exception as exc:
        print(f"  !! tkinter 缺失: {exc}")
        return 1

    from muvauto.core import win
    h = win.find_window()
    print(f"  window   hwnd={h}" + ("" if h else "  <- 游戏没启动")
    )
    if h:
        b = win.client_box(h)
        print(f"  client   {b.w}x{b.h} @ ({b.x},{b.y})")

    tpl = asset("templates")
    if os.path.isdir(tpl):
        n = len([f for f in os.listdir(tpl) if f.endswith(".png")])
        print(f"  templates {n} 张 -> {tpl}")
    else:
        print(f"  !! 模板目录不存在: {tpl}")
        return 1

    from muvauto.tasks import register_all
    from muvauto.core.engine import Engine
    from muvauto.core.logbus import LogBus
    from muvauto.core.settings import Settings

    bus = LogBus()
    eng = Engine(bus, {})
    register_all(eng)
    print("  tasks    " + ", ".join(m.name for m in eng.list_tasks()))
    print("== OK ==")
    return 0


def headless(here: str, task: str, seconds: int, extra: dict | None = None) -> int:
    """不开界面直接跑一个任务，用来在命令行里盯日志（调试/挂后台都方便）。"""
    from muvauto.core.engine import Engine
    from muvauto.core.logbus import LogBus
    from muvauto.core.settings import Settings
    from muvauto.tasks import register_all

    bus = LogBus()
    settings = Settings(os.path.join(here, "data", "settings.json"), {})
    eng = Engine(bus, settings.as_dict())
    register_all(eng)
    if task not in eng.tasks:
        print(f"没有这个任务: {task}；可选: " + ", ".join(m.name for m in eng.list_tasks()))
        return 2
    print(f">> headless: {task} 最多 {seconds}s")
    eng.start(task, extra)
    try:
        eng.wait_idle(seconds)
    except KeyboardInterrupt:
        eng.stop()
        eng.wait_idle(30)
    if eng.is_running():
        eng.stop()
        eng.wait_idle(60)
    print(f">> 结束 result={eng.last_result}")
    if eng.last_error:
        print(eng.last_error)
        return 1
    return 0


def main() -> int:
    _fix_stdio()
    here = _ensure_path()
    if len(sys.argv) > 2 and sys.argv[1] == "run":
        secs = int(sys.argv[3]) if len(sys.argv) > 3 else 600
        extra = {}
        # 第四个参数之后允许 key=value，例如 target_cycles=20
        for arg in sys.argv[4:]:
            if "=" in arg:
                k, v = arg.split("=", 1)
                try:
                    extra[k] = int(v)
                except ValueError:
                    extra[k] = v
        return headless(here, sys.argv[2], secs, extra)
    if len(sys.argv) > 1 and sys.argv[1] == "doctor":
        return doctor(here)
    from muvauto.ui.app import main as ui_main
    # 走 ui.app 的统一入口：它会先把自己控制台藏掉再开会话
    ui_main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
