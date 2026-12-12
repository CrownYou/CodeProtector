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

from runtime_paths import resource_dir

CONTEXT_SOURCE = '''# -*- coding: utf-8 -*-
"""Application-owned context: the shell injects a runner here once."""
import time

_runner = None
_status_provider = None
_license_dialog_provider = None


class FeatureUnavailable(Exception):
    """这个功能没授权（没买 / 过期 / 还没激活）。"""

    def __init__(self, code, reason):
        super().__init__("%s（%s）" % (reason, code))
        self.code = code
        self.reason = reason


def configure(runner, status_provider=None, license_dialog_provider=None):
    """由启动器在跑主程序之前调用一次。"""
    global _runner, _status_provider, _license_dialog_provider
    _runner = runner
    _status_provider = status_provider
    _license_dialog_provider = license_dialog_provider


def reset():
    """测试用：清掉注入的运行器和状态接口。"""
    global _runner, _status_provider, _license_dialog_provider
    _runner = None
    _status_provider = None
    _license_dialog_provider = None


def run_feature(code, *args, **kwargs):
    if _runner is None:
        raise RuntimeError("程序没有通过启动器运行：context 还没有注入运行器。")
    return _runner(code, *args, **kwargs)


# -- 业务程序可随时调用的授权状态接口 ------------------------------------ #
def license_status():
    """返回壳实时计算的授权状态；每次调用都会重新校验。"""
    if _status_provider is None:
        raise RuntimeError("程序没有通过启动器运行：授权状态接口不可用。")
    return _status_provider()


def is_activated(feature=None):
    """整份授权有效，或指定功能当前仍可用。"""
    status = license_status()
    if status.get("dev"):
        return True
    if not status.get("ok"):
        return False
    if not feature:
        return True
    entitlement = status.get("entitlement")
    return bool(entitlement and entitlement.has(
        feature, now=status.get("now")))


def remaining_seconds(feature=None):
    """剩余秒数；开发模式返回 None，未激活/已到期返回 0。"""
    status = license_status()
    if status.get("dev"):
        return None
    if not status.get("ok"):
        return 0
    entitlement = status.get("entitlement")
    if entitlement is None:
        return 0
    expiry = entitlement.feature_expiry(feature) if feature else entitlement.expires_at
    if expiry is None:
        return 0
    return max(0, int(expiry - status.get("now", time.time())))


def remaining_text(feature=None):
    """给界面显示的剩余时间文字。"""
    seconds = remaining_seconds(feature)
    if seconds is None:
        return "开发模式（不限时）"
    if seconds <= 0:
        return "授权已到期"
    days = max(1, (seconds + 86399) // 86400)
    return "剩余 %d 天" % days


def clock_warning():
    """只返回回拨警告文字；没有异常时返回空字符串。"""
    return str(license_status().get("clock_warning") or "")


def rollback_strikes():
    """累计异常回拨次数。"""
    return int(license_status().get("rollback_strikes", 0) or 0)


def is_revoked():
    """是否已经因第三次异常回拨被封禁。"""
    return bool(license_status().get("revoked"))


def show_license_dialog(parent=None):
    """在业务程序里打开授权状态/续期窗口，不另开授权查看器。"""
    if _license_dialog_provider is None:
        raise RuntimeError("程序没有通过启动器运行：授权窗口接口不可用。")
    return _license_dialog_provider(parent)
'''

MAIN_SOURCE = '''# -*- coding: utf-8 -*-
"""{title}：业务程序（示例，由一机一码授权工具生成）。"""
import os
import sys

import tkinter as tk
from tkinter import messagebox

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_HERE, "src")
_LIB = os.path.join(_HERE, "lib")
for _path in (_SRC, _LIB):
    if os.path.isdir(_path) and _path not in sys.path:
        sys.path.insert(0, _path)

from context import FeatureUnavailable, run_feature, show_license_dialog


{free_functions}

{paid_functions}

def open_license(parent):
    try:
        show_license_dialog(parent)
    except Exception as error:
        messagebox.showwarning("授权状态", str(error))


def main():
    root = tk.Tk()
    root.title("{title}")
    root.minsize(360, 0)
    root.resizable(True, True)

    tk.Label(root, text="{title}", font=("Microsoft YaHei", 16, "bold")).pack(
        pady=(14, 8))
    tk.Button(root, text="授权状态", width=10,
              command=lambda: open_license(root)).pack(pady=(0, 4))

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

FREE_SOURCE = '''# -*- coding: utf-8 -*-
"""{title} 免费功能：{button}。"""

