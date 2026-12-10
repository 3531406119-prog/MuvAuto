"""muvauto/tasks/__init__.py -- 内置任务包

新增任务两种放法，二选一：
  1. 内置：在本目录新建 xxx.py，写 register(engine)，再到本文件 import 它；
  2. 外挂：放到 extensions/ 目录，什么都不用改，启动时自动加载。

内置任务改代码要重开程序，外挂任务也一样 —— 但外挂不需要动核心文件，
这是「预留空间」的关键：以后加功能只加文件，不改别人的代码。
"""
from __future__ import annotations

from . import maze, probe  # noqa: F401  （import 即注册）


def register_all(engine) -> None:
    """把所有内置任务的 register 跑一遍。"""
    maze.register(engine)
    probe.register(engine)
