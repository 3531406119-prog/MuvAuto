# MuvAuto

《マブラヴ ガールズガーデン》(Muv-Luv Girls Garden) 的**像素级桌面自动化壳**。

不开挂、不读内存、不注入进程、不碰网络协议——只看屏幕、只发鼠标点击。
现在内置的任务是「迷宫自动循环」：刷关、选遗物、走路线、进交换所花矿、全满后上调区域，
从早跑到晚不用管。骨架是通用的：加新玩法只要丢一个文件进 `extensions/`。

> 只在 Windows 上跑（用 `ctypes` 调 Win32 的窗口/截图/鼠标接口）。

![界面](docs/ui.png)

<sub>界面（此时游戏没开，所以顶栏写着「窗口未找到」；右栏的「圣遗物进度」是只读示例扩展）</sub>

---

## 它能干什么

| 能力 | 说明 |
|---|---|
| 迷宫循环 | 自动出击、跳过战斗、选遗物、选路线、结算 |
| 交换所自动投矿 | 采掘 → 类型装备×3 → 圣遗物×3，按「先喂满一页再换」的粘滞顺序 |
| 全满上调区域 | 走「区域选择」面板选最高档，而不是傻点右箭头 |
| 意外页面自救 | 大厅 / 关卡页 / 招募 / 商店 / 个人资料卡 / 确认弹窗 / 秒杀礼包页，各有分支 |
| 目标局数 | 1–9999，会记进设置；也可以纯命令行 headless 跑 |
| 扩展位 | 注册新任务、往右栏加面板，零改动核心代码 |

跑起来的样子：左栏选任务 → 右上「▶ 开始」→ 中间日志滚动，右栏是状态和扩展面板。
任务线程和界面线程分离，随时能停。

---

## 三条红线（写死在代码里）

1. **绝不动钻石。** 交换所每次都以「每日」页打开，而每日页就是钻石商店——
   `spend_all()` 一旦发现停在每日页，只做一件事：切到「类型装备」，在上面一个按钮都不点。
2. **秒杀礼包页只点白色 X。** 那一页第一档是「免费 100 宝石」、第二档是 1,500 付费钻，
   点错一次就是钱。判据只认橙色横幅，动作只有右上角的 X `(1764, 57)`。
3. **大厅里不乱点。** 大厅底栏有「招募」「商店」，点了就可能花钻；只点底栏「关卡」。

---

## 怎么跑

```powershell
pip install -r requirements.txt      # opencv-python / numpy / Pillow；tkinter 是 Python 自带的

python run.py doctor                 # 自检：依赖 / 游戏窗口 / 模板 / 任务注册
MuvAuto.bat                          # 双击启动（自动找 pythonw，不弹控制台）
pythonw run.py                       # 同上，手动版
python run.py run maze 600 target_cycles=20   # 不开界面跑 600 秒，目标 20 局
```

`doctor` 全绿再开跑。游戏窗口必须是**可交互的普通窗口**，被别的东西压住就抓不到画面。

### 想要一个 exe