from UI import show_free_message


def run():
    show_free_message("{title}", "{button}：免费功能执行成功")
'''

PAID_FUNCTION = '''def paid_{code}():
    try:
        return run_feature("{code}")
    except FeatureUnavailable as error:
        messagebox.showwarning("该功能未授权", str(error))
'''

UI_SOURCE = '''# -*- coding: utf-8 -*-
"""免费功能和收费功能共用的界面渲染。"""

import threading
import tkinter as tk
from tkinter import messagebox

from context import license_status, remaining_seconds, remaining_text


def show_free_message(title, message):
    messagebox.showinfo(title, message)


def show_paid_window(title, code):
    try:
        window = tk.Toplevel()
    except Exception as error:
        messagebox.showwarning(title, "无法打开功能窗口：%s" % error)
        return False

    window.title(title + " - 已激活")
    window.geometry("460x240")
    window.minsize(360, 180)
    window.resizable(True, True)
    tk.Label(window, text=title, font=("Microsoft YaHei", 14, "bold")).pack(
        pady=(22, 8))
    tk.Label(window, text="运行成功", fg="#333").pack(pady=(0, 10))
    time_label = tk.Label(window, text="正在检查授权…", fg="#0a5a0a")
    time_label.pack()
    warning_label = tk.Label(window, text="", fg="#b00000",
                             wraplength=420, justify="left")
    warning_label.pack(pady=(6, 0))

    stop = threading.Event()

    def close_window():
        stop.set()
        if window.winfo_exists():
            window.destroy()

    def apply_status(status):
        if not window.winfo_exists():
            stop.set()
            return
        if not status.get("ok") and not status.get("dev"):
            stop.set()
            window.destroy()
            messagebox.showwarning("授权已到期", "该功能的授权已失效，窗口已关闭。")
            return
        seconds = remaining_seconds(code)
        if seconds is not None and seconds <= 0:
            stop.set()
            window.destroy()
            messagebox.showwarning("授权已到期", "该功能的授权已到期，窗口已关闭。")
            return
        time_label.configure(text=remaining_text(code))
        warning_label.configure(text=status.get("clock_warning") or "")

    def poll():
        while not stop.wait(1.0):
            try:
                status = license_status()
            except Exception:
                status = dict(ok=False, message="授权检查失败")
            try:
                window.after(0, apply_status, status)
            except tk.TclError:
                break

    window.protocol("WM_DELETE_WINDOW", close_window)
    try:
        apply_status(license_status())
    except Exception:
        close_window()
        return False
    threading.Thread(target=poll, name="license-watch-" + code,
                     daemon=True).start()
    return True
'''

FEATURE_SOURCE = '''# -*- coding: utf-8 -*-
"""示例收费功能：{title}。"""

FEATURE_TITLE = {title_literal}
FEATURE_DESCRIPTION = {description_literal}

from UI import show_paid_window


def run(*_args, **_kwargs):
    return show_paid_window("{title}", "{code}")
