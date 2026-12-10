"""muvauto/tasks/maze.py -- 迷宫自动循环

这是第一个正式任务，用来证明引擎 + 像素判据 + 扩展面 能撑起完整流程。
流程与实测坐标全部来自 2026-12-10 的验证，改坐标前先读 vision.py 的注释。

状态机（每轮抓一帧 classify 一次）：
    home      迷宫探索主页     -> 点「探索准备」
    prep      关卡准备         -> 点「出击 / 探索」
    battle    战斗中           -> 点 SKIP（青色 SKIP 字样为准）
    victory   战斗胜利         -> 点「下一步」
    relic     遗物选择         -> 选中间那张
    route     路线选择         -> 点「路线选择」
    result    搜索结算         -> 点「下一步」
    exchange  调装交换所       -> 花矿 + 完成
    confirm   确认弹窗         -> 点 OK
    outside   非迷宫页         -> 只点左上返回箭头
    unknown   未知画面         -> 截图存证，返回箭头自救
"""
from __future__ import annotations

import os
import time
from datetime import datetime

import cv2

from ..core import vision
from ..core.win import (REF_H, REF_W, clear_cover, click, find_window, grab,
                        imwrite, raise_window, unraise_window)

# ---------- 常量：全部实测于 1900x971 基准 ----------

CLICK = {
    "home": (1600, 808),
    "prep": (1710, 918),
    "battle": (1800, 90),
    "victory": (1680, 895),
    "relic": (950, 400),
    "route": (1660, 885),
    "result": (1680, 895),
    "exchange": (1629, 892),
    "back": (66, 47),
    "quest": (1128, 900),   # 大厅底栏「关卡」tab（唯一能进迷宫的入口）
    "mazeentry": (1652, 300),   # 关卡页「迷宫探索」卡片中心
    "leave": (1723, 901),
    "profile": (660, 900),
    "rank": (95, 60),
    # 迷宫主页「区域选择」流程（2026-12-10 实测，1900x971 换算）
    "area_open": (1603, 219),    # 主页「区域选择」按钮
    "area_pick": (940, 285),     # 面板第一行 = 当前可选的最高区域
    "area_ok": (1095, 880),      # 面板「选择」
    "area_close": (1370, 88),    # 面板右上 X
}

TAB = {"daily": (75, 250), "type": (75, 425), "mine": (75, 545), "relic": (75, 670)}
SUB = {"physical": (416, 167), "en": (628, 167), "agile": (843, 167)}

REG = {
    "home_btn": (1440, 760, 1900, 900),
    "prep_btn": (1440, 860, 1900, 971),
    "victory_btn": (1420, 830, 1870, 971),
    "victory_word": (60, 0, 1000, 240),
    "exch_finish": (1420, 830, 1860, 960),
    "route_word": (740, 10, 1180, 110),
    "route_btn": (1480, 820, 1830, 965),
    "relic_word": (740, 5, 1180, 115),
    "relic_band": (780, 130, 1160, 200),
    "result_word": (480, 10, 1460, 150),
    "result_btn": (1420, 850, 1870, 971),
    "mazehome_word": (140, 20, 620, 130),
    "prep_pink": (1430, 770, 1810, 940),
    "leave_pill": (1550, 860, 1840, 960),
    "recruit_tag": (10, 15, 460, 100),
    "profile_close": (540, 830, 790, 971),
    "profile_word": (640, 100, 1260, 250),
    "rank_back": (0, 0, 240, 130),
    "rank_word": (140, 0, 560, 140),
    "shop_word": (540, 120, 900, 250),
    "shop_mark": (90, 490, 520, 660),
    "rental_word": (880, 215, 1460, 300),
    "confirm_ok": (960, 640, 1220, 830),
    # 大厅/关卡页/战斗页锚点（2026-12-10 实测：lobby_nav 0.87、q_title 1.0、
    # skip_btn 0.987 @(1737,58)、skip_v3 0.991 @(1727,68)）
    "lobby_nav": (560, 830, 1450, 971),
    "lobby_res": (1100, 0, 1700, 120),
    "q_title": (20, 0, 480, 120),
    "q_maze": (1480, 130, 1840, 500),
    "skip_btn": (1690, 30, 1892, 145),
    "skip_v3": (1690, 30, 1892, 145),
    # 强化倍率读数带（「×1」胶囊与右侧循环按钮所在的一横条）
    "mult_x1": (1560, 135, 1830, 195),
    "mult_x10": (1560, 135, 1830, 195),
    "mult_max": (1560, 135, 1830, 195),
}

