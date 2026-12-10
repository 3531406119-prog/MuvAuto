"""muvauto.core.plugin -- 扩展加载器

预留空间的实现方式：
  1. 每个扩展是一个 python 文件或包，放在 extensions/ 目录（或用户指定的目录）；
  2. 扩展必须导出 `register(api)`；
  3. api 只暴露稳定的、有文档的对象（bus / win / vision / 注册任务 / 注册面板）。
核心代码永远不需要知道扩展做了什么 —— 反过来，新增功能不需要改核心。

扩展的最小样子：

    def register(api):
        @api.task("my_task", "我的任务")
        def my_task(ctx):
            ctx.log("hello")
            return ctx.stop_requested

扩展还能拿到：
    api.bus        日志/事件总线（on/emit/log）
    api.win        窗口抓取与点击
    api.vision     像素判据
    api.settings   可持久化的配置字典
    api.register_panel(panel_cls)   往 UI 加一页
"""
from __future__ import annotations

import importlib.util
import os
import sys
import traceback
from typing import Callable, Dict, List, Optional


class PluginAPI:
    """扩展能看到的所有东西。故意做窄：加东西就是 API 变更，需要同步 README。"""

    def __init__(self, engine, bus, win, vision, settings, panel_registry):
        self.engine = engine
        self.bus = bus
        self.win = win
        self.vision = vision
        self.settings = settings
        self._panels = panel_registry

    def task(self, name: str, label: str = "", **meta):
        return self.engine.register_task(name, label or name, **meta)

    def register_panel(self, factory: Callable) -> None:
        self._panels.append(factory)

    def log(self, text: str, **data):
        self.bus.log(text, **data)


def _load_file(path: str, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载扩展: {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    spec.loader.exec_module(mod)
    return mod


def discover(dirs: List[str]) -> List[str]:
    """列出所有扩展文件（.py 与含 __init__.py 的目录）。"""
    found = []
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for entry in sorted(os.listdir(d)):
            p = os.path.join(d, entry)
            if entry.startswith("_"):
                continue
            if entry.endswith(".py"):
                found.append(p)
            elif os.path.isdir(p) and os.path.exists(os.path.join(p, "__init__.py")):
                found.append(p)
    return found


def load_all(dirs: List[str], api: PluginAPI, bus) -> List[str]:
    """加载扩展，单个失败不影响其它。返回成功加载的名字列表。"""
    ok = []
    for p in discover(dirs):
        name = "muvauto_ext_" + os.path.splitext(os.path.basename(p))[0]
        try:
            mod = _load_file(p, name)
            reg = getattr(mod, "register", None)
            if not callable(reg):
                bus.warn(f"扩展 {os.path.basename(p)} 没有 register(api)，跳过")
                continue
            reg(api)
            ok.append(os.path.basename(p))
            bus.log(f"扩展已加载: {os.path.basename(p)}")
        except Exception:
            bus.error(f"扩展加载失败: {p}\n{traceback.format_exc()}")
    return ok
