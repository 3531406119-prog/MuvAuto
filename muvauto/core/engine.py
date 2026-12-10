"""muvauto.core.engine -- 任务注册与运行回合

一个「任务」就是接受 ctx 的函数，返回 True 表示「这一轮跑完了，可以停」。
引擎只做三件事：线程管理、停止信号、给任务喂 ctx。

向后兼容：老的 maze.py 那种 while 循环脚本，只要包一层就能变成任务。
"""
from __future__ import annotations

import threading
import time
import traceback
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from .logbus import LogBus


@dataclass
class TaskMeta:
    name: str
    label: str
    description: str = ""
    # 运行上限（秒），0 表示由任务自己决定
    max_seconds: float = 0.0
    extra: Dict = field(default_factory=dict)


@dataclass
class RunContext:
    """任务运行时拿到的东西。"""
    bus: LogBus
    settings: Dict
    stop_event: threading.Event
    stats: Dict
    # 界面/命令行传进来的这一轮参数（target_cycles 之类）
    params: Dict = field(default_factory=dict)

    def get(self, key: str, default=None):
        """先看本轮参数，再看设置，最后回落默认值。"""
        if key in self.params:
            return self.params[key]
        return self.settings.get(key, default)

    def log(self, text: str, **data):
        self.bus.log(text, **data)

    def warn(self, text: str, **data):
        self.bus.warn(text, **data)

    def state(self, name: str, **data):
        self.bus.state(name, **data)

    @property
    def stop_requested(self) -> bool:
        return self.stop_event.is_set()


class Engine:
    def __init__(self, bus: LogBus, settings: Dict) -> None:
        self.bus = bus
        self.settings = settings
        self.tasks: Dict[str, TaskMeta] = {}
        self._impls: Dict[str, Callable] = {}
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.stats: Dict = {}
        self.last_error: str = ""
        self.last_result: Optional[bool] = None
        self._cond = threading.Condition()

    # ---------- 注册 ----------
    def register_task(self, name: str, label: str, *, description: str = "",
                      max_seconds: float = 0.0, **extra):
        def deco(fn: Callable) -> Callable:
            self.tasks[name] = TaskMeta(name, label, description, max_seconds, extra)
            self._impls[name] = fn
            return fn

        return deco

    def list_tasks(self) -> list[TaskMeta]:
        return sorted(self.tasks.values(), key=lambda m: m.name)

    # ---------- 运行 ----------
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, name: str, params: Optional[Dict] = None) -> bool:
        if self.is_running():
            self.bus.warn("已有任务在运行，忽略启动请求")
            return False
        if name not in self._impls:
            self.bus.error(f"未知任务: {name}")
            return False
        self._stop = threading.Event()
        self.stats = {"started": time.time(), "task": name}
        self.last_error = ""
        self.last_result = None
        self._params = dict(params or {})
        self.bus.state("running")
        self._thread = threading.Thread(target=self._run, args=(name,), daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        self.bus.warn("已收到停止请求，等待当前动作结束…")

    def join(self, timeout: Optional[float] = None) -> None:
        if self._thread:
            self._thread.join(timeout)

    def _run(self, name: str) -> None:
        meta = self.tasks[name]
        ctx = RunContext(self.bus, self.settings, self._stop, self.stats,
                         params=dict(getattr(self, "_params", {})))
        self.bus.log(f"任务开始: {meta.label}")
        t0 = time.time()
        try:
            fn = self._impls[name]
            if meta.max_seconds:
                limit = meta.max_seconds
                # 任务自己看不到 max_seconds，这里开一个定时器置停止位
                timer = threading.Timer(limit, self._stop.set)
                timer.daemon = True
                timer.start()
                try:
                    ok = fn(ctx)
                finally:
                    timer.cancel()
            else:
                ok = fn(ctx)
            self.last_result = bool(ok)
            self.bus.log(f"任务结束: {meta.label}（{time.time() - t0:.0f}s, result={ok}）")
        except Exception:
            self.last_error = traceback.format_exc()
            self.bus.error(f"任务异常: {meta.label}\n{self.last_error}")
        finally:
            self.stats["elapsed"] = time.time() - t0
            with self._cond:
                self._cond.notify_all()
        self.bus.state("idle" if not self._stop.is_set() else "stopped")

    def wait_idle(self, timeout: Optional[float] = None) -> bool:
        with self._cond:
            return self._cond.wait_for(lambda: not self.is_running(), timeout or 0.1)