# 交换所卡片槽位（行 y = 319 / 497 / 675，列 x = 888 / 1598）
SLOTS = {
    "type": [(888, 319), (1598, 319), (888, 497), (1598, 497)],
    "mine": [(888, 319), (1598, 319), (888, 497)],
    "relic": [(888, 319), (1598, 319), (888, 497), (1598, 497), (888, 675)],
}
SLOT_HALF = (140, 30)

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TPL_DIR = os.path.join(_ROOT, "assets", "templates")
_STATE_DIR = os.path.join(_ROOT, "data")
_ROT_FILE = os.path.join(_STATE_DIR, ".relic_rot")


def _rot_read(mod=3):
    try:
        n = int(open(_ROT_FILE).read().strip())
    except Exception:
        n = 0
    return n % mod


def _rot_write(n):
    try:
        os.makedirs(_STATE_DIR, exist_ok=True)
        with open(_ROT_FILE, "w") as f:
            f.write(str(n))
    except Exception:
        pass


def _relic_rotation(mod=3):
    """「粘住当前页」的轮转起点（读，不推进）。

    【2026-12-10 07:3x】矿不够把圣遗物三页一次点完，固定顺序会让最后一页永远
    吃不到矿（实测长期 0/5）。
    【2026-12-10 09:2x】区域上调后六页上限从 Lv70 提到 Lv90，六页抢同一种矿。
    【2026-12-10 09:4x】实测每局只够投 2~3 次矿。每局换起点会把矿摊薄成六个半成品，
    所以改成**粘滞**：只有「当前首页真的满了」才前进一格（深度优先，先喂满一页）。
    """
    return _rot_read(mod)


def slot_kind(im, cx, cy):
    """返回 'max' / 'up' / 'nomat' / 'empty'。

    四态实测（窗口 cy±30 / cx±140）：LvMAX 有橙底(orange≈0.85)与粉红底(red≈0.71)；
    可投入有白底青框(white≈0.49)与紫底(purple≈0.19)；
    「强化素材不足」是整块青底(cyan≈0.72)，与青框的 0.04 差一个量级。
    按底色分档，而不是单一颜色阈值。
    """
    hw, hh = SLOT_HALF
    reg = im[cy - hh: cy + hh, cx - hw: cx + hw]
    if reg.size == 0:
        return "empty"
    hsv = cv2.cvtColor(reg, cv2.COLOR_BGR2HSV)
    h = hsv[:, :, 0].astype(int)
    s = hsv[:, :, 1].astype(int)
    v = hsv[:, :, 2].astype(int)
    orange = float(((h >= 8) & (h <= 24) & (s > 140) & (v > 180)).mean())
    red = float(((h <= 8) & (s > 150) & (v > 200)).mean())
    cyan = float(((h >= 88) & (h <= 112) & (s >= 55) & (v >= 145)).mean())
    purple = float(((h >= 115) & (h <= 165) & (s > 60) & (v > 60)).mean())
    white = float(((h >= 85) & (h <= 115) & (s <= 45) & (v >= 195)).mean())
    if orange > 0.45 or red > 0.45:
        return "max"
    if cyan > 0.50:
        return "nomat"
    if white > 0.45 or purple > 0.02 or cyan > 0.04:
        return "up"
    return "empty"


def build_vision():
    return vision.TemplateSet(TPL_DIR, REG)


