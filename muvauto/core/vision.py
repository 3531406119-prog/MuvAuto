"""muvauto.core.vision -- 像素判据层

所有「看起来像什么」的判断只在这个文件里出现。任务层不许直接写 HSV 阈值，
以后换主题/换分辨率/加新页面，只改这里。

要点（都是实测踩出来的）
  * SKIP 判定 = 青色占比 AND 能在 SKIP 位置匹配到 SKIP 字样。
    只看青色会把大厅顶部的蓝色图标判成战斗页。
  * 确认弹窗 OK = 粉色胶囊 AND 画面被遮罩压暗。
    只看粉色会被「社团对抗 GROUP PURPLE」横幅骗到，连点十几次关不掉。
  * 强化可投入 = 粉色「强化」胶囊 AND 同一行左侧有紫色宝石。
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Iterable, Optional, Tuple

import cv2
import numpy as np

from . import win

Rect = Tuple[int, int, int, int]
Point = Tuple[int, int]


class TemplateSet:
    """一组模板 + 各自的 ROI。模板缺失时给 0 分，不抛异常。"""

    def __init__(self, root: str, region: Optional[dict] = None) -> None:
        self.root = root
        self.region = region or {}
        self._cache: dict[str, np.ndarray] = {}

    def get(self, name: str) -> Optional[np.ndarray]:
        if name in self._cache:
            return self._cache[name]
        p = os.path.join(self.root, name + ".png")
        if not os.path.exists(p):
            self._cache[name] = None
            return None
        t = win.imread(p)
        self._cache[name] = t
        return t

    def score(self, im: np.ndarray, name: str, region: Optional[Rect] = None) -> float:
        t = self.get(name)
        if t is None:
            return 0.0
        r = region or self.region.get(name)
        if r:
            x1, y1, x2, y2 = r
            sub = im[y1:y2, x1:x2]
        else:
            sub = im
        if sub.size == 0 or t.shape[0] > sub.shape[0] or t.shape[1] > sub.shape[1]:
            return 0.0
        return float(cv2.matchTemplate(sub, t, cv2.TM_CCOEFF_NORMED).max())

    def locate(self, im: np.ndarray, name: str, region: Optional[Rect] = None) -> Optional[Point]:
        """返回模板左上角在整帧里的坐标（不是中心！胶囊类请用 blob 检测）。"""
        t = self.get(name)
        if t is None:
            return None
        x1, y1, x2, y2 = region or (0, 0, im.shape[1], im.shape[0])
        sub = im[y1:y2, x1:x2]
        if sub.size == 0:
            return None
        v = cv2.matchTemplate(sub, t, cv2.TM_CCOEFF_NORMED)
        _, best, _, loc = cv2.minMaxLoc(v)
        return (x1 + loc[0], y1 + loc[1])


# ---------- 颜色判据 ----------

PINK_LO = np.array([160, 120, 180], np.uint8)
PINK_HI = np.array([179, 255, 255], np.uint8)

GEM_LO = np.array([120, 140, 70], np.uint8)
GEM_HI = np.array([140, 255, 255], np.uint8)

MAX_LO = np.array([8, 150, 200], np.uint8)
MAX_HI = np.array([22, 255, 255], np.uint8)

CYAN_LO = np.array([80, 40, 200], np.uint8)
CYAN_HI = np.array([110, 255, 255], np.uint8)


def _mask(im: np.ndarray, lo, hi, close: int = 0) -> np.ndarray:
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, lo, hi)
    if close:
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((close, close), np.uint8))
    return m


def blobs(mask: np.ndarray, min_w: int, min_h: int,
          max_h: Optional[int] = None, region: Optional[Rect] = None) -> list[Rect]:
    x1, y1 = (region[0], region[1]) if region else (0, 0)
    if region:
        x2, y2 = region[2], region[3]
        mask = mask.copy()
        mask[:y1, :] = 0
        mask[y2:, :] = 0
        mask[:, :x1] = 0
        mask[:, x2:] = 0
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cs:
        x, y, w, h = cv2.boundingRect(c)
        if w >= min_w and h >= min_h and (max_h is None or h <= max_h):
            out.append((x, y, w, h))
    return out


def sorted_centers(rects: Iterable[Rect]) -> list[Point]:
    pts = [(x + w // 2, y + h // 2) for x, y, w, h in rects]
    return sorted(pts, key=lambda t: (t[1] // 120, t[0]))


# ---------- 具体判据 ----------

def pink_pills(im: np.ndarray, region: Optional[Rect] = (330, 200, 1900, 880)) -> list[Point]:
    """卡片上的粉色「强化」胶囊。"""
    m = _mask(im, PINK_LO, PINK_HI, close=9)
    return sorted_centers(blobs(m, 120, 40, region=region))


def gem_positions(im: np.ndarray, region: Optional[Rect] = (330, 200, 1900, 880)) -> list[Point]:
    m = _mask(im, GEM_LO, GEM_HI)
    return sorted_centers(blobs(m, 12, 12, max_h=50, region=region))


def gem_buttons(im: np.ndarray) -> list[Point]:
    """真正可投入的按钮：粉色胶囊 + 同行左侧 50~170px 内有紫宝石。"""
    gems = gem_positions(im)
    out = []
    for px, py in pink_pills(im):
        for gx, gy in gems:
            if abs(gy - py) <= 26 and 50 <= px - gx <= 170:
                out.append((px, py))
                break
    return out


def max_pills(im: np.ndarray, region: Optional[Rect] = (700, 240, 1900, 780)) -> list[Point]:
    """满级卡片右侧那颗橙色 LvMAX 大按钮。"""
    m = _mask(im, MAX_LO, MAX_HI, close=9)
    return sorted_centers(blobs(m, 130, 45, region=region))


def cyan_ratio(im: np.ndarray, region: Rect = (1730, 55, 1880, 125)) -> float:
    x1, y1, x2, y2 = region
    c = im[y1:y2, x1:x2]
    b, g, r = c[:, :, 0].astype(int), c[:, :, 1].astype(int), c[:, :, 2].astype(int)
    return float(((b > 150) & (g > 140) & (r < 140)).mean())


def sale_ratio(im: np.ndarray) -> float:
    """「FLASH RELAY SALE / 轮换秒杀」全屏礼包页的橙色横幅占比。

    2026-12-10 12:34 实机事故：这页盖住整个迷宫主页，mean 恒 123.0、cyan 0.00，
    一路 unknown，左上返回箭头点满 4 次也毫发无伤，runner 卡了 4 分钟。
    该页**第一档是「免费 100 宝石」、第二档 1,500 付费钻**——盲点任何胶囊
    都可能动到钻石口径，必须先认出它、只点右上角白色 X。

    实测：sale 帧 0.364；遗物页/交换所/大厅/结算等对照帧最高 0.156。
    """
    roi = im[300:455, 520:1400]
    if roi.size == 0:
        return 0.0
    m = cv2.inRange(roi, (0, 90, 200), (89, 190, 255))
    return float(m.mean()) / 255.0


def dialog_rect(im: np.ndarray) -> Optional[Point]:
    """确认弹窗的 OK 胶囊中心；没有弹窗返回 None。

    两道闸门，缺一不可：
      1) 粉色胶囊落在弹窗下半部（x750..1250, y690..800）；
      2) 整屏被遮罩压暗（左右任一侧均值 < 110）。
    """
    m = _mask(im, PINK_LO, PINK_HI)
    m[:690, :] = 0
    m[800:, :] = 0
    m[:, :750] = 0
    m[:, 1250:] = 0
    for x, y, w, h in blobs(m, 140, 41):
        if h < 110:
            if not dialog_overlay(im):
                return None
            return (x + w // 2, y + h // 2)
    return None


def dialog_overlay(im: np.ndarray) -> bool:
    left = float(cv2.cvtColor(im[600:900, 0:600], cv2.COLOR_BGR2GRAY).mean())
    top = float(cv2.cvtColor(im[0:300, 0:1900], cv2.COLOR_BGR2GRAY).mean())
    return left < 110 or top < 110


def close_capsule(im: np.ndarray, region: Rect = (600, 820, 1300, 965)) -> Optional[Point]:
    """底部浅青色胶囊（关闭 / 离开）的真实中心。模板只能给到左边缘，所以按形状找。"""
    m = _mask(im, CYAN_LO, CYAN_HI)
    rects = blobs(m, 150, 45, region=region)
    if not rects:
        return None
    best = max(rects, key=lambda r: r[2] * r[3])
    return (best[0] + best[2] // 2, best[1] + best[3] // 2)


def tab_centers(im: np.ndarray) -> Optional[str]:
    """交换所左侧竖排 tab 命中的名字（由调用方提供模板集）。"""
    raise NotImplementedError("由 tasks/exchange.py 提供具体模板")
