# -*- coding: utf-8 -*-
"""生成示例业务程序：让第一次拿到工具的人马上有东西可以加壳、发证、激活。

生成出来的目录结构：
    小账本/
      主程序.py        def main()，Tkinter 界面
      context.py       启动器注入运行器的地方（必须和主程序同目录）
      src/
        func_<代号>.py 收费功能，入口 run()
      说明.txt         下一步怎么做
"""
import os
import time

CONTEXT_SOURCE = '''# -*- coding: utf-8 -*-
"""Application-owned context: the shell injects a runner here once."""
_runner = None


class FeatureUnavailable(Exception):
    """这个功能没授权（没买 / 过期 / 还没激活）。"""

    def __init__(self, code, reason):
        super().__init__("%s（%s）" % (reason, code))
        self.code = code
        self.reason = reason


def configure(runner):
    """由启动器在跑主程序之前调用一次。"""
    global _runner
    _runner = runner


def reset():
    """测试用：清掉注入的运行器。"""
    global _runner
    _runner = None


def run_feature(code, *args, **kwargs):
    if _runner is None:
        raise RuntimeError("程序没有通过启动器运行：context 还没有注入运行器。")
    return _runner(code, *args, **kwargs)
'''

MAIN_SOURCE = '''# -*- coding: utf-8 -*-
"""{title}：业务程序（示例，由一机一码授权工具生成）。"""
import tkinter as tk
from tkinter import messagebox

from context import FeatureUnavailable, run_feature


{free_functions}

{paid_functions}

def main():
    root = tk.Tk()
    root.title("{title}")
    root.minsize(360, 0)
    root.resizable(True, True)

    tk.Label(root, text="{title}", font=("Microsoft YaHei", 16, "bold")).pack(
        pady=(14, 8))

    body = tk.Frame(root)
    body.pack()
{buttons}
    tk.Button(root, text="退出", width=10, command=root.destroy).pack(pady=12)
    root.mainloop()


if __name__ == "__main__":
    main()
'''

FREE_FUNCTION = '''def free_{code}():
    messagebox.showinfo("{title}", "{button}：示例功能执行成功")
'''

PAID_FUNCTION = '''def paid_{code}():
    try:
        return run_feature("{code}")
    except FeatureUnavailable as error:
        messagebox.showwarning("该功能未授权", str(error))
'''

FEATURE_SOURCE = '''# -*- coding: utf-8 -*-
"""示例收费功能：{title}。"""

from tkinter import messagebox


def run(*_args, **_kwargs):
    messagebox.showinfo(
        "{title}",
        "{title}：示例功能执行成功。\\n\\n"
        "这段代码在 mod/{code}.bin 里，只有拿到授权才会被解密执行。")
    return True
'''

README_SOURCE = """{title}（示例程序，由一机一码授权工具生成）

免费功能（不需要授权）：
{free_list}

收费功能（需要授权，激活后才能用）：
{paid_list}

下一步：
  1. 打开 工具/一机一码授权工具.py，切到「① 加壳」；
  2. 主程序选：{main_path}
  3. 产品名称可以填「{title}」或你自己的名字，点「开始加壳」；
  4. 运行生成的启动器，复制身份码，去「② 发证」签发授权码；
  5. 把授权码粘回启动器激活，收费按钮就能用了。

改代码：
  - 主程序在根目录；免费功能直接写在 主程序.py 里；
  - 收费功能是 src/func_<代号>.py，代号就是授权里的功能名，别随便改；
  - 想加收费功能：新建 src/func_<代号>.py，再在 主程序.py 里 run_feature("<代号>")。
"""

PRESETS = [
    {
        "name": "小账本",
        "free": [("balance", "看余额"), ("record", "记一笔")],
        "paid": [("export", "导出 Excel"), ("report", "月度报表"),
                 ("backup", "数据备份"), ("chart", "消费图表"),
                 ("multi", "多账本")],
    },
    {
        "name": "工具箱",
        "free": [("note", "便签"), ("timer", "倒计时")],
        "paid": [("qrcode", "二维码生成"), ("compress", "图片压缩"),
                 ("mergepdf", "PDF 合并"), ("rename", "批量改名"),
                 ("watermark", "图片水印")],
    },
    {
        "name": "日记本",
        "free": [("write", "写日记"), ("read", "翻日记")],
        "paid": [("exportpdf", "导出 PDF"), ("encrypt", "日记加密"),
                 ("search", "全文搜索"), ("cloud", "云备份"),
                 ("backup", "日记备份")],
    },
]