def classify(im, tv) -> str:
    # 判据顺序与实机跑通 60+ 局的那版保持一致：
    # 【最优先】秒杀礼包页：第一档「免费 100 宝石」、第二档 1,500 付费钻，
    # 绝不能落到任何胶囊分支，只允许点白色 X（见 2026-12-10 12:34 事故）。
    if vision.sale_ratio(im) > 0.25:
        return "sale"
    # 大厅必须先判 —— 2026-12-10 03:4x 被踢回大厅后整屏浅蓝，cyan_ratio=0.42，
    # 原判据直接当成战斗页，连点 SKIP 200+ 次空转两分钟。
    # 战斗页改成「青色占比高 **且** 真看得见 SKIP」。
    if tv.score(im, "lobby_nav") > 0.80 and tv.score(im, "lobby_res") > 0.75:
        return "lobby"
    # 「关卡」选择页：左上标题「关卡」+ 右侧「迷宫探索」卡（大厅与迷宫之间那一页）
    if tv.score(im, "q_title") > 0.85 and tv.score(im, "q_maze") > 0.80:
        return "questpage"
    if vision.cyan_ratio(im) > 0.15 and (
            tv.score(im, "skip_btn") > 0.60
            or tv.score(im, "skip_v2") > 0.60
            or tv.score(im, "skip_v3") > 0.60):
        return "battle"
    # 招募页：右下「招募10次 付费1500」粉色大胶囊落在 route/victory 的点击坐标
    # 附近，误点一次就是 1500 钻，所以放在 exchange 之前，且只点返回箭头。
    if tv.score(im, "recruit_tag") > 0.90:
        return "outside"
    if vision.dialog_rect(im):
        return "confirm"
    if _is_exchange(im):
        return "exchange"
    if tv.score(im, "profile_close") > 0.85 and tv.score(im, "profile_word") > 0.75:
        return "profile"
    if tv.score(im, "rank_back") > 0.85 and tv.score(im, "rank_word") > 0.75:
        return "rank"
    if tv.score(im, "shop_mark") > 0.90 and tv.score(im, "shop_word") > 0.65:
        return "shop"
    if tv.score(im, "rental_word") > 0.75 and tv.score(im, "leave_pill") > 0.85:
        return "rental"
    if tv.score(im, "mazehome_word") > 0.75 and tv.score(im, "prep_pink") > 0.75:
        return "home"
    if tv.score(im, "confirm_ok") > 0.85:
        return "confirm"
    if tv.score(im, "home_btn") > 0.85 and tv.score(im, "prep_pink") > 0.60:
        return "home"
    if tv.score(im, "relic_word") > 0.85 or tv.score(im, "relic_band") > 0.85:
        return "relic"
    if tv.score(im, "route_word") > 0.85 or tv.score(im, "route_btn") > 0.85:
        return "route"
    if tv.score(im, "victory_btn") > 0.93 or (
            tv.score(im, "victory_btn") > 0.85 and tv.score(im, "victory_word") > 0.80):
        return "victory"
    if tv.score(im, "result_word") > 0.85 or tv.score(im, "result_btn") > 0.85:
        return "result"
    if tv.score(im, "prep_btn") > 0.85:
        return "prep"
    if tv.score(im, "leave_pill") > 0.88:
        return "leave"
    return "unknown"


_TAB_TPL: dict = {}


def _is_exchange(im) -> bool:
    """交换所判据：左侧竖排 tab 列的模板命中（外援页/商店页得分极低）。"""
    if not _TAB_TPL:
        return False
    band = im[235:765, 12:168]
    best = 0.0
    for name, t in _TAB_TPL.items():
        if t.shape[0] > band.shape[0] or t.shape[1] > band.shape[1]:
            continue
        best = max(best, float(cv2.matchTemplate(band, t, cv2.TM_CCOEFF_NORMED).max()))
    return best > 0.90


def current_tab(im):
    band = im[235:765, 12:168]
    best, name = -1.0, None
    for n, t in _TAB_TPL.items():
        if t.shape[0] > band.shape[0] or t.shape[1] > band.shape[1]:
            continue
        v = float(cv2.matchTemplate(band, t, cv2.TM_CCOEFF_NORMED).max())
        if v > best:
            best, name = v, n
    return name if best > 0.90 else None


