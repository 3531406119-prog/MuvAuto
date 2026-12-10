"""extensions/example_daily_check.py -- 扩展示例

演示「只加一个文件就能长出新功能」：
  * 注册一个任务（会出现在左栏「任务」列表里）；
  * 注册一个面板（会长在右栏「状态」下面）。

复制这个文件改名，就能加自己的功能 —— 不需要改 muvauto 里任何一行。
内置的 maze / probe 也是一样的写法，只是它们是随包发的。
"""


def register(api):
    @api.task("ext_hello", "扩展示例任务", description="只写日志，不点游戏")
    def ext_hello(ctx):
        ctx.log("扩展示例跑起来了：扩展示例任务")
        ctx.log("要加真功能，就把这里的逻辑换成你的抓帧 / 点击")
        # 返回 False 表示「还没到目标」，True 表示「这一轮完成了」
        return False

    def panel(parent, app):
        import tkinter as tk

        tk.Label(parent, text="扩展示例", bg="#1a1f29", fg="#e6e9ef",
                 font=("Microsoft YaHei", 10, "bold")).pack(
            anchor="w", padx=12, pady=(18, 4))
        tk.Label(parent, text="来自 extensions 目录，删文件即卸载",
                 bg="#1a1f29", fg="#8b93a3", wraplength=210, justify="left",
                 font=("Microsoft YaHei", 8)).pack(anchor="w", padx=12)

    api.register_panel(panel)
