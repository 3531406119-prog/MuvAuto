"""muvauto/core/__init__.py -- 核心层导出

任务与扩展都从这里拿东西：
    from muvauto.core import bus, engine, win, vision, settings

分层约定（改代码前先看这个）：
    win.py       只负责像素搬运（抓帧/点击/窗口），不含任何业务判断
    vision.py    只负责「看起来像什么」，不含任何流程
    tasks/*.py   只负责「先点哪后点哪」，然后所有判据都问 vision
    谁都不直接 print —— 统一走 bus，UI 和扩展才能看到
"""
from __future__ import annotations

from . import win, vision  # noqa: F401
from .engine import Engine, RunContext, TaskMeta  # noqa: F401
from .logbus import LogBus, LogEvent  # noqa: F401
from .plugin import PluginAPI, load_all  # noqa: F401
from .settings import Settings  # noqa: F401
