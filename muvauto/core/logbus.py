"""muvauto.core.logbus -- 统一日志与事件总线

设计意图：任务、UI、扩展三边都只说「发生了什么」，不互相直接调用。
扩展只要订阅对应事件名，就能拿到同样的上下文，无需改核心代码。
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List


@dataclass
class LogEvent:
    ts: datetime
    level: str          # info / warn / error / state
    text: str
    data: Dict[str, Any] = field(default_factory=dict)

    def line(self) -> str:
        return f"[{self.ts:%m-%d %H:%M:%S}] {self.text}"


Subscriber = Callable[[LogEvent], None]


class LogBus:
    """线程安全的日志 + 事件分发。

    用法：
        bus.log("battle #3 -> SKIP")
        bus.log_state("home", cycle=3)
        bus.on("state", fn)      # 只关心状态事件
        bus.on("*", fn)          # 全收
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subs: Dict[str, List[Subscriber]] = {}
        self.history: List[LogEvent] = []
        self.keep = 4000

    # ---- 订阅 ----
    def on(self, topic: str, fn: Subscriber) -> None:
        with self._lock:
            self._subs.setdefault(topic, []).append(fn)

    def off(self, topic: str, fn: Subscriber) -> None:
        with self._lock:
            lst = self._subs.get(topic, [])
            if fn in lst:
                lst.remove(fn)

    # ---- 发布 ----
    def emit(self, ev: LogEvent) -> None:
        with self._lock:
            self.history.append(ev)
            if len(self.history) > self.keep:
                del self.history[: len(self.history) - self.keep]
            subs = list(self._subs.get("*", [])) + list(self._subs.get(ev.level, []))
        for fn in subs:
            try:
                fn(ev)
            except Exception:
                pass

    def log(self, text: str, **data: Any) -> None:
        ev = LogEvent(datetime.now(), "info", text, data)
        print(ev.line(), flush=True)
        self.emit(ev)

    def warn(self, text: str, **data: Any) -> None:
        ev = LogEvent(datetime.now(), "warn", text, data)
        print(ev.line(), flush=True)
        self.emit(ev)

    def error(self, text: str, **data: Any) -> None:
        ev = LogEvent(datetime.now(), "error", text, data)
        print(ev.line(), flush=True)
        self.emit(ev)

    def state(self, state: str, **data: Any) -> None:
        ev = LogEvent(datetime.now(), "state", state, data)
        self.emit(ev)
