"""sale 分支的离线实机演练：真的去关一次秒杀页。

前置条件：游戏当前停在 FLASH RELAY SALE 页（sale_ratio > 0.25）。
如果没有这页，脚本只报告状态、不发任何点击。

用法：python tools/dryrun_sale.py
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from muvauto.core import vision                        # noqa: E402
from muvauto.core.win import (click, find_window, grab,  # noqa: E402
                              raise_window, REF_H, REF_W)
from muvauto.tasks.maze import SALE_CLOSE             # noqa: E402


def main() -> int:
    h = find_window()
    if not h:
        print("窗口没找到，游戏没开？")
        return 1
    raise_window(h)
    time.sleep(1.2)

    im = grab(h)
    r = vision.sale_ratio(im)
    print("hwnd=%s  frame=%sx%s  sale_ratio=%.3f"
          % (h, im.shape[1], im.shape[0], r))
    if im.shape[:2] != (REF_H, REF_W):
        print("注意：基准帧尺寸不是 %dx%d，判定可能失真" % (REF_W, REF_H))
    if r <= 0.25:
        print("当前不在秒杀页（%.3f <= 0.25），不发点击，退出。" % r)
        return 0

    print("确认是秒杀页 -> 只点白色 X %s，绝不碰胶囊" % (SALE_CLOSE,))
    click(SALE_CLOSE, hwnd=h, delay=0.15)
    time.sleep(2.2)
    im2 = grab(h)
    r2 = vision.sale_ratio(im2)
    print("关完后 sale_ratio=%.3f（<=0.25 即已关闭）" % r2)
    return 0 if r2 <= 0.25 else 2


if __name__ == "__main__":
    sys.exit(main())