def preset_names():
    return [item["name"] for item in PRESETS]


def folder_name(name):
    text = str(name or "").strip()
    cleaned = "".join("_" if ch in '\\/:*?"<>|' else ch for ch in text)
    return cleaned or "示例程序"


def plan(index, free_count, paid_count):
    """返回要生成的功能清单：({"free": [...], "paid": [...]}, 名称)。"""
    preset = PRESETS[index % len(PRESETS)]
    free_count = max(1, min(int(free_count), len(preset["free"])))
    paid_count = max(1, min(int(paid_count), len(preset["paid"])))
    return {
        "name": preset["name"],
        "free": preset["free"][:free_count],
        "paid": preset["paid"][:paid_count],
    }


def generate(parent_dir, index, free_count, paid_count, overwrite=False,
             with_doc=True):
    """在 parent_dir/<软件名> 下生成示例程序，返回目录路径。"""
    plan_data = plan(index, free_count, paid_count)
    title = plan_data["name"]
    target = os.path.join(parent_dir, folder_name(title))
    if os.path.isdir(target) and os.listdir(target) and not overwrite:
        raise ValueError("目录已存在且不是空的：%s" % target)
    src = os.path.join(target, "src")
    os.makedirs(src, exist_ok=True)

    free_functions = "\n".join(
        FREE_FUNCTION.format(code=code, title=title, button=button)
        for code, button in plan_data["free"])
    paid_functions = "\n".join(
        PAID_FUNCTION.format(code=code) for code, _label in plan_data["paid"])
    buttons = []
    for code, button in plan_data["free"]:
        buttons.append('    tk.Button(body, text="%s", width=24,'
                       ' command=free_%s).pack(pady=3)' % (button, code))
    for code, label in plan_data["paid"]:
        buttons.append('    tk.Button(body, text="%s（收费）", width=24,'
                       ' command=paid_%s).pack(pady=3)' % (label, code))

    with open(os.path.join(target, "context.py"), "w", encoding="utf-8") as handle:
        handle.write(CONTEXT_SOURCE)
    with open(os.path.join(target, "主程序.py"), "w", encoding="utf-8") as handle:
        handle.write(MAIN_SOURCE.format(
            title=title, free_functions=free_functions,
            paid_functions=paid_functions, buttons="\n".join(buttons)))

    for code, label in plan_data["paid"]:
        with open(os.path.join(src, "func_%s.py" % code), "w",
                  encoding="utf-8") as handle:
            handle.write(FEATURE_SOURCE.format(title=label, code=code))

    free_list = "\n".join("  - %s" % button for _code, button in plan_data["free"])
    paid_list = "\n".join("  - %s（代号 %s）" % (label, code)
                          for code, label in plan_data["paid"])
    with open(os.path.join(target, "说明.txt"), "w", encoding="utf-8") as handle:
        handle.write(README_SOURCE.format(
            title=title, free_list=free_list, paid_list=paid_list,
            main_path=os.path.join(target, "主程序.py")))

    if with_doc:
        free_table = "\n".join("| %s | `主程序.py` 中的免费函数 | 否 | 否 |" % button
                               for _code, button in plan_data["free"])
        paid_table = "\n".join("| %s | `%s` | `src/func_%s.py` |"
                               % (label, code, code)
                               for code, label in plan_data["paid"])
        feature_tree = "\n".join("    func_%s.py" % code
                                for code, _label in plan_data["paid"])
        replacements = {
            "TITLE": title,
            "FREE": free_table,
            "PAID": paid_table,
            "FEATURE_TREE": feature_tree,
            "FEATURE_COUNT": str(len(plan_data["paid"])),
            "FEATURE_CODES": "、".join(code for code, _label in plan_data["paid"]),
            "PAID_LIST": "、".join("%s(%s)" % (label, code)
                                  for code, label in plan_data["paid"]),
            "PAID_PATHS": "、".join("`src/func_%s.py`" % code
                                   for code, _label in plan_data["paid"]),
            "FREE_LIST": "、".join(button for _code, button in plan_data["free"]),
        }
        with open(DOC_FILE, "r", encoding="utf-8") as handle:
            doc = handle.read()
        for key, value in replacements.items():
            doc = doc.replace("@@%s@@" % key, value)
        with open(os.path.join(target, "开发文档.md"), "w",
                  encoding="utf-8") as handle:
            handle.write(doc)
    return target

DOC_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "python_sample_doc.md")
