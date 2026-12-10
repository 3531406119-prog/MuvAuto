"""muvauto.core.win -- 窗口定位、截图、点击

实测结论（保留在注释里，避免以后重踩）：
  * System.Drawing CopyFromScreen 在本机客户端区域返回全黑；
    PIL ImageGrab 全屏 + 裁切可用。
  * 「延迟参数塞进 hwnd」的事故：click(xy, h) 会把 hwnd 当秒数睡掉，
    这里改用关键字参数强制传入，不再兼容位置参数。
  * 【尺寸归一化】2026-12-10 窗口从 1900x971 变成 1919x991，所有按老尺寸
    标定的模板与坐标全部偏移，`cyan_ratio` 甚至把大厅页判成了战斗页、
    连点 SKIP 两百多次。所有标定必须在**基准坐标系**里做：
    grab() 一律缩放到 REF_SIZE，click() 接收基准坐标再换算回原生像素。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np
from PIL import ImageGrab

PROC = "muv_luv_girlsgarden_cl"

REF_W, REF_H = 1900, 971          # 全部模板与坐标的标定基准
REF_SIZE = (REF_W, REF_H)

_u32 = ctypes.windll.user32
_u32.SetProcessDPIAware()

_CB = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)


@dataclass
class ClientBox:
    x: int
    y: int
    w: int
    h: int


def _pids() -> list[int]:
    import subprocess

    out = subprocess.run(
        ["tasklist", "/FI", f"IMAGENAME eq {PROC}.exe", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
    )
    ids = []
    for line in out.stdout.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[0].lower().startswith(PROC) and parts[1].isdigit():
            ids.append(int(parts[1]))
    return ids


def find_window(min_area: int = 1_000_000) -> int:
    """返回客户端面积最大的可见顶层窗口句柄，找不到返回 0。"""
    pids = _pids()
    hits: list[tuple[int, int]] = []

    def cb(h, _l):
        p = wt.DWORD()
        _u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value in pids and _u32.IsWindowVisible(h):
            r = wt.RECT()
            _u32.GetClientRect(h, ctypes.byref(r))
            if r.right * r.bottom >= min_area:
                hits.append((r.right * r.bottom, h))
        return True

    _u32.EnumWindows(_CB(cb), 0)
    if not hits:
        return 0
    return max(hits)[1]


def client_box(hwnd: int) -> ClientBox:
    r = wt.RECT()
    _u32.GetClientRect(hwnd, ctypes.byref(r))
    pt = wt.POINT(0, 0)
    _u32.ClientToScreen(hwnd, ctypes.byref(pt))
    return ClientBox(pt.x, pt.y, r.right, r.bottom)


def raise_window(hwnd: int) -> int:
    _u32.ShowWindow(hwnd, 9)
    _u32.SetWindowPos(hwnd, ctypes.c_int(-1), 0, 0, 0, 0, 0x0001 | 0x0002)
    _u32.SetForegroundWindow(hwnd)
    time.sleep(0.25)
    return hwnd


def unraise_window(hwnd: int) -> None:
    """取消「总在最前」。任务结束后调用，否则界面永远被游戏压着看不见。"""
    _u32.SetWindowPos(hwnd, ctypes.c_int(-2), 0, 0, 0, 0, 0x0001 | 0x0002)


_CTRL_CLASSES = ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS")


def covering_windows(hwnd: int) -> list[tuple[int, str, str]]:
    """列出压在游戏窗口上的可见顶层窗口。"""
    x, y, w, h = (lambda b: (b.x, b.y, b.w, b.h))(client_box(hwnd))
    x2, y2 = x + w, y + h
    found: list[tuple[int, str, str]] = []

    def cb(h, _l):
        if h == hwnd or not _u32.IsWindowVisible(h):
            return True
        cls = ctypes.create_unicode_buffer(64)
        _u32.GetClassNameW(h, cls, 64)
        title = ctypes.create_unicode_buffer(300)
        _u32.GetWindowTextW(h, title, 300)
        r = wt.RECT()
        if not _u32.GetWindowRect(h, ctypes.byref(r)):
            return True
        if r.right <= x or r.left >= x2 or r.bottom <= y or r.top >= y2:
            return True
        found.append((h, cls.value, title.value))
        return True

    _u32.EnumWindows(_CB(cb), 0)
    return found


def clear_cover(hwnd: int) -> list[str]:
    """最小化压在游戏上的控制台。

    2026-12-10 实测事故：MelonLoader 控制台 + 启动脚本的控制台一起压住游戏，
    ImageGrab 抓到一片黑（mean≈64），classify 全判 unknown，脚本反复点返回箭头空转。
    只对控制台类窗口动手，不碰用户其它应用。
    """
    cleared = []
    for h, cls, title in covering_windows(hwnd):
        if cls in _CTRL_CLASSES:
            _u32.ShowWindow(h, 6)      # SW_MINIMIZE
            cleared.append(title or cls)
    return cleared



def grab(hwnd: Optional[int] = None) -> np.ndarray:
    """抓取客户端画面，**始终返回 REF_SIZE (1900x971) 的基准帧**。"""
    hwnd = hwnd or find_window()
    if not hwnd:
        raise RuntimeError("找不到游戏窗口")
    b = client_box(hwnd)
    img = np.array(ImageGrab.grab())[:, :, :3]
    H, W = img.shape[:2]
    w = min(b.w, W - b.x)
    h = min(b.h, H - b.y)
    sub = img[b.y : b.y + h, b.x : b.x + w]
    frame = cv2.cvtColor(sub, cv2.COLOR_RGB2BGR)
    if (frame.shape[1], frame.shape[0]) != REF_SIZE:
        # 非等比缩放也照做：模板 ROI 按基准尺寸标定，尺寸必须一致
        frame = cv2.resize(frame, REF_SIZE, interpolation=cv2.INTER_AREA)
    return frame


def click(xy: Tuple[int, int], *, hwnd: Optional[int] = None, delay: float = 0.06) -> None:
    """按**基准坐标**点击：内部换算到原生像素。"""
    hwnd = hwnd or find_window()
    b = client_box(hwnd)
    rx = (b.w / REF_W) if REF_W else 1.0
    ry = (b.h / REF_H) if REF_H else 1.0
    px = int(b.x + xy[0] * rx)
    py = int(b.y + xy[1] * ry)
    _u32.SetCursorPos(px, py)
    time.sleep(0.04)
    _u32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(min(max(delay, 0.0), 2.0))
    _u32.mouse_event(0x0004, 0, 0, 0, 0)


def imread(path: str) -> np.ndarray:
    return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)


def imwrite(path: str, img: np.ndarray) -> str:
    ext = os.path.splitext(path)[1] or ".png"
    ok, buf = cv2.imencode(ext, img)
    buf.tofile(path)
    return path
