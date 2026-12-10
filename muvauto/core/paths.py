"""paths.py -- 项目根目录的唯一来源

三个场景要同时成立：

* 源码运行：根目录是 `muvauto/` 的上一层（能看到 `assets/` 与 `extensions/` 那层）
* PyInstaller onefile：只读资源被解到 `sys._MEIPASS`，而 `data/`、`extensions/`
  必须留在 exe 隔壁（用户要能改、能加），所以两个根要分开问
* PyInstaller onedir：同上，exe 隔壁就是根

别在别处再写一遍 `os.path.dirname(__file__)` 的嵌套，走这里。
"""
from __future__ import annotations

import os
import sys


def app_root() -> str:
    """可写根：放 data/、extensions/、日志。打包后就是 exe 所在目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    here = os.path.dirname(os.path.abspath(__file__))       # muvauto/core
    return os.path.dirname(os.path.dirname(here))           # 项目根


def resource_root() -> str:
    """只读资源根：放 assets/。onefile 打包后是解包出来的临时目录。"""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return meipass
    return app_root()


def asset(*parts: str) -> str:
    """assets/ 下的路径。"""
    return os.path.join(resource_root(), "assets", *parts)


def data_dir(*parts: str) -> str:
    """data/ 下的路径；目录不存在时按需创建。"""
    p = os.path.join(app_root(), "data", *parts)
    parent = p if os.path.splitext(p)[1] == "" else os.path.dirname(p)
    os.makedirs(parent, exist_ok=True)
    return p
