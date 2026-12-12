# -*- coding: utf-8 -*-
"""启动器（壳）：只当闸门。

GUI 版做的事，和命令行版一样，只有三件：
    1. 门口：没激活就出示身份码，让你"粘贴授权码 / 只体验免费功能 / 退出"；
    2. 组合根：造一个运行器（查授权 → 解密 → 执行），注入到 context.py；
    3. 把主程序跑起来：解密 main.bin，调用它的 main()（那才是真正的业务窗口）。

菜单、界面、流程全在主程序里 —— 壳不画菜单，也没有功能清单。
产品名、状态、门口窗口都在 授权核心.py 里，和 授权查看.pyw 共用。

    python 启动器.py            # 正常模式
    python 启动器.py --dev      # 开发模式：直接跑源码，全部功能放行
"""
import importlib
import importlib.util
import os
import sys
import tkinter as tk
from tkinter import messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
# 原则：这个程序只操作自己所在目录里的东西，绝不向上翻别人的文件夹。

if not os.path.isdir(os.path.join(HERE, "licensing")):
    print("这个程序目录里没有 licensing/，无法运行。")
    print("请用打包工具重新生成（打包时会自动把库复制进来）：%s" % HERE)
    raise SystemExit(1)
sys.path.insert(0, HERE)                                  # licensing + context + 授权核心
SRC_DIR = os.path.join(HERE, "src")
if os.path.isdir(SRC_DIR):
    sys.path.insert(0, SRC_DIR)                           # 辅助模块 / 免费功能
LIB_DIR = os.path.join(HERE, "lib")
if os.path.isdir(LIB_DIR):
    sys.path.insert(0, LIB_DIR)                           # 共享 UI

import 授权核心 as core  # noqa: E402
from licensing import featurekit  # noqa: E402
from licensing import token as tokenlib  # noqa: E402

CONFIG = core.CONFIG
PRODUCT = core.PRODUCT
TITLE = core.TITLE
MODULE_DIR = core.MODULE_DIR
DATA_DIR = core.DATA_DIR
DEVICE = core.DEVICE
PROGRAM_KEY_PATH = os.path.join(HERE, "程序密钥.bin")
MAIN_BIN_PATH = os.path.join(HERE, "main.bin")
MAIN_FILE = CONFIG.get("main", "主程序.py")
CONTEXT_FILE = CONFIG.get("context", "context.py")
SOURCE_DIR = CONFIG.get("source")
DEV_MODE = "--dev" in sys.argv[1:]

if DEV_MODE and SOURCE_DIR:
    # 开发模式优先用源码；源码可能在程序根目录，也可能在 src/ 里
    for path in (SOURCE_DIR, os.path.join(SOURCE_DIR, "src")):
        if os.path.isdir(path):
            sys.path.insert(0, path)

context = importlib.import_module(os.path.splitext(CONTEXT_FILE)[0])

_CACHE = {}


# --------------------------------------------------------------------------- #
# 加载
# --------------------------------------------------------------------------- #
def dev_module(filename):
    """开发模式：直接 import 源码文件（根目录或 src/ 下）。"""
    candidates = [os.path.join(SOURCE_DIR or "", filename),
                  os.path.join(SOURCE_DIR or "", "src", filename)]
    path = candidates[0]
    for item in candidates:
        if os.path.exists(item):
            path = item
            break
    if path in _CACHE:
        return _CACHE[path]
    if not os.path.exists(path):
        messagebox.showerror("开发模式", "找不到源码：\n%s" % path)
        raise SystemExit(1)
    spec = importlib.util.spec_from_file_location(
        "dev_" + os.path.splitext(filename)[0], path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    _CACHE[path] = module
    return module


def load_main():
    if "main" in _CACHE:
        return _CACHE["main"]
    with open(PROGRAM_KEY_PATH, "rb") as handle:
        key = handle.read()
    module = featurekit.load_module("main", key, MAIN_BIN_PATH)
    _CACHE["main"] = module
    return module


def load_feature(code):
    if code in _CACHE:
        return _CACHE[code]
    module = DEVICE.unlock(code, MODULE_DIR)
    _CACHE[code] = module
    return module


# --------------------------------------------------------------------------- #
# 运行器：注入给应用的那个函数
# --------------------------------------------------------------------------- #
def feature_runner(code, *args, **kwargs):
    """按功能代号执行收费功能；没授权就抛 context.FeatureUnavailable。"""
    if DEV_MODE:
        return dev_module("func_%s.py" % code).run(*args, **kwargs)

    if not DEVICE.has(code):
        status = DEVICE.status()
        if not status["ok"]:
            reason = "尚未激活"
        else:
            entitlement = status["entitlement"]
            state = entitlement.feature_status(code, now=status.get("now"))
            if state == "expired":
                reason = "功能已到期（%s）" % core.format_date(
                    entitlement.feature_expiry(code))
            elif state == "license_expired":
                reason = "整份授权已到期（%s）" % core.format_date(
                    entitlement.expires_at)
            else:
                reason = "这份授权里没有 %s" % code
        raise context.FeatureUnavailable(code, reason)
    return load_feature(code).run(*args, **kwargs)


def shell_status():
    """业务程序随时查询授权状态；每次调用都会重新校验。"""
    if DEV_MODE:
        return {"ok": True, "dev": True, "message": "开发模式", "entitlement": None}
    return DEVICE.status()


try:
    context.configure(feature_runner, shell_status, core.show_license_dialog)
except TypeError:
    # 兼容旧版生成的 context.py（只接受两个参数）
    context.configure(feature_runner, shell_status)  # ← 组合根注入：只注入这一次


# --------------------------------------------------------------------------- #
# 到期提醒
# --------------------------------------------------------------------------- #
def expiry_reminder(status):
    """有功能在 7 天内到期时，每次启动提醒一次（只算还没过期的功能）。"""
    if not status.get("ok"):
        return
    items = [item for item in status["entitlement"].upcoming(7)
             if item[0] != "core"]
    if not items:
        return
    lines = ["%s 还剩 %d 天（到期 %s）" % (name, days, core.format_date(expiry))
             for name, expiry, days in items]
    if len(items) == 1:
        message = "%s。\n到期后这个功能会停用，免费功能不受影响。" % lines[0]
    else:
        message = ("这些功能快到期：\n%s\n\n到期后这些功能会停用，免费功能不受影响。"
                   % "\n".join("  " + line for line in lines))
    root = tk.Tk()
    root.withdraw()
    messagebox.showwarning("授权即将到期", message, parent=root)
    root.destroy()


# --------------------------------------------------------------------------- #
# 启动主程序
# --------------------------------------------------------------------------- #
def run():
    if not DEV_MODE:
        core.refresh_identity_file()          # 让 授权/身份码.txt 始终是最新的
        status = DEVICE.status()
        if not status["ok"]:
            if not core.gate_window(status):
                return 1
        else:
            expiry_reminder(status)
    else:
        messagebox.showinfo("开发模式", "直接跑源码，全部功能放行（不检查授权）。")

    module = dev_module(MAIN_FILE) if DEV_MODE else load_main()
    entry = getattr(module, "main", None)
    if entry is None:
        messagebox.showerror("启动失败", "主程序里没有 def main()：%s" % MAIN_FILE)
        return 1
    entry()
    return 0


if __name__ == "__main__":
    sys.exit(run())