def _load_tab_templates() -> None:
    if _TAB_TPL:
        return
    for n in TAB:
        p = os.path.join(TPL_DIR, "exchcol_%s.png" % n)
        if os.path.exists(p):
            _TAB_TPL[n] = cv2.imdecode(
                __import__("numpy").fromfile(p, __import__("numpy").uint8),
                cv2.IMREAD_COLOR)


def spend_all(h, ctx, tv, max_rounds: int = 400):
    """把交换所七页的槽位点到 LvMAX / 素材不足。返回 (投入次数, 是否全满)。"""
    _load_tab_templates()
    im = grab(h)
    if not _is_exchange(im):
        ctx.log("不在交换所，拒绝花钱")
        return 0, False
    # 交换所总在每日页打开；那是钻石商店，不允许在上面点击
    if current_tab(im) == "daily":
        ctx.log("停在每日页 -> 切到类型装备")
        click(TAB["type"], hwnd=h, delay=0.12)
        time.sleep(1.9)
        im = grab(h)
        if current_tab(im) == "daily":
            ctx.log("切页失败，仍拒绝花钱")
            return 0, False

    # 强化倍率调到 x10。旧版盲点 (1611,157) 三次从不校验，实测那里是「×1」数字
    # 胶囊，点了根本不会切倍率 —— 日志里永远是「投入 3 次」。现在读模板再点页面上
    # 真正的循环按钮 (1766,171)，切完还要验一次。
    for _ in range(4):
        cur = read_mult(im, tv)
        if cur in ("x10", "MAX"):
            ctx.log(f"  倍率 = {cur}")
            break
        click(MULT_XY, hwnd=h, delay=0.12)
        time.sleep(1.0)
        im = grab(h)
    else:
        ctx.warn(f"倍率切不到 x10，当前 {read_mult(im, tv)}")

    # 【2026-12-10 09:2x】轮转范围从「圣遗物三页」扩到「烧矿的六页」——矿是
    # 类型装备三页和圣遗物三页共享的同一种货币。
    magnet = [
        ("类型装备/物理", TAB["type"], SUB["physical"], "type"),
        ("类型装备/EN", TAB["type"], SUB["en"], "type"),
        ("类型装备/敏捷", TAB["type"], SUB["agile"], "type"),
        ("圣遗物/物理", TAB["relic"], SUB["physical"], "relic"),
        ("圣遗物/EN", TAB["relic"], SUB["en"], "relic"),
        ("圣遗物/敏捷", TAB["relic"], SUB["agile"], "relic"),
    ]
    rot_i = _relic_rotation(len(magnet))
    magnet = magnet[rot_i:] + magnet[:rot_i]
    head_label = magnet[0][0]

    # 采掘烧的是资金/训练报告/技术报告，跟矿无关：永远第一，永远不被跳过。
    plans = [("采掘", TAB["mine"], None, "mine")] + magnet

    spent = 0
    result = {}
    exhausted_tabs = set()
    cur_tab = None
    for label, tab_xy, sub_xy, kind in plans:
        if tab_xy != cur_tab:
            click(tab_xy, hwnd=h, delay=0.12)
            time.sleep(1.9)
            im = grab(h)
            cur_tab = tab_xy
            if not _is_exchange(im) or current_tab(im) == "daily":
                ctx.warn("切页异常，中止本次花矿")
                return spent, False
        if sub_xy is not None:
            click(sub_xy, hwnd=h, delay=0.12)
            time.sleep(1.9)
            im = grab(h)

        dry = tab_xy in exhausted_tabs
        before = spent
        stuck = 0
        last_sig = _sig(im)
        rounds = 0
        while rounds < max_rounds and not ctx.stop_requested:
            rounds += 1
            slots = [(xy, slot_kind(im, *xy)) for xy in SLOTS[kind]]
            todo = [(xy, k) for xy, k in slots if k == "up"]
            n_max = sum(1 for _, k in slots if k == "max")
            if not todo or dry:
                allmax = n_max == len(slots)
                ctx.log(f"  {label}: 无可投入槽位 LvMAX {n_max}/{len(slots)}"
                        + ("  -> 满" if allmax else "  -> 未满"))
                result[label] = allmax
                break
            xy, _k = todo[0]
            click(xy, hwnd=h, delay=0.12)
            time.sleep(1.45)
            im = grab(h)
            if not _is_exchange(im):
                ctx.warn("点击后离开交换所，中止")
                return spent, False
            spent += 1
            sig = _sig(im)
            moved = abs(sig - last_sig) > 0.35
            last_sig = sig
            if moved:
                stuck = 0
                continue
            stuck += 1
            if stuck >= 3:
                ctx.log(f"  {label}: 点不动了（矿不足）{n_max}/{len(slots)} LvMAX")
                result[label] = False
                break
        if not result.get(label, False) and spent - before < 6:
            exhausted_tabs.add(tab_xy)

    all_max = all(result.values()) and len(result) == len(plans)
    # 粘滞起点推进：首页满了才轮到下一页，避免矿被摊薄成六个半成品。
    if result.get(head_label):
        _rot_write((rot_i + 1) % len(magnet))
        ctx.log(f"  首页「{head_label}」已满 -> 下局起点前进一格")
    else:
        ctx.log(f"  首页「{head_label}」未满 -> 下局继续喂它")
    ctx.log(f"花矿结束：投入 {spent} 次，{'全满' if all_max else '未满'}")
    return spent, all_max


