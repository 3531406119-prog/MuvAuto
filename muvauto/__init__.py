"""muvauto -- Muv-Luv Girls Garden 自动化工具集

包结构（都是稳定的扩展面，改动请看 README.md）

    muvauto/core/win.py       窗口定位 / 抓帧 / 点击（基准坐标系 1900x971）
    muvauto/core/logbus.py    日志与事件总线
    muvauto/core/vision.py    模板匹配 + 颜色检测（所有像素判据集中在这里）
    muvauto/core/engine.py    任务调度与运行回合
    muvauto/core/plugin.py    扩展加载器（extensions/ 目录）
    muvauto/tasks/*.py        具体任务：迷宫循环、交换所强化 ...
    muvauto/ui/app.py         tkinter 外壳
"""
__version__ = "1.0.0"