不想自己打包的话，去 [Releases](https://github.com/3531406119-prog/MuvAuto/releases/latest) 下现成的
`MuvAuto.exe`（Windows x64，约 75 MB，不需要装 Python）。

自己打：

```powershell
build_exe.bat            # 双击即可，产物在 dist\MuvAuto.exe
```

单文件、约 75 MB、不需要装 Python。打包后 `assets/` 被压进 exe（启动时解到临时目录），
`extensions/` 仍然读 exe 隔壁那份——所以**把 `MuvAuto.exe` 和 `extensions/` 放同一个文件夹**就能用，
往里丢 `.py` 照样生效。路径统一走 `muvauto/core/paths.py`：`app_root()` 是可写根（exe 所在目录），
`resource_root()` 是只读资源根（onefile 时是 `sys._MEIPASS`）。

---

## 目录

```
MuvAuto/
├─ run.py                    入口：界面 / doctor / headless
├─ MuvAuto.bat               双击启动（源码版）
├─ build_exe.bat             打单文件 exe
├─ assets/templates/         像素模板（全部在 1900x971 基准坐标系下标定）
├─ muvauto/
│  ├─ core/
│  │  ├─ win.py              唯一和 Win32 打交道的地方：抓帧、点击、找窗口、清遮挡
│  │  ├─ vision.py           所有「这屏是什么」的判据（模板匹配 / 颜色占比 / 弹窗几何）
│  │  ├─ engine.py           任务注册 + 线程 + 停止信号
│  │  ├─ logbus.py           日志与事件总线
│  │  ├─ plugin.py           扩展加载器
│  │  ├─ paths.py            可写根 / 资源根的唯一定义（源码与打包共用）
│  │  └─ settings.py         配置持久化
│  ├─ tasks/maze.py          迷宫循环（状态机 + 交换所投矿）
│  └─ ui/app.py              tkinter 外壳
├─ extensions/               新功能丢这里，不用改核心
├─ tests/                    回归测试（带实机截图夹具）
└─ tools/                    离线演练脚本
```

### 三层约定

| 层 | 只做 | 不许做 |
|---|---|---|
| `core/win.py` | 把屏幕像素搬进来、把点击发出去 | 任何业务判断 |
| `core/vision.py` | 回答「这屏是什么」 | 任何流程控制 |
| `tasks/*.py` | 决定先点哪、后点哪 | 手写 HSV 阈值、直接 print |

好处很实际：窗口尺寸变了只改 `win.py`；页面改版只改 `vision.py`；加新玩法只加 `tasks/*.py`。

### 坐标系

`win.grab()` 永远返回 **1900×971** 的基准帧，`win.click(x, y)` 收基准坐标、自动换算回游戏窗口的原生像素。
所以模板和坐标只标定一次。**不做归一化会出事**：客户端从 1900×971 变成 1919×991 那次，
`cyan_ratio` 把大厅误判成战斗页，连点 SKIP 两百多次。

---

## 状态机（拿一帧判一次）

| 状态 | 判据 | 动作 |
|---|---|---|
| `sale` | 橙色横幅色块占比 > 0.25 | 只点右上角白 X |
| `lobby` | 底栏模板 + 资源条模板同时命中 | 点底栏「关卡」 |
| `questpage` | 左上「关卡」标题 + 右侧「迷宫探索」卡 | 点迷宫卡 |
| `battle` | 真的看得见 SKIP 字样 **且** 青色占比 > 0.15 | 点 SKIP |
| `confirm` | 粉色 OK 胶囊 **且** 落在弹窗下半部 | 点实时算出的 OK 坐标 |
| `exchange` | 左侧竖排 tab 列命中 `exchcol_*` | 进投矿流程 |
| `home` / `prep` / `victory` / `relic` / `route` / `result` | 各自的标题或按钮模板 | 点对应按钮 |
| `outside` / `profile` / `rank` / `rental` / `shop` | 兜底分类 | 返回箭头逃生 |
| `unknown` | 以上都不是 | 截图存证 → 等演出结束 → 返回箭头自救，连卡 6 次停手 |

---

## 加一个功能

不碰核心，只加一个文件，例如 `extensions/daily_shop.py`：

```python
def register(api):
    @api.task("daily_shop", "每日商店领取")
    def daily_shop(ctx):
        ctx.log("开始检查每日免费领取")
        ...
        return ctx.stop_requested          # True 表示收到停止请求

    def panel(parent, app):                # 还可以往右栏加一页
        ...
    api.register_panel(panel)
```

`api` 给到：`bus`（日志/事件）、`win`（抓帧点击）、`vision`（判据）、`settings`（持久化）、`engine`（注册任务）。
事件可以订阅：`api.bus.on("state", fn)` / `api.bus.on("*", fn)`。

仓库里的 `extensions/relic_panel.py` 是现成例子：一个**只读**任务（抓帧分类，不发任何点击）
加一个进度面板（解析 `data/maze.log` 里的投矿终值）。只读是有意的——就算误点开始也伤不到账号。

---

## 交换所投矿：为什么要有「轮转」

交换所七页共用**同一种矿**：类型装备三页（物理型 / EN型 / 敏捷型）+ 圣遗物三页（同三属性），
外加一页「采掘」（烧的是资金/训练报告，跟矿无关，永远第一个做）。

固定顺序「物理 → EN → 敏捷」会出事：前两页先把矿吃光，最后一页永远停在 3/5，日志却写「全区满级」。
现在的做法是**粘滞轮转**——当前首页真的满了才前进一格，先喂满一页再换下一页：

```python
rot_i  = _relic_rotation(len(magnet))         # 读游标
magnet = magnet[rot_i:] + magnet[:rot_i]      # 旋转起点
...
if result[head_label]:                        # 首页满了
    _rot_write((rot_i + 1) % len(magnet))     # 才推进游标
```

每局只够投 2~3 次矿，摊薄成六个半成品是最坏的结果。

---

## 踩过的坑（都在代码注释里，这里只列结论）

1. **别让任何窗口压在游戏上**——抓的是屏幕像素，压住就抓到黑屏。
2. **控制台也算窗口**——`python.exe` 启动会自带一个控制台，正好压在游戏上，判据全 `unknown`。
   `win.clear_cover()` + `ui.app._hide_own_console()` 会主动把它藏掉；用 `MuvAuto.bat` 更稳。
3. **确认弹窗用「粉色 + 位置」双判据**——只认粉色会被「社团对抗 GROUP PURPLE」横幅骗到。
   弹窗不遮左侧 tab 列，所以分类顺序里 `confirm` 必须排在 `exchange` 前面。
4. **倍率要点真按钮**——盲点「×1」数字胶囊三次不会切倍率，日志永远停在「投入 3 次」。
5. **区域上调要开面板**——只点右箭头一次够不到最高档。
6. **模板匹配分数会飘**——阈值都是实测留的余量，改页面前先跑 `doctor` 和回归测试。
7. **中文路径读图**——`cv2.imread` 打不开，必须 `np.fromfile` + `cv2.imdecode`。

---

## 测试

```powershell
python tests/test_sale_filter.py     # 秒杀页判据不能误伤其它页面（带 10 张实机截图夹具）
python -m compileall -q muvauto extensions tests tools
```

夹具在 `tests/fixtures/`，JPEG q80，体积压到能进仓库。判定阈值 0.25：秒杀页实测 0.36，
圣遗物页/大厅/结算页最高 0.16，中间有明确余量。

---

## 已知限制

- 只支持 Windows，且游戏窗口不能最小化/被遮挡。
- 分辨率与客户端版本变了要重新标定模板（`assets/templates/` 全部是 1900×971 基准下的裁片）。
- 没有 OCR：所有中文判定都靠模板和颜色，所以游戏改版就得补模板。
- 游戏自己的网络掉线、维护、活动弹窗，只能靠「unknown → 返回箭头 → 等 30 秒」硬扛。

---

## 免责声明

仅供个人学习与研究桌面自动化的写法。使用前请自行确认游戏的服务条款；
自动化可能被判定为违规，账号风险由使用者承担。仓库内不含任何游戏资源文件，
`assets/templates/` 只是屏幕判据用的像素裁片。

MIT License.
