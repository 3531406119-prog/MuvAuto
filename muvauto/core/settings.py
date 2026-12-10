"""muvauto.core.settings -- 可持久化配置

一个薄薄的 JSON 字典包装：读时给默认值，写时兜底不抛异常。
配置文件放在 data/settings.json，扩展可以自由往里面塞自己的键。
"""
from __future__ import annotations

import json
import os
import threading
from typing import Any, Dict


class Settings:
    def __init__(self, path: str, defaults: Dict[str, Any] | None = None) -> None:
        self.path = path
        self._defaults: Dict[str, Any] = dict(defaults or {})
        self._lock = threading.Lock()
        self._data: Dict[str, Any] = dict(self._defaults)
        self.load()

    # ---- 读写 ----
    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                self._data = {**self._defaults, **loaded}
        except (OSError, ValueError):
            self._data = dict(self._defaults)

    def save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with self._lock:
                with open(self.path, "w", encoding="utf-8") as f:
                    json.dump(self._data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, self._defaults.get(key, default))

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value
        self.save()

    def as_dict(self) -> Dict[str, Any]:
        return dict(self._data)

    def update(self, **kw: Any) -> None:
        self._data.update(kw)
        self.save()

    # 字典式访问，让扩展写起来自然
    def __getitem__(self, k: str) -> Any:
        return self.get(k)

    def __setitem__(self, k: str, v: Any) -> None:
        self.set(k, v)

    def __contains__(self, k: str) -> bool:
        return k in self._data
