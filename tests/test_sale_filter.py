"""回归测试：sale（秒杀礼包）页判定不能误伤任何其它页面。

用法：python tests/test_sale_filter.py
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import cv2                                        # noqa: E402
import numpy as np                                 # noqa: E402
from muvauto.core import vision                   # noqa: E402
from muvauto.tasks import maze as mm              # noqa: E402

FIX = os.path.join(HERE, "fixtures")

# 这些帧必须判成 sale（实机截的秒杀礼包页，JPEG q80 压缩后入库）
SALE_FRAMES = [os.path.join(FIX, f) for f in ("sale_1.jpg", "sale_2.jpg", "sale_3.jpg")]
# 这些帧绝不能被判成 sale（圣遗物页 / 类型装备页 / 大厅 / 结算页）
CTRL_FRAMES = [os.path.join(FIX, f) for f in (
    "ctrl_relic.jpg", "ctrl_agfull.jpg", "ctrl_agi.jpg", "ctrl_hall.jpg",
    "ctrl_hall2.jpg", "ctrl_relall.jpg", "ctrl_finish.jpg")]
THRESHOLD = 0.25


def _load(path):
    # cv2.imread 打不开中文路径；必须走 imdecode
    with open(path, "rb") as f:
        buf = np.frombuffer(f.read(), dtype=np.uint8)
    im = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if im is None or im.shape[:2] != (971, 1900):
        return None
    return im


def main() -> int:
    fails = 0
    print("threshold = %.2f" % THRESHOLD)

    for p in SALE_FRAMES:
        im = _load(p)
        if im is None:
            print("  [skip] %s（缺帧或尺寸不符）" % os.path.basename(p))
            continue
        r = vision.sale_ratio(im)
        ok = r > THRESHOLD and mm.classify(im, _tv(im)) == "sale"
        print("  %s sale=%.3f classify=%-8s %s"
              % (os.path.basename(p), r, mm.classify(im, _tv(im)),
                 "PASS" if ok else "**FAIL**"))
        fails += 0 if ok else 1

    for p in CTRL_FRAMES:
        im = _load(p)
        if im is None:
            continue
        r = vision.sale_ratio(im)
        cls = mm.classify(im, _tv(im))
        ok = r <= THRESHOLD and cls != "sale"
        print("  %s sale=%.3f classify=%-8s %s"
              % (os.path.basename(p), r, cls,
                 "PASS" if ok else "**FAIL**"))
        fails += 0 if ok else 1

    print("失败 %d 项" % fails)
    return 1 if fails else 0


_TV = None


def _tv(_im=None):
    global _TV
    if _TV is None:
        _TV = mm.build_vision()
    return _TV


if __name__ == "__main__":
    sys.exit(main())