def _sig(im) -> float:
    g = cv2.cvtColor(im[230:800, 330:1900], cv2.COLOR_BGR2GRAY)
    return float(cv2.resize(g, (160, 40), interpolation=cv2.INTER_AREA).mean())


MULT_XY = (1766, 171)   # 「强化倍率」右侧蓝色循环按钮（实测蓝 blob 中心）
SALE_CLOSE = (1764, 57)  # 秒杀礼包页右上角白色 X（白字 bbox x1743..1785 / y37..78）


def read_mult(im, tv) -> str | None:
    """读强化倍率当前显示值：x1 / x10 / MAX。"""
    best, name = 0.0, None
    for n in ("mult_x1", "mult_x10", "mult_max"):
        v = tv.score(im, n)
        if v > best:
            best, name = v, n
    if best < 0.85:
        return None
    return {"mult_x1": "x1", "mult_x10": "x10", "mult_max": "MAX"}[name]


def pick_top_area(h, ctx) -> bool:
    """打开「区域选择」面板并选中第一行（当前可选的最高区域）。

    只点主页右箭头 (1755,215) 一次够不到最高档 —— 实测按一次画面不动，
    日志却刷「区域 +1」。必须走面板。
    """
    im = grab(h)
    if tv_score(im, "mazehome_word") < 0.70:
        ctx.log("    area: 不在迷宫主页，放弃调整")
        return False
    click(CLICK["area_open"], hwnd=h, delay=0.15)
    time.sleep(1.6)
    im = grab(h)
    if tv_score(im, "mazehome_word") > 0.75:
        ctx.log("    area: 面板没打开（仍是主页）")
        return False
    click(CLICK["area_pick"], hwnd=h, delay=0.15)
    time.sleep(1.1)
    click(CLICK["area_ok"], hwnd=h, delay=0.15)
    time.sleep(2.0)
    ok = tv_score(grab(h), "mazehome_word") > 0.75
    ctx.log(f"    area: 选择最高区域 -> {'成功' if ok else '未回到主页'}")
    return ok


_TV = None


def tv_score(im, name):
    global _TV
    if _TV is None:
        _TV = build_vision()
    return _TV.score(im, name)


def finish_exchange(h, ctx, tries: int = 6) -> bool:
    for _ in range(tries):
        im = grab(h)
        ok = vision.dialog_rect(im)
        if ok:
            ctx.log(f"  确认框 -> OK {ok}")
            click(ok, hwnd=h, delay=0.15)
            time.sleep(2.2)
            continue
        if not _is_exchange(im):
            return True
        click(CLICK["exchange"], hwnd=h, delay=0.15)
        time.sleep(2.0)
    return not _is_exchange(grab(h))