'''

README_SOURCE = """{title}（示例程序，由一机一码授权工具生成）

免费功能（不需要授权）：
{free_list}

收费功能（需要授权，激活后才能用）：
{paid_list}

下一步：
  1. 打开 一机一码授权工具.py，切到「① 加壳」；
  2. 主程序选：{main_path}
  3. 产品名称可以填「{title}」或你自己的名字，点「开始加壳」；
  4. 运行生成的启动器，复制身份码，去「② 发证」签发授权码；
  5. 把授权码粘回启动器激活，收费按钮就能用了。

改代码：
  - 主程序在根目录；免费功能直接写在 主程序.py 里；
  - 收费功能是 src/func_<代号>.py，代号就是授权里的功能名，别随便改；
  - 功能文件顶部的 FEATURE_TITLE / FEATURE_DESCRIPTION 会变成客户看到的中文名和说明；
  - 想加收费功能：新建 src/func_<代号>.py，再在 主程序.py 里 run_feature("<代号>")。

业务程序接口（由壳的 context.py 提供，随时可调用）：
  from context import (clock_warning, is_activated, is_revoked,
                     remaining_seconds, remaining_text, rollback_strikes,
                     license_status, show_license_dialog)
  is_activated("export")       # 整份授权有效且 export 未到期
  remaining_seconds("export")  # 剩余秒数；0 表示已到期
  remaining_text("export")     # 适合直接显示的中文文字
  clock_warning()              # 只返回回拨警告，正常时为空
  rollback_strikes()           # 累计异常回拨次数
  is_revoked()                 # 第三次异常后为 True
  license_status()             # 完整状态字典，每次调用都会重新校验
  show_license_dialog(root)    # 在当前业务程序里打开授权状态/续期窗口
                               # Tk 传窗口，PyQt/PySide 传 QWidget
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
    lib = os.path.join(target, "lib")
    os.makedirs(src, exist_ok=True)
    os.makedirs(lib, exist_ok=True)
    with open(os.path.join(lib, "UI.py"), "w", encoding="utf-8") as handle:
        handle.write(UI_SOURCE)

    free_items = list(enumerate(plan_data["free"], start=1))
    free_functions = "\n".join(
        "from free_%d import run as free_%d" % (index, index)
        for index, _button in free_items)
    paid_functions = "\n".join(
        PAID_FUNCTION.format(code=code) for code, _label in plan_data["paid"])
    buttons = []
    for index, button in free_items:
        buttons.append('    tk.Button(body, text="%s", width=24,'
                       ' command=free_%d).pack(pady=3)' % (button, index))
    for code, label in plan_data["paid"]:
        buttons.append('    tk.Button(body, text="%s（收费）", width=24,'
                       ' command=paid_%s).pack(pady=3)' % (label, code))

    for index, button in free_items:
        with open(os.path.join(src, "free_%d.py" % index), "w",
                  encoding="utf-8") as handle:
            handle.write(FREE_SOURCE.format(title=title, button=button))

    with open(os.path.join(target, "context.py"), "w", encoding="utf-8") as handle:
        handle.write(CONTEXT_SOURCE)
    with open(os.path.join(target, "主程序.py"), "w", encoding="utf-8") as handle:
        handle.write(MAIN_SOURCE.format(
            title=title, free_functions=free_functions,
            paid_functions=paid_functions, buttons="\n".join(buttons)))

    for code, label in plan_data["paid"]:
        with open(os.path.join(src, "func_%s.py" % code), "w",
                  encoding="utf-8") as handle:
            handle.write(FEATURE_SOURCE.format(
                title=label, code=code,
                title_literal=repr(label),
                description_literal=repr("运行「%s」示例功能" % label)))

    free_list = "\n".join("  - %s" % button for _code, button in plan_data["free"])
    paid_list = "\n".join("  - %s（代号 %s）" % (label, code)
                          for code, label in plan_data["paid"])
    with open(os.path.join(target, "说明.txt"), "w", encoding="utf-8") as handle:
        handle.write(README_SOURCE.format(
            title=title, free_list=free_list, paid_list=paid_list,
            main_path=os.path.join(target, "主程序.py")))

    if with_doc:
        free_table = "\n".join("| %s | `src/free_%d.py` | 否 | 否 |"
                               % (button, index)
                               for index, button in free_items)
        paid_table = "\n".join("| %s | `%s` | `src/func_%s.py` |"
                               % (label, code, code)
                               for code, label in plan_data["paid"])
        feature_tree = "\n".join("    func_%s.py" % code
                                for code, _label in plan_data["paid"])
        free_tree = "\n".join("    free_%d.py" % index
                              for index, _button in free_items)
        replacements = {
            "TITLE": title,
            "FREE": free_table,
            "PAID": paid_table,
            "FEATURE_TREE": feature_tree,
            "FREE_TREE": free_tree,
            "UI_PATH": "lib/UI.py",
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

DOC_FILE = os.path.join(resource_dir(), "模块", "python_sample_doc.md")