def wait_stable(h, secs=1.4, timeout=25.0, thresh=6.0):
    """等画面静止：日服加载慢，抢点在未完成的界面上会把自己点出界面。"""
    t_end = time.time() + timeout
    prev = cv2.cvtColor(grab(h), cv2.COLOR_BGR2GRAY)
    while time.time() < t_end:
        time.sleep(secs)
        cur = cv2.cvtColor(grab(h), cv2.COLOR_BGR2GRAY)
        if cur.shape == prev.shape and float(cv2.absdiff(cur, prev).mean()) < thresh:
            return grab(h)
        prev = cur
    return grab(h)


def run_maze(ctx, *, target_cycles=400, maxt=8 * 3600, outdir=None):
    """迷宫主循环。返回 True 表示跑到目标或时间上限。"""
    tv = build_vision()
    h = find_window()
    if not h:
        ctx.error("找不到游戏窗口")
        return False
    raise_window(h)
    cleared = clear_cover(h)
    if cleared:
        ctx.log("已最小化压住游戏的控制台: " + ", ".join(cleared))
    _load_tab_templates()
    outdir = outdir or os.path.join(_ROOT, "data", "shots")
    os.makedirs(outdir, exist_ok=True)

    cycles = 0
    battles = relics = 0
    unk = stalls = backs = 0
    back_n = 0
    conf_n = 0
    sales = 0
    last_allmax = None
    t0 = time.time()

    ctx.log(f"迷宫任务开始 hwnd={h} 目标={target_cycles} 局")

    while cycles < target_cycles and time.time() - t0 < maxt and not ctx.stop_requested:
        im = grab(h)
        st = classify(im, tv)
        if st == "unknown":
            # 战斗入场演出（角色已上场、TURN/SKIP 未出）不该被返回箭头按掉。
            settled = None
            for _wait in range(5):
                time.sleep(1.5)
                im2 = grab(h)
                st2 = classify(im2, tv)
                if st2 != "unknown":
                    settled = (st2, im2)
                    break
            if settled:
                st, im = settled
            else:
                unk += 1
                p = os.path.join(outdir, f"UNK_{datetime.now():%H%M%S}.png")
                try:
                    imwrite(p, im)
                except Exception:
                    pass
                ctx.log(f"unknown #{unk} -> {p}")
                if backs < 4:
                    backs += 1
                    click(CLICK["back"], hwnd=h, delay=0.12)
                    time.sleep(1.8)
                    unk = 0
                    continue
                if unk >= 4:
                    stalls += 1
                    ctx.warn(f"卡住 {stalls}/6，等 30 秒")
                    if stalls >= 6:
                        ctx.error("连续 6 次卡住，放弃本轮")
                        return False
                    time.sleep(30)
                    unk = 0
                continue
        unk = stalls = backs = 0
        if st != "confirm":
            conf_n = 0

        if st == "battle":
            battles += 1
            ctx.log(f"battle #{battles} -> SKIP")
            click(CLICK["battle"], hwnd=h)
            time.sleep(2.0)
        elif st == "sale":
            # 全屏秒杀礼包页：**只点右上角白色 X，绝不碰任何胶囊**
            # （第一档「免费 100 宝石」，第二档 1,500 付费钻）。
            sales += 1
            ctx.log(f"sale popup -> 关闭 X {SALE_CLOSE} (#{sales})")
            click(SALE_CLOSE, hwnd=h, delay=0.15)
            time.sleep(2.2)
            if classify(grab(h), tv) == "sale":
                ctx.log("  X 没关掉 -> 再点一次")
                click((SALE_CLOSE[0] - 3, SALE_CLOSE[1] + 3), hwnd=h, delay=0.15)
                time.sleep(2.2)
            if sales >= 8:
                ctx.log("sale 页连关 8 次仍在 -> 停手等救援")
                time.sleep(30)
                sales = 0
        elif st == "relic":
            relics += 1
            click(CLICK["relic"], hwnd=h)
            time.sleep(1.6)
        elif st == "route":
            click(CLICK["route"], hwnd=h)
            time.sleep(1.8)
        elif st == "victory":
            click(CLICK["victory"], hwnd=h)
            time.sleep(1.8)
        elif st == "result":
            click(CLICK["result"], hwnd=h)
            time.sleep(1.8)
        elif st == "prep":
            wait_stable(h, secs=1.4, timeout=25.0)
            click(CLICK["prep"], hwnd=h)
            time.sleep(3.0)
        elif st == "rental":
            click(CLICK["rental"] if "rental" in CLICK else CLICK["leave"], hwnd=h, delay=0.15)
            time.sleep(1.8)
        elif st in ("leave", "shop"):
            click(CLICK["leave"], hwnd=h, delay=0.15)
            time.sleep(1.8)
        elif st == "profile":
            xy = vision.close_capsule(im) or CLICK["profile"]
            click(xy, hwnd=h, delay=0.15)
            time.sleep(1.6)
        elif st == "rank":
            click(CLICK["rank"], hwnd=h, delay=0.15)
            time.sleep(1.8)
        elif st == "outside":
            click(CLICK["back"], hwnd=h, delay=0.15)
            time.sleep(2.0)
        elif st == "questpage":
            ctx.log("关卡页 -> 点「迷宫探索」进迷宫")
            click(CLICK["mazeentry"], hwnd=h, delay=0.15)
            time.sleep(2.5)
        elif st == "lobby":
            # 大厅：底部导航里有「招募」「商店」，点一下就可能花钻石，只点返回箭头
            back_n += 1
            ctx.log(f"lobby #{back_n} -> 点底栏「关卡」进迷宫")
            if back_n > 10:
                ctx.warn("大厅点关卡 10 次没进去 -> 停手等救援")
                time.sleep(60)
                back_n = 0
            click(CLICK["quest"], hwnd=h, delay=0.15)
            time.sleep(2.0)
        elif st == "exchange":
            spent, allmax = spend_all(h, ctx, tv)
            last_allmax = allmax
            finish_exchange(h, ctx)
            wait_stable(h, secs=1.6, timeout=40.0)
            time.sleep(3.0)
            if allmax:
                # 【2026-12-10 08:4x】只点主页右箭头 (1755,215) 一次够不到最高档，
                # 日志会刷「区域 +1」而画面不动。改为开「区域选择」面板选第一行。
                ctx.log("全区满级 -> 打开区域选择，选最高档")
                if not pick_top_area(h, ctx):
                    ctx.warn("区域没升上去（面板未选中）")
        elif st == "confirm":
            conf_n += 1
            ok = vision.dialog_rect(im)
            if conf_n <= 6 and ok:
                click(ok, hwnd=h, delay=0.15)
                time.sleep(2.2)
            elif conf_n <= 12:
                click(CLICK["back"], hwnd=h, delay=0.15)
                time.sleep(2.0)
            else:
                ctx.warn("确认框关不掉，等待 30 秒")
                time.sleep(30)
                conf_n = 0
        elif st == "home":
            cycles += 1
            ctx.log(f"=== cycle {cycles} start ===")
            wait_stable(h, secs=1.5, timeout=30.0)
            time.sleep(4.0)
            if classify(grab(h), tv) != "home":
                time.sleep(5.0)
            click(CLICK["home"], hwnd=h)
            time.sleep(3.0)

    ctx.log(f"迷宫任务结束 cycles={cycles} battles={battles}")
    try:
        unraise_window(h)     # 别把游戏留在「总在最前」，否则界面被它压着
    except Exception:
        pass
    return cycles >= target_cycles


def register(engine):
    """把任务挂到引擎上。UI 与扩展看到的就是这个名字。"""

    @engine.register_task("maze", "迷宫循环",
                          description="自动刷迷宫：战斗/遗物/路线/交换所强化",
                          max_seconds=8 * 3600)
    def _maze(ctx):
        target = int(ctx.get("target_cycles", 400))
        return run_maze(ctx, target_cycles=target)
