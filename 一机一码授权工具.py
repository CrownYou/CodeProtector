# -*- coding: utf-8 -*-
"""一机一码授权工具（GUI）：加壳 + 发证。

    python 一机一码授权工具.py

两个页签：
    ① 加壳：选主程序 → 扫描收费功能 → 可手动增删 → 选私钥 → 生成构建目录
    ② 发证：选产品 → 选功能/类型/天数 → 粘身份码 → 选私钥 → 出授权码

所有"要选文件/目录"的输入框都支持三种方式：
    直接拖文件进来 / 直接输入路径 / 点「浏览…」
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import time
import traceback

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk

try:                                     # 拖拽支持（没装就退化成手输 + 浏览）
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:                        # pragma: no cover
    DND_FILES = None
    TkinterDnD = None

_HERE = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, "frozen", False):
    TOOL_DIR = os.path.dirname(os.path.abspath(sys.executable))
    RESOURCE_ROOT = os.path.abspath(getattr(sys, "_MEIPASS", TOOL_DIR))
else:
    TOOL_DIR = _HERE
    RESOURCE_ROOT = _HERE
ICON_PATH = os.path.join(RESOURCE_ROOT, "模块", "授权工具.ico")
ICON_PNG = os.path.join(RESOURCE_ROOT, "模块", "授权工具.png")


def set_app_user_model_id():
    """让 Windows 任务栏把本程序当成独立应用，而不是 python/Tk。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "CodeProtector.OneCodeLicense.Tool")
    except Exception:
        pass


def apply_window_icon(window):
    """把白金密钥图标应用到窗口；Toplevel 也会继承默认图标。"""
    if not os.path.isfile(ICON_PATH):
        return
    try:
        window.iconbitmap(ICON_PATH)
    except tk.TclError:
        pass
    try:
        window.iconbitmap(default=ICON_PATH)
    except tk.TclError:
        pass
    # 任务栏/Alt-Tab 对 iconphoto 更友好；保留引用，避免被 Tk 回收。
    if os.path.isfile(ICON_PNG):
        try:
            photo = tk.PhotoImage(file=ICON_PNG)
            window.iconphoto(False, photo)
            window.iconphoto(True, photo)
            window._icon_photo = photo
        except tk.TclError:
            pass


# 统一拦截所有 Toplevel（包括 simpledialog 内部创建的窗口），
# 避免某个弹窗漏掉左上角图标。
_BaseToplevel = tk.Toplevel


class _IconToplevel(_BaseToplevel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_window_icon(self)
        self.after(80, lambda: apply_window_icon(self))


tk.Toplevel = _IconToplevel



# 窗口置顶时，原生 messagebox / 文件对话框会跑到主窗口后面。
# 统一在弹窗前临时取消置顶，关闭后再恢复，避免弹窗被挡住。
_ACTIVE_APP = None
_DIALOG_GUARDS_READY = False
_DIALOG_DEPTH = 0


def _guarded_dialog(func):
    def wrapper(*args, **kwargs):
        global _DIALOG_DEPTH
        app = _ACTIVE_APP
        topmost = getattr(app, "topmost_var", None)
        if app is None or topmost is None or not topmost.get():
            return func(*args, **kwargs)
        outer = _DIALOG_DEPTH == 0
        if outer:
            try:
                app.attributes("-topmost", False)
                app.update_idletasks()
            except tk.TclError:
                pass
        _DIALOG_DEPTH += 1
        try:
            return func(*args, **kwargs)
        finally:
            _DIALOG_DEPTH -= 1
            if outer:
                try:
                    app.attributes("-topmost", True)
                    app.lift()
                except tk.TclError:
                    pass
    return wrapper


def _install_dialog_guards():
    global _DIALOG_GUARDS_READY
    if _DIALOG_GUARDS_READY:
        return
    _DIALOG_GUARDS_READY = True
    public = {
        messagebox: ("showinfo", "showwarning", "showerror",
                     "askquestion", "askokcancel", "askyesno",
                     "askretrycancel", "askyesnocancel"),
        filedialog: ("askopenfilename", "askopenfilenames",
                     "asksaveasfilename", "askdirectory"),
        simpledialog: ("askstring", "askinteger", "askfloat"),
    }
    for module, names in public.items():
        for name in names:
            original = getattr(module, name)
            setattr(module, name, _guarded_dialog(original))


_install_dialog_guards()
MODULE_DIR = os.path.join(RESOURCE_ROOT, "模块")
SANDBOX_DIR = TOOL_DIR
PROJECT_ROOT = TOOL_DIR
sys.path.insert(0, PROJECT_ROOT)      # 项目根目录
sys.path.insert(0, MODULE_DIR)        # 模块/licensing + 打包/发证/密钥

import 产品登记  # noqa: E402
import 记录  # noqa: E402
import 示例  # noqa: E402
import 密钥  # noqa: E402
import 发证  # noqa: E402
import 打包  # noqa: E402
import 功能元数据  # noqa: E402
import csharp_pack  # noqa: E402
import alias_ui  # noqa: E402
import key_password_ui  # noqa: E402
from busy import BusyIndicator  # noqa: E402
from csharp_tab import CSharpPackTab, SettingsTab  # noqa: E402
from generator_tabs import PythonSampleTab, CSharpSampleTab  # noqa: E402
from licensing import Issuer  # noqa: E402


def enable_dpi_awareness():
    """Windows 高 DPI 下让窗口坐标和实际像素一致，避免界面被截断。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


enable_dpi_awareness()


class TextWriter(object):
    """把 print 的输出接到 GUI 日志框。"""

    def __init__(self, widget):
        self.widget = widget

    def write(self, text):
        self.widget.configure(state="normal")
        self.widget.insert("end", text)
        self.widget.see("end")
        self.widget.configure(state="disabled")

    def flush(self):
        pass


class PathEntry(ttk.Frame):
    """路径输入框：可手输、可点浏览、可把文件/文件夹拖进来。"""

    def __init__(self, master, variable, kind="file", filetypes=None, title="选择文件"):
        super().__init__(master)
        self.variable = variable
        self.kind = kind
        self.filetypes = filetypes or [("所有文件", "*.*")]
        self.title = title
        self.entry = ttk.Entry(self, textvariable=variable)
        self.entry.pack(side="left", fill="x", expand=True)
        ttk.Button(self, text="浏览…", command=self.browse, width=8).pack(
            side="left", padx=(6, 0))
        if DND_FILES is not None:
            try:
                self.entry.drop_target_register(DND_FILES)
                self.entry.dnd_bind("<<Drop>>", self.on_drop)
            except Exception:
                pass

    def browse(self):
        if self.kind == "dir":
            path = filedialog.askdirectory(title=self.title)
        else:
            path = filedialog.askopenfilename(title=self.title,
                                              filetypes=self.filetypes)
        if path:
            self.variable.set(path)

    def on_drop(self, event):
        try:
            paths = self.entry.tk.splitlist(event.data)
        except Exception:
            paths = [event.data]
        if not paths:
            return None
        path = paths[0]
        if self.kind == "dir" and not os.path.isdir(path):
            messagebox.showwarning("拖错了", "这里需要一个文件夹，不是文件。", parent=self)
            return None
        if self.kind == "file" and not os.path.isfile(path):
            messagebox.showwarning("拖错了", "这里需要一个文件。", parent=self)
            return None
        self.variable.set(path)
        return getattr(event, "action", None)


class PackTab(ttk.Frame):
    """① 加壳页。"""

    def __init__(self, master):
        super().__init__(master, padding=12)
        self.features = []
        self.candidates = []
        self.aliases = {}
        self.feature_info = {}
        self.feature_count_var = tk.StringVar(value="已选择功能：0 个")
        self.main_var = tk.StringVar()
        self.name_var = tk.StringVar()
        self.id_var = tk.StringVar(value="（填名称后自动生成）")
        self.contact_var = tk.StringVar()
        self.key_var = tk.StringVar()
        self.key_password_var = tk.StringVar()
        self.build_var = tk.StringVar()
        self.key_hint = tk.StringVar(value=self.KEY_HINT_BASE)
        self._auto_build = True          # 输出目录是不是"跟着名称自动填的"
        self._setting_build = False
        self.name_var.trace_add("write", self._update_id)
        self._build_ui()
        self.main_var.trace_add("write", self._on_main_changed)
        self.key_var.trace_add("write", self._update_key_hint)
        self.key_var.trace_add("write", self._on_key_changed)
        self.build_var.trace_add("write", self._on_build_changed)

    def _set_build(self, value):
        self._setting_build = True
        try:
            self.build_var.set(value)
        finally:
            self._setting_build = False
        self._auto_build = True

    def _on_build_changed(self, *_args):
        if self._setting_build:
            return
        self._auto_build = False      # 用户自己改过，就不再覆盖

    def _on_main_changed(self, *_args):
        """换了主程序：把界面里其它内容清空，避免拿着上一个程序的信息加壳。"""
        if getattr(self, "_clearing", False):
            return
        self._clearing = True
        try:
            main = self.main_var.get().strip()
            default_name = ""
            if main:
                default_name = os.path.basename(os.path.dirname(main)) or \
                    os.path.splitext(os.path.basename(main))[0]
            self.name_var.set(default_name)
            self.key_var.set("")
            self.key_password_var.set("")
            self.contact_var.set("")
            self._set_build("")
            self.features = []
            self.candidates = []
            self.aliases = {}
            self.feature_info = {}
            self.feature_count_var.set("已选择功能：0 个")
            self.tree.delete(*self.tree.get_children())
            self.cand_list.delete("0", "end")
            self.log_text.configure(state="normal")
            self.log_text.delete("1.0", "end")
            self.log_text.configure(state="disabled")
        finally:
            self._clearing = False

    KEY_HINT_BASE = ("私钥会派生出功能密钥来加密收费功能，并给授权码签名；"
                     "公钥由它自动推导，写进启动器验签。")

    def _update_key_hint(self, *_args):
        path = self.key_var.get().strip()
        if path:
            lock = ("私钥已加密" if 密钥.is_private_key_encrypted(path)
                    else "私钥未加密，建议在设置页设置密码")
            self.key_hint.set(
                "当前密钥：%s（%s；私钥加密收费功能并签名授权码；公钥自动推导，"
                "内置到启动器验签）" % (os.path.basename(path), lock))
        else:
            self.key_hint.set(self.KEY_HINT_BASE)

    def _on_key_changed(self, *_args):
        """私钥路径变了，密码框同步清空；开启记住密码时自动带出。"""
        path = self.key_var.get().strip()
        self.key_password_var.set(密钥.known_password(path) if path else "")

    def _update_id(self, *_args):
        name = self.name_var.get().strip()
        self.id_var.set(打包.product_id(name) if name else "（填名称后自动生成）")
        self.contact_var.set(
            产品登记.contact_of(打包.product_id(name)) if name else "")
        main = self.main_var.get().strip()
        if main and name and (not self.build_var.get().strip() or self._auto_build):
            self._set_build(打包.default_build(main, name))
        if name and getattr(self, "features", None):
            product = 打包.product_id(name)
            self.aliases = alias_ui.load_aliases(
                product, [code for code, _filename in self.features])
            self.refresh()

    # -- 界面 -------------------------------------------------------------- #
    def _build_ui(self):
        row = ttk.Frame(self)
        row.pack(fill="x")
        ttk.Label(row, text="主程序：").pack(side="left")
        self.main_picker = PathEntry(row, self.main_var, kind="file",
                                     filetypes=[("Python 文件", "*.py")],
                                     title="选择主程序")
        self.main_picker.pack(side="left", fill="x", expand=True, padx=(6, 0))

        self.scan_button = None  # 在功能表格右侧的按钮组里创建

        box = ttk.LabelFrame(self, text="收费功能（代号 / 显示名 / 文件）", padding=8)
        box.pack(fill="both", expand=False)
        self.tree = ttk.Treeview(box, columns=("code", "alias", "file"),
                                 show="headings", height=4)
        self.tree.heading("code", text="代号")
        self.tree.heading("alias", text="显示名")
        self.tree.heading("file", text="文件")
        self.tree.column("code", width=130)
        self.tree.column("alias", width=170)
        self.tree.column("file", width=280)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        scroll.pack(side="left", fill="y")
        self.tree.configure(yscrollcommand=scroll.set)
        actions = ttk.Frame(box)
        actions.pack(side="left", fill="y", padx=(8, 0))
        ttk.Label(actions, textvariable=self.feature_count_var,
                  foreground="#555").pack(fill="x", pady=(0, 6))
        self.scan_button = ttk.Button(
            actions, text="扫描收费功能", command=self.scan)
        self.scan_button.pack(fill="x", pady=(0, 4))
        ttk.Button(actions, text="别名管理",
                   command=self.manage_aliases).pack(fill="x", pady=(0, 4))
        ttk.Button(actions, text="删除选中",
                   command=self.remove_selected).pack(fill="x")

        box2 = ttk.LabelFrame(self, text="未识别的 .py（可登记；不在这里也能手动选文件）",
                              padding=8)
        box2.pack(fill="both", expand=False, pady=(8, 0))
        self.cand_list = tk.Listbox(box2, height=2)
        self.cand_list.pack(side="left", fill="both", expand=True)
        ttk.Button(box2, text="登记为收费功能", command=self.add_feature).pack(
            side="left", fill="y", padx=(8, 0))
        ttk.Button(box2, text="手动添加…", command=self.add_manual).pack(
            side="left", fill="y", padx=(8, 0))

        form = ttk.Frame(self)
        form.pack(fill="x", pady=(8, 0))
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="产品名称：").grid(row=0, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.name_var).grid(
            row=0, column=1, columnspan=2, sticky="ew", padx=6, pady=2)
        ttk.Label(form,
                  text="会显示在客户的激活窗口里（中文也行）；标识由名称哈希自动生成，不用填。",
                  foreground="#666").grid(row=1, column=0, columnspan=3,
                                          sticky="w", padx=6)
        ttk.Label(form, text="产品标识：").grid(row=2, column=0, sticky="w")
        ttk.Label(form, textvariable=self.id_var, foreground="#666").grid(
            row=2, column=1, columnspan=2, sticky="w", padx=6)
        ttk.Label(form, text="私钥文件：").grid(row=3, column=0, sticky="w")
        self.key_picker = PathEntry(form, self.key_var, kind="file",
                                    filetypes=[("私钥 pem", "*_private.pem"),
                                               ("所有文件", "*.*")],
                                    title="选择私钥文件")
        self.key_picker.grid(row=3, column=1, sticky="ew", padx=6, pady=2)
        ttk.Button(form, text="生成新密钥", command=self.generate_keys).grid(
            row=3, column=2, padx=(6, 0))
        ttk.Label(form, text="私钥密码：").grid(row=4, column=0, sticky="w")
        key_password_ui.PasswordEntry(
            form, self.key_password_var, 24).grid(
            row=4, column=1, columnspan=2, sticky="ew", padx=6, pady=2)
        ttk.Label(form, textvariable=self.key_hint, foreground="#666").grid(
            row=5, column=0, columnspan=3, sticky="w", padx=6)
        ttk.Label(form, text="输出目录：").grid(row=6, column=0, sticky="w")
        self.build_picker = PathEntry(form, self.build_var, kind="dir",
                                      title="选择构建目录")
        self.build_picker.grid(row=6, column=1, columnspan=2, sticky="ew",
                               padx=6, pady=2)
        ttk.Label(form, text="客户联系您的方法：").grid(
            row=7, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.contact_var).grid(
            row=7, column=1, columnspan=2, sticky="ew", padx=6, pady=2)
        ttk.Label(form,
                  text="与产品名称绑定；下次同一产品加壳会自动显示，并显示在客户启动器/授权查看器里。",
                  foreground="#666").grid(row=8, column=0, columnspan=3,
                                          sticky="w", padx=6)

        self.build_button = ttk.Button(
            self, text="开始加壳", command=self.do_build)
        self.build_button.pack(anchor="w", pady=8)

        logbox = ttk.LabelFrame(self, text="日志", padding=6)
        logbox.pack(fill="both", expand=True)
        self.busy_var = tk.StringVar()
        ttk.Label(logbox, textvariable=self.busy_var,
                  foreground="#0a5a0a").pack(anchor="w")
        self.log_text = tk.Text(logbox, height=4, state="disabled")
        self.log_text.pack(fill="both", expand=True)
        self.busy = BusyIndicator(
            self, self.busy_var, (self.scan_button, self.build_button))

    # -- 小工具 ------------------------------------------------------------ #
    def log(self, text):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text.rstrip() + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def refresh(self):
        self.feature_count_var.set(
            "已选择功能：%d 个" % len(self.features))
        self.tree.delete(*self.tree.get_children())
        for code, filename in self.features:
            info = self.feature_info.get(code) or {}
            self.tree.insert("", "end", values=(
                code, info.get("name", "") or self.aliases.get(code, ""), filename))
        self.cand_list.delete(0, "end")
        for filename in self.candidates:
            self.cand_list.insert("end", filename)
        if self.main_var.get().strip() and self.name_var.get().strip():
            if not self.build_var.get().strip():
                self.build_var.set(打包.default_build(self.main_var.get().strip(),
                                                      self.name_var.get().strip()))

    # -- 扫描 / 编辑 ------------------------------------------------------- #
    def scan(self):
        main = self.main_var.get().strip()
        if not main or not os.path.exists(main):
            messagebox.showwarning("先选主程序", "请先选择 主程序.py（可以拖进来）")
            return
        if not self.name_var.get().strip():
            self.name_var.set(
                os.path.basename(os.path.dirname(main)) or
                os.path.splitext(os.path.basename(main))[0])
        try:
            features, candidates, problems = 打包.scan(os.path.dirname(main), main)
        except Exception as error:
            messagebox.showerror("扫描失败", str(error))
            return
        self.features = list(features)
        self.candidates = list(candidates)
        program_dir = os.path.dirname(main)
        self.feature_info = {}
        for code, filename in self.features:
            path = 打包.source_file(program_dir, filename)
            if path:
                item = 功能元数据.python_metadata(path)
                if item:
                    self.feature_info[code] = item
        product = 打包.product_id(self.name_var.get().strip())
        self.aliases = alias_ui.load_aliases(
            product, [code for code, _filename in features])
        self.refresh()
        self.log("扫描完成：%d 个收费功能，%d 个未识别文件"
                 % (len(features), len(candidates)))
        if self.feature_info:
            self.log("从源码读取到 %d 个功能名称" % len(self.feature_info))
        for problem in problems:
            self.log("  ✗ %s" % problem)

    def manage_aliases(self):
        if not self.features:
            messagebox.showinfo("先扫描", "先扫描收费功能，再来设置别名。")
            return
        rows = [(code, filename) for code, filename in self.features]
        product_name = self.name_var.get().strip() or "（未填）"
        note = ("别名按产品名称保存。当前产品：%s。\n"
                "源码里已有名称时以源码为准；这里会先填入源码名称。"
                % product_name)
        initial_aliases = dict(self.aliases)
        for code, info in self.feature_info.items():
            if info.get("name"):
                initial_aliases[code] = info["name"]
        result = alias_ui.ask(self, rows, initial_aliases, "别名管理", note)
        if result is None:
            return
        self.aliases = result
        self.refresh()
        product = 打包.product_id(self.name_var.get().strip())
        alias_ui.save_aliases(
            product, self.name_var.get().strip(),
            [code for code, _filename in self.features], self.aliases)
        self.log("功能别名已更新：%s" % "、".join(
            "%s=%s" % (code, alias) for code, alias in self.aliases.items()))

    def add_feature(self):
        selection = self.cand_list.curselection()
        if not selection:
            messagebox.showinfo("未选择", "先在下面列表里选一个文件。")
            return
        filename = self.candidates[selection[0]]
        program_dir = os.path.dirname(self.main_var.get().strip())
        default = 打包.code_from_filename(filename)
        code = simpledialog.askstring(
            "登记收费功能",
            "文件：%s\n\n功能代号（业务里 run_feature 用的名字）：" % filename,
            initialvalue=default, parent=self)
        if not code:
            return
        problem = 打包.check_code(code) or 打包.check_entry(program_dir, filename)
        if problem:
            messagebox.showerror("不行", problem)
            return
        if any(existing == code for existing, _file in self.features):
            messagebox.showerror("不行", "代号 %r 已经用过了。" % code)
            return
        self.features.append((code, filename))
        self.candidates.remove(filename)
        self.refresh()
        self.log("登记：%s ← %s" % (code, filename))

    def add_manual(self):
        """扫描不到的文件（比如放在别的子目录）也能手动加进来。"""
        main = self.main_var.get().strip()
        if not main or not os.path.exists(main):
            messagebox.showwarning("先选主程序", "请先选择 主程序.py。")
            return
        program_dir = os.path.dirname(os.path.abspath(main))
        path = filedialog.askopenfilename(
            title="选择收费功能文件", parent=self,
            filetypes=[("Python 文件", "*.py"), ("所有文件", "*.*")])
        if not path:
            return
        relative = os.path.relpath(path, program_dir)
        if relative.startswith(".."):
            messagebox.showerror("不在程序目录里",
                                 "请选程序目录或 src/ 下的 .py 文件。")
            return
        default = 打包.code_from_filename(path)
        code = simpledialog.askstring(
            "手动添加收费功能",
            "文件：%s\n\n功能代号（业务里 run_feature 用的名字）：" % relative,
            initialvalue=default, parent=self)
        if not code:
            return
        problem = 打包.check_code(code) or 打包.check_entry(program_dir, relative)
        if problem:
            messagebox.showerror("不行", problem)
            return
        if any(existing == code for existing, _file in self.features):
            messagebox.showerror("不行", "代号 %r 已经用过了。" % code)
            return
        self.features.append((code, relative))
        self.refresh()
        self.log("手动添加：%s ← %s" % (code, relative))

    def remove_selected(self):
        selection = self.tree.selection()
        if not selection:
            return
        for item in selection:
            values = self.tree.item(item, "values")
            if len(values) < 2:
                continue
            code, filename = values[0], values[-1]
            self.features = [pair for pair in self.features
                             if not (pair[0] == code and pair[1] == filename)]
            self.candidates.append(filename)
        self.candidates.sort()
        self.refresh()

    # -- 密钥 -------------------------------------------------------------- #
    def generate_keys(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("先填名称", "生成密钥前先填产品名称。")
            return
        product = 打包.product_id(name)
        bound = 密钥.bound_public(product)
        existing = os.path.exists(密钥.private_path(name))
        if bound or existing:
            lines = ["产品「%s」已经有密钥材料：" % name]
            if existing:
                lines.append("  私钥：%s" % 密钥.private_path(name))
            if bound:
                lines.append("  公钥绑定：%s" % bound)
            lines.extend([
                "",
                "重新生成会：",
                "  - 备份旧密钥并生成新密钥；",
                "  - 覆盖这个产品的公钥绑定；",
                "  - 旧授权码将无法用新私钥续签。",
                "",
                "确认继续生成新密钥？",
            ])
            if not messagebox.askyesno("确认重新生成密钥",
                                       "\n".join(lines), parent=self):
                return
        try:
            password = key_password_ui.ask_new_password(self)
            if password is None:
                return
            if bound or existing:
                private_path, backup = 密钥.regenerate_keys(
                    name, password=password)
            else:
                private_path, backup = 密钥.create_keys(
                    name, password=password), ""
        except ValueError as error:
            messagebox.showerror("不能生成", str(error))
            return
        issuer, _resolved, _status, _detail = 密钥.load_issuer(
            product, private_path, password=password, allow_mismatch=True)
        self.key_var.set(private_path)
        self.key_password_var.set(password)
        密钥.bind_public(product, 密钥.remember_public(name, issuer))
        self.log("已自动绑定公钥（%s）" % name)
        if backup:
            self.log("旧密钥已备份：%s" % backup)
        messagebox.showinfo(
            "已生成",
            "私钥：\n%s\n\n请立刻备份，丢了就无法再签发授权。%s"
            % (private_path, ("\n\n旧密钥备份：\n%s" % backup) if backup else ""))
        self.refresh()

    # -- 加壳 -------------------------------------------------------------- #
    def do_build(self):
        main = self.main_var.get().strip()
        name = self.name_var.get().strip()
        key_path = self.key_var.get().strip()
        if not main or not os.path.exists(main):
            messagebox.showwarning("缺主程序", "请先选择 主程序.py")
            return
        if not name:
            messagebox.showwarning("缺产品名称", "请填产品名称，例如：我的软件")
            return
        product = 打包.product_id(name)
        if not key_path:
            messagebox.showwarning("缺私钥", "请选择私钥文件，或点「生成新密钥」")
            return
        try:
            issuer, resolved, status, detail = 密钥.load_issuer(
                product, key_path, password=self.key_password_var.get(),
                allow_mismatch=True)
        except ValueError as error:
            messagebox.showerror("私钥有问题", str(error))
            return
        if status in ("mismatch", "missing"):
            if not messagebox.askyesno(
                    "换绑公钥",
                    "这把私钥和当前绑定的公钥不是同一套。\n\n"
                    "换绑后，旧公钥签发的授权码将无法用新启动器验证；\n"
                    "旧客户需要用新私钥重新签发授权码。\n\n"
                    "确认用这把私钥换绑并继续？",
                    parent=self):
                return
            密钥.bind_public(product, 密钥.remember_public(name, issuer))
            self.log("已换绑公钥：%s" % name)
        elif status in ("unbound", "missing"):
            密钥.bind_public(product, 密钥.remember_public(name, issuer))
            self.log("已自动绑定公钥")
        target = self.build_var.get().strip() or 打包.default_build(main, name)
        self.log("开始加壳…")
        self.busy.start(
            "正在加壳",
            lambda: self._build_work(main, name, target, issuer, resolved,
                                     dict(self.aliases),
                                     self.contact_var.get().strip()),
            lambda result: self._build_done(result, target),
            self._build_error)

    def _build_work(self, main, name, target, issuer, resolved, aliases,
                    contact):
        """后台线程：构建并收集 stdout，避免阻塞 Tk 主线程。"""
        buffer = io.StringIO()
        try:
            with contextlib.redirect_stdout(buffer):
                code = 打包.build(main, list(self.features), name, target,
                                  issuer, resolved, aliases=aliases,
                                  contact=contact)
            return code, buffer.getvalue(), None
        except BaseException as error:      # noqa: BLE001 - 交回主线程显示
            return None, buffer.getvalue(), error

    def _build_done(self, result, target):
        code, output, error = result
        if output.strip():
            self.log(output.rstrip())
        if error is not None:
            if isinstance(error, SystemExit):
                self.log("加壳中止：%s" % error)
                messagebox.showerror("加壳中止", str(error))
            else:
                self.log("加壳失败：%s" % error)
                messagebox.showerror("加壳失败", "看下面的日志。")
            return
        self.build_var.set(target)
        self.log("加壳完成（返回码 %s）" % code)
        messagebox.showinfo("加壳完成", "构建目录：\n%s" % target)

    def _build_error(self, error):
        self.log("加壳失败：%s" % error)
        messagebox.showerror("加壳失败", str(error))


class IssueTab(ttk.Frame):
    """② 发证页。"""

    SOURCE_IDENTITY = "客户当前身份码读取"
    SOURCE_ISSUED = "最近签发"
    SOURCE_DATABASE = "数据库计算"
    SOURCE_VALUES = (SOURCE_IDENTITY, SOURCE_ISSUED, SOURCE_DATABASE)

    def __init__(self, master, on_query_machine=None):
        super().__init__(master, padding=12)
        self.on_query_machine = on_query_machine
        self.product_var = tk.StringVar()
        self.type_var = tk.StringVar(value="paid")
        self.trial_days_var = tk.StringVar(value="14")
        self.source_var = tk.StringVar(value=self.SOURCE_IDENTITY)
        self.key_var = tk.StringVar()
        self.key_password_var = tk.StringVar()
        self.feature_vars = {}
        self.feature_rows = {}
        self.feature_status = {}
        self.locked_features = set()
        self.identity_have = {}
        self.issued_have = {}
        self.db_recent_have = {}
        self.db_all_have = {}
        self._issued_from_session = False
        self.advanced_var = tk.BooleanVar(value=False)
        self.select_all_var = tk.BooleanVar(value=False)
        self.selected_count_var = tk.StringVar(value="已选择数量：（0/0）")
        self.display_to_id = {}
        self.id_to_display = {}
        self._recognize_job = None
        self._last_product = None
        self._build_ui()
        self._refresh_source_view()

    def _build_ui(self):
        # 身份码放最前面：粘进来就能自动认出是哪个产品
        idbox = ttk.LabelFrame(self, text="客户的身份码（粘进来会自动识别产品）", padding=8)
        idbox.pack(fill="both", expand=True)
        bar = ttk.Frame(idbox)
        bar.pack(fill="x", pady=(0, 4))
        ttk.Button(bar, text="清空", width=6,
                   command=self.clear_identity).pack(side="right")
        ttk.Button(bar, text="粘贴", width=6,
                   command=self.paste_identity).pack(side="right", padx=(0, 6))
        self.identity_text = tk.Text(idbox, height=1, wrap="char")
        self.identity_text.pack(fill="both", expand=True)
        self.identity_hint = ttk.Label(
            idbox, text="识别到产品名称：—", foreground="#111111",
            justify="left", wraplength=760)
        self.identity_hint.pack(anchor="w", pady=(4, 0))

        machine_row = ttk.Frame(idbox)
        machine_row.pack(fill="x", pady=(2, 0))
        ttk.Label(machine_row, text="客户机器标识：").pack(side="left")
        self.machine_var = tk.StringVar(value="")
        ttk.Entry(machine_row, textvariable=self.machine_var, state="readonly",
                  width=52).pack(side="left", padx=(4, 6))
        self.machine_copy_btn = ttk.Button(machine_row, text="复制", width=6,
                                           command=self.copy_machine)
        self.machine_copy_btn.pack(side="left")
        self.machine_query_btn = ttk.Button(
            machine_row, text="查询该机器发证记录",
            command=self.query_machine_records)
        self.machine_query_btn.pack(side="left", padx=(8, 0))

        customer_row = ttk.Frame(idbox)
        customer_row.pack(fill="x", pady=(2, 0))
        ttk.Label(customer_row, text="客户：").pack(side="left")
        self.customer_label = ttk.Label(customer_row, text="（先粘身份码）",
                                        foreground="#666")
        self.customer_label.pack(side="left")
        self.customer_btn = ttk.Button(customer_row, text="登记客户…", width=12,
                                       command=self.bind_customer, state="disabled")
        self.customer_btn.pack(side="left", padx=8)

        self.trial_hint = ttk.Label(customer_row, text="", foreground="#b06000",
                                    justify="left")
        self.trial_hint.pack_forget()
        self.identity_text.bind("<<Paste>>",
                                lambda _event: self.after(60, self.recognize_identity))
        self.identity_text.bind("<KeyRelease>", self._schedule_recognize)
        self.identity_text.bind("<FocusOut>", lambda _event: self.recognize_identity())

        typebox = ttk.LabelFrame(self, text="授权类型", padding=8)
        typebox.pack(fill="x", pady=(10, 0))
        ttk.Radiobutton(typebox, text="正式授权", value="paid",
                        variable=self.type_var, command=self.update_type).pack(side="left")
        ttk.Radiobutton(typebox, text="试用授权（全部功能，可填天数）", value="trial",
                        variable=self.type_var, command=self.update_type).pack(
            side="left", padx=12)
        ttk.Label(typebox, text="试用天数：").pack(side="left")
        self.trial_days_entry = ttk.Entry(typebox,
                                          textvariable=self.trial_days_var,
                                          width=6)
        self.trial_days_entry.pack(side="left", padx=4)
        ttk.Label(typebox, text="天", foreground="#666").pack(side="left")

        featurebox = ttk.LabelFrame(
            self, text="授权功能（勾选后各自填天数，0 = 永久）",
            padding=8)
        featurebox.pack(fill="x", pady=(10, 0))
        source_row = ttk.Frame(featurebox)
        source_row.pack(fill="x", pady=(0, 2))
        ttk.Label(source_row, text="剩余时间来源：").pack(side="left")
        self.source_combo = ttk.Combobox(
            source_row, textvariable=self.source_var, state="readonly",
            width=22, values=self.SOURCE_VALUES)
        self.source_combo.pack(side="left", padx=(4, 0))
        self.source_combo.bind("<<ComboboxSelected>>", self._on_source_changed)
        self.source_hint = ttk.Label(
            featurebox, text="", foreground="#666", wraplength=900,
            justify="left")
        self.source_hint.pack(fill="x", pady=(0, 4))
        self.feature_top_hint = ttk.Label(
            featurebox, text="已到顶部", foreground="#b06000")
        self.feature_top_hint.pack(fill="x")
        holder = ttk.Frame(featurebox)
        self._feature_holder = holder
        holder.pack(fill="x")
        holder.columnconfigure(0, weight=1)
        self.feature_canvas = tk.Canvas(holder, height=136, highlightthickness=0)
        self.feature_scroll = ttk.Scrollbar(holder, orient="vertical",
                                            command=self.feature_canvas.yview)
        self.feature_canvas.configure(yscrollcommand=self._on_feature_scroll)
        self.feature_canvas.grid(row=0, column=0, sticky="nsew")
        self.feature_frame = ttk.Frame(self.feature_canvas)
        self._feature_window = self.feature_canvas.create_window(
            (0, 0), window=self.feature_frame, anchor="nw")
        self.feature_frame.bind(
            "<Configure>",
            lambda _event: self.feature_canvas.configure(
                scrollregion=self.feature_canvas.bbox("all")))
        self.feature_canvas.bind(
            "<Configure>",
            lambda event: self.feature_canvas.itemconfigure(
                self._feature_window, width=event.width))
        self.feature_canvas.bind(
            "<MouseWheel>",
            lambda event: self.feature_canvas.yview_scroll(
                int(-event.delta / 120), "units"))
        self.feature_bottom_hint = ttk.Label(
            featurebox, text="已到底部", foreground="#b06000")
        self.feature_bottom_hint.pack(fill="x")
        advanced_row = ttk.Frame(featurebox)
        advanced_row.pack(fill="x", pady=(6, 0))
        ttk.Checkbutton(
            advanced_row,
            text="高级：允许取消或修改客户已激活的功能（防止误删）",
            variable=self.advanced_var,
            command=self.update_type).pack(side="left")
        self.select_all_check = ttk.Checkbutton(
            advanced_row, text="全选", variable=self.select_all_var,
            command=self.toggle_all)
        self.select_all_check.pack(side="left", padx=(16, 0))
        ttk.Label(advanced_row, textvariable=self.selected_count_var,
                  foreground="#555").pack(side="left", padx=(12, 0))

        keyrow = ttk.Frame(self)
        keyrow.pack(fill="x", pady=(10, 0))
        ttk.Label(keyrow, text="私钥文件：").pack(side="left")
        self.key_picker = PathEntry(keyrow, self.key_var, kind="file",
                                    filetypes=[("私钥 pem", "*_private.pem"),
                                               ("所有文件", "*.*")],
                                    title="选择私钥文件")
        self.key_picker.pack(side="left", fill="x", expand=True, padx=(6, 0))
        ttk.Label(keyrow, text="私钥密码：").pack(side="left", padx=(8, 0))
        key_password_ui.PasswordEntry(
            keyrow, self.key_password_var, 16).pack(
            side="left", padx=(4, 0))
        self.key_var.trace_add("write", self._on_key_changed)

        ttk.Button(self, text="签发授权码", command=self.do_issue).pack(
            anchor="w", pady=8)

        outbox = ttk.LabelFrame(self, text="授权码", padding=8)
        outbox.pack(fill="both", expand=True)
        self.result_text = tk.Text(outbox, height=2, wrap="char")
        self.result_text.pack(fill="both", expand=True)
        self.result_info = ttk.Label(outbox, text="（还没签发）")
        self.result_info.pack(anchor="w", pady=(6, 0))
        btnrow = ttk.Frame(outbox)
        btnrow.pack(fill="x", pady=(6, 0))
        ttk.Button(btnrow, text="复制", command=self.copy_result).pack(side="left")
        ttk.Button(btnrow, text="另存为…", command=self.save_result).pack(
            side="left", padx=8)

    # -- 产品 / 功能 ------------------------------------------------------- #
    def current_id(self):
        return self.display_to_id.get(self.product_var.get(), "")

    def _display(self, product, record):
        name = record.get("name") or ""
        return "%s（%s）" % (name, product) if name else product

    def refresh_products(self, force=True):
        items = 产品登记.products()
        self.display_to_id = {self._display(pid, rec): pid for pid, rec in items}
        self.id_to_display = {pid: display for display, pid in self.display_to_id.items()}
        values = list(self.display_to_id)
        current = self.current_id()
        if current not in [pid for pid, _rec in items]:
            self.product_var.set("")
            self.on_product_change()

    def _forget_product(self):
        self.product_var.set("")
        self._last_product = None
        self.on_product_change()

    def _schedule_recognize(self, _event=None):
        if self._recognize_job is not None:
            self.after_cancel(self._recognize_job)
        self._recognize_job = self.after(500, self.recognize_identity)

    def recognize_identity(self):
        """从身份码里认出产品，自动选中。"""
        self._recognize_job = None
        text = self.identity_text.get("1.0", "end").strip()
        if not text:
            self._forget_product()
            self.identity_hint.configure(
                text="识别到产品名称：—", foreground="#111111")
            return
        try:
            data = Issuer.read_request(text)
        except Exception as error:
            self._forget_product()
            self.identity_hint.configure(
                text="识别到产品名称：—（身份码解析失败：%s）" % error,
                foreground="#b00000")
            return
        product = data.get("prod", "")
        display = self.id_to_display.get(product)
        if not display:
            self._forget_product()
            self.identity_hint.configure(
                text="识别到产品名称：—（本机未登记产品 %s）" % product,
                foreground="#b00000")
            return
        self.product_var.set(display)
        self.on_product_change()
        self._clear_key_if_product_mismatch(product)
        have = dict(data.get("have") or {})
        # 客户当前 token 可能已经被正式授权覆盖；试用记录仍有效时补回来，
        # 发正式授权时就不会把试用功能和剩余天数看漏。
        now = time.time()
        for code, expiry in 记录.active_trial_features(
                data.get("id", ""), product).items():
            if expiry > now and (code not in have or have[code] <= now):
                have[code] = expiry
        self.identity_have = dict(have)
        self.issued_have = {}
        self._issued_from_session = False
        self.machine_var.set(data.get("id", ""))
        self.source_var.set(self.SOURCE_IDENTITY)
        self._apply_have(have)
        self._refresh_source_view()
        self.refresh_customer()
        self.identity_hint.configure(
            text="识别到产品名称：%s" % display, foreground="#111111")

    def _clear_key_if_product_mismatch(self, product):
        """身份码对应的产品与当前私钥文件名不一致时，清空私钥和密码。"""
        key_path = self.key_var.get().strip()
        if not key_path or not product:
            return
        resolved = 密钥.resolve_private(key_path) or key_path
        stem = os.path.splitext(os.path.basename(resolved))[0]
        if stem.endswith("_private"):
            stem = stem[:-len("_private")]
        expected = 产品登记.name_of(product) or product
        if stem and stem != expected:
            self.key_var.set("")
            self.key_password_var.set("")

    def on_product_change(self, _event=None):
        current = self.current_id()
        self.machine_var.set("")
        self.identity_have = {}
        self.issued_have = {}
        self._issued_from_session = False
        self.source_var.set(self.SOURCE_IDENTITY)
        self.refresh_customer()
        if self._last_product and current and current != self._last_product:
            self.key_var.set("")          # 换产品了，私钥不能沿用上一个产品的
            self.key_password_var.set("")
        self._last_product = current
        for child in self.feature_frame.winfo_children():
            child.destroy()
        self.feature_vars = {}
        self.feature_rows = {}
        self.feature_status = {}
        names = 产品登记.features_of(current) if current else []
        aliases = 产品登记.aliases_of(current) if current else {}
        if current and not names:
            ttk.Label(self.feature_frame,
                      text="（这个产品没有登记收费功能）").pack(anchor="w")
        for name in names:
            row = ttk.Frame(self.feature_frame)
            row.pack(fill="x", pady=1)
            var = tk.BooleanVar(value=False)
            days_var = tk.StringVar(value="365")
            label = ("%s（%s）" % (aliases[name], name)
                     if aliases.get(name) else name)
            check = ttk.Checkbutton(
                row, text=label, variable=var, width=22,
                command=self._sync_select_all)
            check.pack(side="left")
            ttk.Label(row, text="天数：").pack(side="left")
            entry = ttk.Entry(row, textvariable=days_var, width=8)
            entry.pack(side="left")
            status = ttk.Label(row, text="", foreground="#777")
            status.pack(side="left", padx=12)
            self.feature_vars[name] = var
            self.feature_rows[name] = (var, days_var, (check, entry))
            self.feature_status[name] = status
            for widget in (row, check, entry, status):
                widget.bind("<MouseWheel>", self._wheel_scroll)
            for child in row.winfo_children():
                child.bind("<MouseWheel>", self._wheel_scroll)
        self._apply_have({})
        self._resize_feature_area()
        self.update_type()
        self._refresh_source_view()

    def _wheel_scroll(self, event):
        self.feature_canvas.yview_scroll(int(-event.delta / 120), "units")
        return "break"

    def _on_feature_scroll(self, first, last):
        self.feature_scroll.set(first, last)
        self._update_feature_hints()

    def _update_feature_hints(self):
        first, last = self.feature_canvas.yview()
        top = ("▲ 上方还有功能，向上滚动查看"
               if first > 0.001 else "已到顶部")
        bottom = ("▼ 下方还有功能，向下滚动查看"
                  if last < 0.999 else "已到底部")
        self.feature_top_hint.configure(text=top)
        self.feature_bottom_hint.configure(text=bottom)

    def _resize_feature_area(self):
        """功能少时不留空白，功能多时最多露 4 行，其余用滚轮/滚动条。"""
        self.feature_frame.update_idletasks()
        needed = self.feature_frame.winfo_reqheight()
        limited = needed + 2 > 4 * 34
        self.feature_canvas.configure(height=min(needed + 2, 4 * 34))
        if limited:
            self.feature_scroll.grid(row=0, column=1, sticky="ns")
        else:
            self.feature_scroll.grid_remove()
        self.update_idletasks()
        self._update_feature_hints()

    def _apply_have(self, have):
        """按"客户当前还有效的功能"预勾选，并把天数填成剩余天数。"""
        now = time.time()
        self.locked_features = set()
        for name, (var, days_var, _widgets) in self.feature_rows.items():
            expiry = have.get(name)
            if expiry is not None and expiry > now:
                days = max(1, int((expiry - now + 86399) // 86400))
                var.set(True)
                days_var.set(str(days))
                self.locked_features.add(name)
            else:
                var.set(False)
                days_var.set("365")
        self.update_type()
        self._sync_select_all()

    def _update_feature_status(self, have, empty_text="未授权"):
        """在每行功能后面标注：这个客户这一项还剩多少天。"""
        now = time.time()
        for name, label in self.feature_status.items():
            expiry = have.get(name)
            if expiry is None:
                label.configure(text=empty_text, foreground="#888")
            elif expiry <= now:
                label.configure(
                    text="已过期（%s）" % time.strftime("%Y-%m-%d",
                                                       time.localtime(expiry)),
                    foreground="#b00000")
            else:
                days = max(1, int((expiry - now + 86399) // 86400))
                label.configure(
                    text="剩 %d 天（%s 到期）" % (
                        days, time.strftime("%Y-%m-%d", time.localtime(expiry))),
                    foreground="#0a5a0a")

    def _clear_feature_status(self):
        for label in self.feature_status.values():
            label.configure(text="")

    @staticmethod
    def _sql_quote(value):
        return str(value).replace("'", "''")

    def _load_machine_haves(self, aggregate=False):
        """按机器从发证数据库取剩余时间，只用于界面展示。"""
        machine = self.machine_var.get().strip()
        product = self.current_id()
        if not machine or not product:
            return {}, "尚未识别客户机器"
        safe = self._sql_quote(machine)
        safe_product = self._sql_quote(product)
        if aggregate:
            sql = """SELECT f.feature, MAX(f.expires_at) AS expires_at
FROM license_features f
JOIN licenses l ON l.id = f.license_id
WHERE l.machine_id = '%s' AND l.product = '%s'
GROUP BY f.feature""" % (safe, safe_product)
        else:
            sql = """SELECT f.feature, f.expires_at
FROM license_features f
JOIN licenses l ON l.id = f.license_id
WHERE l.machine_id = '%s' AND l.product = '%s'
  AND l.id = (SELECT id FROM licenses
              WHERE machine_id = '%s' AND product = '%s'
              ORDER BY id DESC LIMIT 1)""" % (safe, safe_product, safe, safe_product)
        columns, rows, _count, error = 记录.run_sql(sql)
        if error:
            return {}, "数据库查询失败：%s" % error
        return {str(row[0]): int(row[1]) for row in rows if row[1] is not None}, ""

    def _source_have(self):
        mode = self.source_var.get()
        if mode == self.SOURCE_ISSUED:
            if self.issued_have:
                return (dict(self.issued_have),
                        "来源：最近签发（本次签发预览，客户尚未激活；只影响右侧状态）")
            have, error = self._load_machine_haves(False)
            if error:
                return {}, error
            return (have,
                    "来源：最近签发（数据库最新记录，客户可能尚未激活；只影响右侧状态）")
        if mode == self.SOURCE_DATABASE:
            have, error = self._load_machine_haves(True)
            if error:
                return {}, error
            return (have,
                    "来源：数据库计算（所有签发记录按功能取最晚到期，只作历史参考；只影响右侧状态）")
        return (dict(self.identity_have),
                "来源：客户当前身份码读取（客户回传快照，可能不是最新；只影响右侧状态）")

    def _refresh_source_view(self):
        have, hint = self._source_have()
        empty_text = {
            self.SOURCE_IDENTITY: "未授权",
            self.SOURCE_ISSUED: "此项无记录",
            self.SOURCE_DATABASE: "此项无记录",
        }.get(self.source_var.get(), "未授权")
        self._update_feature_status(have, empty_text=empty_text)
        self.source_hint.configure(text=hint)

    def _on_source_changed(self, _event=None):
        self._refresh_source_view()

    def query_machine_records(self):
        machine = self.machine_var.get().strip()
        if not machine:
            messagebox.showwarning("缺机器标识",
                                   "先粘贴客户身份码，识别到机器后再查询。")
            return
        if self.on_query_machine is not None:
            self.on_query_machine(machine)

    def toggle_all(self):
        select = self.select_all_var.get()
        locked = set() if self.advanced_var.get() else self.locked_features
        for name, (var, _days, _widgets) in self.feature_rows.items():
            if not select and name in locked:
                continue        # 灰色锁定功能不能被"取消全选"取消
            var.set(select)
        self._sync_select_all()

    def _sync_select_all(self):
        total = len(self.feature_rows)
        selected = sum(1 for var, _days, _widgets
                       in self.feature_rows.values() if var.get())
        self.selected_count_var.set(
            "已选择数量：（%d/%d）" % (selected, total))
        if not self.feature_rows:
            self.select_all_var.set(False)
            return
        self.select_all_var.set(
            all(var.get() for var, _days, _widgets
                in self.feature_rows.values()))

    def update_type(self):
        trial = self.type_var.get() == "trial"
        self.trial_days_entry.configure(state="normal" if trial else "disabled")
        self.select_all_check.configure(state="disabled" if trial else "normal")
        locked = set() if self.advanced_var.get() else self.locked_features
        for name, (var, days_var, widgets) in self.feature_rows.items():
            state = "disabled" if (trial or name in locked) else "normal"
            for widget in widgets:
                widget.configure(state=state)

    def _on_key_changed(self, *_args):
        path = self.key_var.get().strip()
        self.key_password_var.set(密钥.known_password(path) if path else "")

    # -- 签发 -------------------------------------------------------------- #
    def do_issue(self):
        product = self.current_id()
        if not product:
            messagebox.showwarning("缺产品", "请先粘贴身份码，识别到产品后再签发。")
            return
        identity = self.identity_text.get("1.0", "end").strip()
        if not identity.startswith("LCR1."):
            messagebox.showwarning("身份码不对", "客户的身份码应该以 LCR1. 开头。")
            return
        try:
            request = Issuer.read_request(identity)
        except Exception as error:
            messagebox.showwarning("身份码不对", str(error))
            return
        wanted = request.get("prod", "")
        if wanted and wanted != product:
            display = self.id_to_display.get(wanted)
            if not display:
                messagebox.showerror(
                    "产品未登记",
                    "这是 %s 的身份码，但本机没有它的登记表。\n先给那个产品加壳一次。" % wanted)
                return
            self.product_var.set(display)
            self.on_product_change()
            product = wanted
            self.identity_hint.configure(
                text="识别到产品名称：%s" % display, foreground="#111111")
        key_path = self.key_var.get().strip()
        if not key_path:
            messagebox.showwarning("缺私钥", "请选择私钥文件。")
            return
        try:
            issuer, resolved, status, detail = 密钥.load_issuer(
            product, key_path, password=self.key_password_var.get())
        except ValueError as error:
            messagebox.showerror("私钥有问题", str(error))
            return
        if status in ("unbound", "missing"):
            密钥.bind_public(product, 密钥.remember_public(产品登记.name_of(product) or product, issuer))

        trial = self.type_var.get() == "trial"
        available = 产品登记.features_of(product)
        have = request.get("have") or {}

        if trial:
            days_text = self.trial_days_var.get().strip()
            if not days_text.isdigit() or int(days_text) <= 0:
                messagebox.showwarning("试用天数不对",
                                       "试用天数要填正整数，例如 14。")
                return
            trial_days = int(days_text)
            _columns, trials = 记录.trial_history(request.get("id", ""), product)
            if trials:
                if not messagebox.askyesno(
                        "该客户已试用过",
                        "这个客户在 %s 领过试用（序列号 %s）。\n"
                        "仍要再发一份 %d 天试用吗？"
                        % (trials[0][3], trials[0][0], trial_days)):
                    return
            if have and not messagebox.askyesno(
                    "试用会覆盖现有授权",
                    "客户当前已经有授权。\n激活这份 %d 天试用后，原来的到期时间会被覆盖。\n继续吗？"
                    % trial_days):
                return
            chosen_days = {name: trial_days for name in available}
            token_days, kind = trial_days, "trial"
        else:
            chosen_days = {}
            for name in available:
                row = self.feature_rows.get(name)
                if row is None or not row[0].get():
                    continue
                text = row[1].get().strip()
                if text == "":
                    chosen_days[name] = 365
                elif text.isdigit():
                    chosen_days[name] = int(text) or None      # 0 → 永久
                else:
                    messagebox.showwarning("天数不对",
                                           "%s 的天数要填数字（0 = 永久）。" % name)
                    return
            if not chosen_days:
                messagebox.showwarning("没勾功能", "至少勾一个收费功能（或改用试用授权）。")
                return
            if any(value is None for value in chosen_days.values()):
                token_days = 36500
            else:
                token_days = max(chosen_days.values())
            kind = "paid"

            now = time.time()
            dropped = [name for name in have
                       if name in available and name not in chosen_days]
            if dropped:
                lines = ["  %s（剩 %d 天）" % (
                    name, max(1, int((have[name] - now + 86399) // 86400)))
                    for name in dropped]
                if not messagebox.askyesno(
                        "客户会失去这些功能",
                        "客户当前还有：\n%s\n\n这次不包含它们，激活后客户将无法使用。\n继续吗？"
                        % "\n".join(lines)):
                    return

            shortened = []
            for name, days_value in chosen_days.items():
                if name not in have:
                    continue
                current_days = max(1, int((have[name] - now + 86399) // 86400))
                new_days = 36500 if days_value is None else days_value
                if new_days < current_days:
                    shortened.append("%s：剩 %d 天 → %s 天"
                                     % (name, current_days,
                                        "永久" if days_value is None else new_days))
            if shortened and not messagebox.askyesno(
                    "确认缩短期限？", "\n".join(shortened) + "\n\n继续吗？"):
                return

        features = {发证.BASE_FEATURE: None}
        for name, days_value in chosen_days.items():
            features[name] = days_value
        issued_at = time.time()
        try:
            result = issuer.issue(identity, features, days=token_days, kind=kind)
        except Exception as error:
            messagebox.showerror("签发失败", str(error))
            return
        token = result["token"]
        save_error = None
        try:
            发证.save_result(product, identity, request, result,
                                    features, kind, save_txt=False)
        except Exception as error:
            save_error = error
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", token)
        if save_error is None:
            self.result_info.configure(
                text="序列号 %s ｜ 已写入数据库（完整授权码在 licenses.token）"
                     % result["serial"])
        else:
            self.result_info.configure(
                text="序列号 %s ｜ 数据库写入失败，未存档" % result["serial"])
            messagebox.showwarning(
                "数据库写入失败",
                "授权码已经生成，可以复制给客户，但没有写入数据库。\n\n%s"
                % save_error)
        self._show_issued(features, result, issued_at)

    def _show_issued(self, features, result, issued_at):
        """签发成功后，界面按新授权刷新，而不是继续显示客户旧授权。"""
        expiry = int(result["exp"])
        have = {}
        for code, days in features.items():
            if days in (None, 0):
                have[code] = expiry
            else:
                have[code] = min(expiry, int(issued_at + days * 86400))
        self._apply_have(have)
        self.issued_have = dict(have)
        self._issued_from_session = True
        self.source_var.set(self.SOURCE_ISSUED)
        self._refresh_source_view()
        display = self.id_to_display.get(self.current_id(), "—")
        self.identity_hint.configure(
            text="识别到产品名称：%s\n已签发新授权 %s，下面按新授权显示"
                 % (display, result["serial"]), foreground="#111111")

    def copy_machine(self):
        value = self.machine_var.get().strip()
        if not value:
            return
        self.clipboard_clear()
        self.clipboard_append(value)
        self.machine_copy_btn.configure(text="已复制")
        self.after(1500, lambda: self.machine_copy_btn.configure(text="复制"))

    def refresh_customer(self):
        self.refresh_trial_hint()
        machine = self.machine_var.get().strip()
        if not machine:
            self.customer_label.configure(text="（先粘身份码）", foreground="#666")
            self.customer_btn.configure(state="disabled", text="登记客户…")
            return
        record = 记录.customer_for_machine(machine)
        if record:
            self.customer_label.configure(
                text="%s（ID %s）" % (record["name"], record["id"]),
                foreground="#0a5a0a")
            self.customer_btn.configure(state="normal", text="变更客户…")
        else:
            self.customer_label.configure(text="未登记", foreground="#b00000")
            self.customer_btn.configure(state="normal", text="登记客户…")

    def refresh_trial_hint(self):
        """这个客户以前试用过就提示一下。"""
        machine = self.machine_var.get().strip()
        product = self.current_id()
        if not machine or not product:
            self.trial_hint.pack_forget()
            return
        _columns, rows = 记录.trial_history(machine, product)
        if not rows:
            self.trial_hint.pack_forget()
            return
        serial, name, _kind, issued, _expires = rows[0]
        times = "（共 %d 次）" % len(rows) if len(rows) > 1 else ""
        self.trial_hint.configure(
            text="⚠ 已试用过%s：%s（%s，序列号 %s）" % (times, name, issued, serial))
        self.trial_hint.pack(side="left", padx=8)

    def bind_customer(self):
        machine = self.machine_var.get().strip()
        if not machine:
            messagebox.showwarning("先粘身份码", "身份码里才有客户机器标识。")
            return
        dialog = CustomerBindDialog(self, machine)
        if dialog.result:
            self.refresh_customer()

    def paste_identity(self):
        """把剪贴板里的身份码读进来，并立刻识别产品。"""
        try:
            text = self.clipboard_get()
        except tk.TclError:
            text = ""
        if not text.strip():
            self._forget_product()
            self.identity_hint.configure(
                text="识别到产品名称：—（剪贴板里没有文字）",
                foreground="#b00000")
            return
        self.identity_text.delete("1.0", "end")
        self.identity_text.insert("1.0", text.strip())
        self.recognize_identity()

    def clear_identity(self):
        self.identity_text.delete("1.0", "end")
        self.identity_text.focus_set()
        self.identity_hint.configure(
            text="识别到产品名称：—", foreground="#111111")
        self.machine_var.set("")
        self._forget_product()
        self._clear_feature_status()
        self.result_text.delete("1.0", "end")
        self.result_info.configure(text="（还没签发）")

    def copy_result(self):
        token = self.result_text.get("1.0", "end").strip()
        if not token:
            return
        self.clipboard_clear()
        self.clipboard_append(token)
        messagebox.showinfo("已复制", "授权码已复制到剪贴板。")

    def save_result(self):
        token = self.result_text.get("1.0", "end").strip()
        if not token:
            return
        path = filedialog.asksaveasfilename(
            title="保存授权码", defaultextension=".txt",
            filetypes=[("文本", "*.txt")])
        if path:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(token)
            messagebox.showinfo("已保存", path)


class CustomerEditDialog(tk.Toplevel):
    """新增/编辑客户。"""

    def __init__(self, master, record=None):
        super().__init__(master)
        apply_window_icon(self)
        self.title("编辑客户" if record else "新增客户")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result = None
        self.record = record or {}
        self.name_var = tk.StringVar(value=self.record.get("name", ""))
        self.contact_var = tk.StringVar(value=self.record.get("contact", ""))
        self.company_var = tk.StringVar(value=self.record.get("company", ""))
        self.note_var = tk.StringVar(value=self.record.get("note", ""))

        form = ttk.Frame(self, padding=14)
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)
        for row, (label, var) in enumerate((
                ("姓名（必填）：", self.name_var),
                ("联系方式：", self.contact_var),
                ("公司：", self.company_var),
                ("备注：", self.note_var))):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", pady=4)
            ttk.Entry(form, textvariable=var, width=34).grid(
                row=row, column=1, sticky="ew", padx=(6, 0), pady=4)

        bar = ttk.Frame(self, padding=(14, 0, 14, 14))
        bar.pack(fill="x")

        def save():
            try:
                self.result = 记录.save_customer(
                    self.record.get("id"), self.name_var.get(),
                    self.contact_var.get(), self.company_var.get(),
                    self.note_var.get())
            except Exception as error:
                messagebox.showerror("保存失败", str(error), parent=self)
                return
            self.destroy()

        ttk.Button(bar, text="保存", command=save).pack(side="left")
        ttk.Button(bar, text="取消", command=self.destroy).pack(side="right")
        self.bind("<Return>", lambda _event: save())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.wait_window(self)


class CustomerBindDialog(tk.Toplevel):
    """把当前机器登记到某个客户（可新建）。"""

    def __init__(self, master, machine_id):
        super().__init__(master)
        apply_window_icon(self)
        self.title("登记客户")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result = None
        self.machine_id = machine_id

        columns, rows, _count, _error = 记录.customers()
        self.choices = ["（新建客户）"]
        self.choice_ids = {}
        for row in rows:
            text = "%s - %s" % (row[0], row[1])
            self.choices.append(text)
            self.choice_ids[text] = row[0]

        current = 记录.customer_for_machine(machine_id)
        current_text = ("%s（ID %s）" % (current["name"], current["id"])
                        if current else "未登记")

        box = ttk.Frame(self, padding=14)
        box.pack(fill="both", expand=True)
        box.columnconfigure(1, weight=1)
        ttk.Label(box, text="客户机器标识：").grid(row=0, column=0, sticky="w")
        ttk.Label(box, text=machine_id[:24] + "...").grid(
            row=0, column=1, sticky="w", padx=(6, 0))
        ttk.Label(box, text="当前客户：").grid(row=1, column=0, sticky="w",
                                              pady=(6, 0))
        ttk.Label(box, text=current_text, foreground="#0a5a0a").grid(
            row=1, column=1, sticky="w", padx=(6, 0), pady=(6, 0))
        ttk.Label(box, text="已有客户：").grid(row=2, column=0, sticky="w",
                                              pady=(6, 0))
        default_choice = self.choices[0]
        if current:
            for text, customer_id in self.choice_ids.items():
                if customer_id == current["id"]:
                    default_choice = text
                    break
        self.choice_var = tk.StringVar(value=default_choice)
        combo = ttk.Combobox(box, textvariable=self.choice_var, state="readonly",
                             values=self.choices, width=30)
        combo.grid(row=2, column=1, sticky="ew", padx=(6, 0), pady=(6, 0))
        combo.bind("<<ComboboxSelected>>", self._on_choice)

        self.name_var = tk.StringVar()
        self.contact_var = tk.StringVar()
        self.company_var = tk.StringVar()
        self.note_var = tk.StringVar()
        ttk.Separator(box, orient="horizontal").grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=8)
        self.new_hint = ttk.Label(box, text="", foreground="#666")
        self.new_hint.grid(row=4, column=0, columnspan=2, sticky="w")
        self.field_widgets = []
        for row, (label, var) in enumerate((
                ("姓名（必填）：", self.name_var),
                ("联系方式：", self.contact_var),
                ("公司：", self.company_var),
                ("备注：", self.note_var)), start=5):
            ttk.Label(box, text=label).grid(row=row, column=0, sticky="w", pady=2)
            entry = ttk.Entry(box, textvariable=var, width=30)
            entry.grid(row=row, column=1, sticky="ew", padx=(6, 0), pady=2)
            self.field_widgets.append(entry)

        bar = ttk.Frame(self, padding=(14, 0, 14, 14))
        bar.pack(fill="x")

        def save():
            choice = self.choice_var.get()
            target_id = self.choice_ids.get(choice)
            name = self.name_var.get().strip()
            if target_id is None and not name:
                messagebox.showwarning("缺姓名", "新建客户要填姓名。", parent=self)
                return
            current = 记录.customer_for_machine(self.machine_id)
            if current and (target_id is None or target_id != current["id"]):
                target_text = (choice if target_id is not None
                               else "新客户 %s" % name)
                if not messagebox.askyesno(
                        "机器已登记",
                        "这台机器当前属于 %s（ID %s）。\n确认改登记到 %s 吗？"
                        % (current["name"], current["id"], target_text),
                        parent=self):
                    return
            try:
                if target_id is None:
                    target_id = 记录.save_customer(
                        None, name, self.contact_var.get(),
                        self.company_var.get(), self.note_var.get())
                记录.bind_machine(self.machine_id, target_id)
            except Exception as error:
                messagebox.showerror("登记失败", str(error), parent=self)
                return
            self.result = target_id
            self.destroy()

        ttk.Button(bar, text="保存", command=save).pack(side="left")
        ttk.Button(bar, text="取消", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _event: self.destroy())
        self._on_choice()
        self.wait_window(self)

    def _on_choice(self, _event=None):
        """选了已有客户，就把新建客户的输入框变灰。"""
        existing = self.choice_var.get() in self.choice_ids
        state = "disabled" if existing else "normal"
        for widget in self.field_widgets:
            widget.configure(state=state)
        self.new_hint.configure(
            text="已选择已有客户，下面的新建资料不用填" if existing else "")


class CustomerTab(ttk.Frame):
    """④ 客户：客户 ↔ 机器 ↔ 授权。"""

    def __init__(self, master, test_var=None, on_test_toggle=None):
        super().__init__(master, padding=12)
        self.test_var = test_var if test_var is not None else tk.BooleanVar()
        self.on_test_toggle = on_test_toggle
        self.search_var = tk.StringVar()
        self.field_var = tk.StringVar(value="全部")
        self.min_var = tk.StringVar()
        self.max_var = tk.StringVar()
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        search_bar = ttk.Frame(self)
        search_bar.pack(fill="x", pady=(0, 4))
        ttk.Label(search_bar, text="搜索：").pack(side="left")
        ttk.Entry(search_bar, textvariable=self.search_var, width=22).pack(
            side="left", padx=(4, 6))
        ttk.Combobox(search_bar, textvariable=self.field_var, state="readonly",
                     values=["全部", "姓名", "联系方式", "公司"],
                     width=10).pack(side="left", padx=(0, 12))
        ttk.Label(search_bar, text="机器数").pack(side="left")
        ttk.Entry(search_bar, textvariable=self.min_var, width=5).pack(
            side="left", padx=(4, 0))
        ttk.Label(search_bar, text="~").pack(side="left")
        ttk.Entry(search_bar, textvariable=self.max_var, width=5).pack(
            side="left", padx=(0, 4))
        ttk.Button(search_bar, text="查询", command=self.refresh).pack(side="left",
                                                                      padx=(10, 0))
        ttk.Checkbutton(search_bar, text="使用测试案例",
                        variable=self.test_var,
                        command=self.on_test_toggle).pack(side="right")

        button_bar = ttk.Frame(self)
        button_bar.pack(fill="x", pady=(0, 6))
        ttk.Button(button_bar, text="新增客户",
                   command=self.add_customer).pack(side="left")
        ttk.Button(button_bar, text="刷新", command=self.refresh).pack(side="left",
                                                                      padx=8)

        top = ttk.LabelFrame(self, text="客户列表", padding=6)
        top.pack(fill="both", expand=True)
        columns = ("id", "name", "contact", "company", "machines",
                   "licenses", "last")
        self.customer_tree = ttk.Treeview(top, columns=columns, show="headings",
                                          height=7)
        for column, title, width in (
                ("id", "ID", 50), ("name", "姓名", 120),
                ("contact", "联系方式", 120), ("company", "公司", 140),
                ("machines", "机器数", 70), ("licenses", "授权数", 70),
                ("last", "最近签发", 100)):
            self.customer_tree.heading(column, text=title)
            self.customer_tree.column(column, width=width, anchor="w")
        self.customer_tree.pack(fill="both", expand=True)
        self.customer_tree.bind("<<TreeviewSelect>>", self.load_machines)
        self.customer_tree.bind("<Double-1>", lambda _event: self.edit_customer())

        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=6)
        ttk.Button(actions, text="编辑客户", command=self.edit_customer).pack(side="left")
        ttk.Button(actions, text="删除客户", command=self.delete_customer).pack(
            side="left", padx=6)
        ttk.Button(actions, text="查看该客户授权", command=self.show_licenses).pack(
            side="left")

        bottom = ttk.LabelFrame(self, text="客户名下的机器", padding=6)
        bottom.pack(fill="both", expand=True)
        self.machine_tree = ttk.Treeview(bottom, show="headings", height=6)
        self.machine_tree.pack(fill="both", expand=True)
        machine_actions = ttk.Frame(self)
        machine_actions.pack(fill="x", pady=(6, 0))
        ttk.Button(machine_actions, text="解除选中机器的绑定",
                   command=self.unbind_machine).pack(side="left")

    def refresh(self, _event=None):
        field_map = {"姓名": "name", "联系方式": "contact", "公司": "company"}
        field = field_map.get(self.field_var.get(), "all")

        def number(text):
            text = (text or "").strip()
            if not text:
                return None
            if not text.isdigit():
                raise ValueError("机器数要填数字")
            return int(text)

        try:
            minimum = number(self.min_var.get())
            maximum = number(self.max_var.get())
        except ValueError as error:
            messagebox.showwarning("范围不对", str(error))
            return
        if minimum is not None and maximum is not None and minimum > maximum:
            messagebox.showwarning("范围不对", "最小机器数不能大于最大机器数。")
            return
        columns, rows, _count, error = 记录.customers(
            self.search_var.get(), field, minimum, maximum)
        if error:
            messagebox.showerror("查询失败", error)
            return
        self.customer_tree.delete(*self.customer_tree.get_children())
        for row in rows:
            self.customer_tree.insert("", "end", values=row)
        self.machine_tree.delete(*self.machine_tree.get_children())

    def selected_customer(self, quiet=False):
        selection = self.customer_tree.selection()
        if not selection:
            if not quiet:
                messagebox.showinfo("未选择", "先在客户列表里选一行。")
            return None
        values = self.customer_tree.item(selection[0], "values")
        return int(values[0])

    def load_machines(self, _event=None):
        customer_id = self.selected_customer(quiet=True)
        self.machine_tree.delete(*self.machine_tree.get_children())
        if customer_id is None:
            return
        columns, rows, _count, _error = 记录.customer_machines(customer_id)
        self.machine_tree.configure(columns=columns)
        for column, title in (("machine_id", "客户机器标识"),
                              ("first_seen", "首次登记"),
                              ("last_seen", "最近见到")):
            self.machine_tree.heading(column, text=title)
            self.machine_tree.column(column, width=260 if column == "machine_id" else 140,
                                     anchor="w")
        for row in rows:
            self.machine_tree.insert("", "end", values=row)

    def add_customer(self):
        dialog = CustomerEditDialog(self)
        if dialog.result:
            self.refresh()

    def edit_customer(self):
        customer_id = self.selected_customer()
        if customer_id is None:
            return
        record = 记录.customer(customer_id)
        if not record:
            return
        dialog = CustomerEditDialog(self, record)
        if dialog.result:
            self.refresh()

    def delete_customer(self):
        customer_id = self.selected_customer()
        if customer_id is None:
            return
        if not messagebox.askyesno("删除客户", "删除客户不会删除授权记录，只解除机器绑定。继续吗？"):
            return
        记录.delete_customer(customer_id)
        self.refresh()

    def show_licenses(self):
        customer_id = self.selected_customer()
        if customer_id is None:
            return
        columns, rows, _count, _error = 记录.customer_licenses(customer_id)
        window = tk.Toplevel(self)
        apply_window_icon(window)
        window.title("客户授权记录")
        window.geometry("1100x460")

        frame = ttk.Frame(window)
        frame.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        tree = ttk.Treeview(frame, columns=columns, show="headings")
        yscroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        xscroll = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        widths = {"serial": 190, "产品": 90, "类型": 60,
                  "客户机器标识": 240, "签发": 90, "到期": 90, "功能": 260}
        for column in columns:
            tree.heading(column, text=column)
            tree.column(column, width=widths.get(column, 110),
                        anchor="w", stretch=False)
        for row in rows:
            tree.insert("", "end", values=row)

        def wheel(event):
            tree.yview_scroll(int(-event.delta / 120), "units")
            return "break"

        def shift_wheel(event):
            tree.xview_scroll(int(-event.delta / 120), "units")
            return "break"

        tree.bind("<MouseWheel>", wheel)
        tree.bind("<Shift-MouseWheel>", shift_wheel)
        ttk.Button(window, text="关闭", command=window.destroy).pack(pady=(0, 8))

    def unbind_machine(self):
        selection = self.machine_tree.selection()
        if not selection:
            messagebox.showinfo("未选择", "先在机器列表里选一行。")
            return
        machine_id = self.machine_tree.item(selection[0], "values")[0]
        if not messagebox.askyesno("解除绑定", "只解除客户与这台机器的关系，授权记录不动。继续吗？"):
            return
        记录.unbind_machine(machine_id)
        self.load_machines()


class DatabaseTab(ttk.Frame):
    """③ 数据库页：只读查询发证记录，附带常用查询。"""

    PRESETS = [
        ("最近 50 条授权",
         """SELECT l.id,
       l.serial AS 授权编号,
       l.product_name AS 产品,
       COALESCE(c.name, '未登记') AS 客户,
       l.kind AS 类型,
       l.machine_id AS 客户机器标识,
       date(l.issued_at, 'unixepoch', 'localtime') AS 签发,
       date(l.expires_at, 'unixepoch', 'localtime') AS 到期
FROM licenses l
LEFT JOIN customer_machines m ON m.machine_id = l.machine_id
LEFT JOIN customers c ON c.id = m.customer_id
ORDER BY l.id DESC
LIMIT 50"""),
        ("客户列表（含机器数）",
         """SELECT c.id AS ID,
       c.name AS 姓名,
       c.contact AS 联系方式,
       c.company AS 公司,
       (SELECT count(*) FROM customer_machines m
         WHERE m.customer_id = c.id) AS 机器数,
       (SELECT max(date(l.issued_at, 'unixepoch', 'localtime'))
         FROM licenses l
         WHERE l.machine_id IN
           (SELECT machine_id FROM customer_machines m
             WHERE m.customer_id = c.id)) AS 最近签发
FROM customers c
ORDER BY c.id DESC"""),
        ("客户与机器",
         """SELECT c.name AS 客户,
       m.machine_id AS 客户机器标识,
       m.first_seen AS 首次登记,
       m.last_seen AS 最近见到
FROM customers c
JOIN customer_machines m ON m.customer_id = c.id
ORDER BY c.id DESC, m.machine_id"""),
        ("客户与授权（含客户姓名）",
         """SELECT c.name AS 客户,
       l.serial AS 授权编号,
       l.product_name AS 产品,
       l.machine_id AS 客户机器标识,
       date(l.issued_at, 'unixepoch', 'localtime') AS 签发,
       date(l.expires_at, 'unixepoch', 'localtime') AS 到期
FROM licenses l
JOIN customer_machines cm ON cm.machine_id = l.machine_id
JOIN customers c ON c.id = cm.customer_id
ORDER BY l.id DESC"""),
        ("每个功能还剩多少天",
         """SELECT l.serial,
       l.product_name AS 产品,
       f.feature AS 功能,
       f.days AS 天数,
       date(f.expires_at, 'unixepoch', 'localtime') AS 到期,
       CAST((f.expires_at - strftime('%s','now')) / 86400 AS INTEGER) AS 剩余天数
FROM license_features f
JOIN licenses l ON l.id = f.license_id
ORDER BY l.id DESC, f.feature"""),
        ("7 天内到期的功能",
         """SELECT l.serial,
       l.product_name AS 产品,
       f.feature AS 功能,
       date(f.expires_at, 'unixepoch', 'localtime') AS 到期
FROM license_features f
JOIN licenses l ON l.id = f.license_id
WHERE f.expires_at > strftime('%s','now')
  AND f.expires_at <= strftime('%s','now') + 7 * 86400
ORDER BY f.expires_at"""),
        ("按产品统计",
         """SELECT product_name AS 产品,
       count(*) AS 授权数,
       max(date(expires_at, 'unixepoch', 'localtime')) AS 最晚到期
FROM licenses
GROUP BY product_name
ORDER BY 授权数 DESC"""),
        ("按机器统计",
         """SELECT machine_id AS 客户机器标识,
       count(*) AS 授权次数,
       max(date(expires_at, 'unixepoch', 'localtime')) AS 最晚到期
FROM licenses
GROUP BY machine_id
ORDER BY 授权次数 DESC"""),
        ("表结构（建表语句）",
         """SELECT name AS 表名,
       sql AS 建表语句
FROM sqlite_master
WHERE type IN ('table', 'view')"""),
        ("字段说明（中文）",
         """SELECT column2 AS 表名,
       column3 AS 字段,
       column4 AS 中文说明
FROM (VALUES
  (1,  'licenses', 'id',           '自增主键'),
  (2,  'licenses', 'serial',       '授权编号（每次发证唯一）'),
  (3,  'licenses', 'product',      '产品标识（名称哈希）'),
  (4,  'licenses', 'product_name', '产品名称'),
  (5,  'licenses', 'machine_id',   '客户机器标识'),
  (6,  'licenses', 'identity',     '客户身份码全文'),
  (7,  'licenses', 'kind',         'paid=正式 / trial=试用'),
  (8,  'licenses', 'issued_at',    '签发时间戳'),
  (9,  'licenses', 'expires_at',   '整份授权到期时间戳'),
  (10, 'licenses', 'token',        '授权码全文'),
  (11, 'licenses', 'created_at',   '写入数据库时间'),
  (12, 'license_features', 'id',         '自增主键'),
  (13, 'license_features', 'license_id', '所属授权 ID'),
  (14, 'license_features', 'feature',    '功能代号'),
  (15, 'license_features', 'days',       '该功能天数（NULL=永久）'),
  (16, 'license_features', 'expires_at', '该功能到期时间戳'),
  (17, 'customers', 'id',         '客户 ID'),
  (18, 'customers', 'name',       '姓名'),
  (19, 'customers', 'contact',    '联系方式'),
  (20, 'customers', 'company',    '公司'),
  (21, 'customers', 'note',       '备注'),
  (22, 'customers', 'created_at', '创建时间'),
  (23, 'customers', 'updated_at', '更新时间'),
  (24, 'customer_machines', 'machine_id',   '客户机器标识'),
  (25, 'customer_machines', 'customer_id',  '所属客户 ID'),
  (26, 'customer_machines', 'first_seen',   '首次登记'),
  (27, 'customer_machines', 'last_seen',    '最近见到')
)
ORDER BY column1"""),
    ]

    def __init__(self, master, test_var=None, on_test_toggle=None):
        super().__init__(master, padding=12)
        self.test_var = test_var if test_var is not None else tk.BooleanVar()
        self.on_test_toggle = on_test_toggle
        self.last_columns = []
        self.last_rows = []
        self._build_ui()
        self.preset_combo.current(0)
        self._apply_preset()

    def _build_ui(self):
        ttk.Label(self,
                  text="常用查询（只读；选中即执行。SQL 可换行，Ctrl+Enter 执行；结果双击单元格看全文）",
                  foreground="#666").pack(anchor="w")
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(4, 6))
        self.preset_combo = ttk.Combobox(
            bar, state="readonly", width=24,
            values=[label for label, _sql in self.PRESETS])
        self.preset_combo.pack(side="left")
        self.preset_combo.bind("<<ComboboxSelected>>", self._apply_preset)
        ttk.Button(bar, text="执行", command=self.execute).pack(side="left", padx=8)
        ttk.Button(bar, text="导出筛选结果", command=self.export_filtered).pack(
            side="left")
        ttk.Button(bar, text="导出整库", command=self.export_all).pack(
            side="left", padx=8)
        self.status = ttk.Label(bar, text="", foreground="#555")
        self.status.pack(side="right")
        ttk.Checkbutton(bar, text="使用测试案例",
                        variable=self.test_var,
                        command=self.on_test_toggle).pack(side="right", padx=8)

        self.sql_text = tk.Text(self, height=5, width=60, wrap="word")
        self.sql_text.pack(fill="x", pady=(0, 6))
        self.sql_text.bind("<Control-Return>", lambda _event: self.execute())

        table = ttk.Frame(self)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, show="headings")
        self.tree.bind("<Double-1>", self._show_cell)
        self.tree.bind("<MouseWheel>", self._wheel_tree)
        self.tree.bind("<Shift-MouseWheel>", self._shift_wheel)
        self.tree.bind("<<TreeviewSelect>>", self._show_detail)
        yscroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)

        detail_box = ttk.LabelFrame(self, text="详情（选中一行，内容自动换行）",
                                    padding=4)
        detail_box.pack(fill="x", pady=(6, 0))
        self.detail_text = tk.Text(detail_box, height=4, wrap="word")
        self.detail_text.pack(fill="x")
        self.detail_text.configure(state="disabled")

    def _apply_preset(self, _event=None):
        index = self.preset_combo.current()
        if index < 0:
            return
        _label, sql = self.PRESETS[index]
        self.sql_text.delete("1.0", "end")
        self.sql_text.insert("1.0", sql)
        self.execute()

    def query_machine(self, machine_id):
        """发证页跳转过来：按机器查一次签发历史，不额外做返回按钮。"""
        safe = str(machine_id).replace("'", "''")
        sql = """SELECT l.id AS 记录ID,
       l.serial AS 授权编号,
       l.product_name AS 产品,
       COALESCE(c.name, '未登记') AS 客户,
       CASE l.kind WHEN 'trial' THEN '试用' ELSE '正式' END AS 类型,
       datetime(l.issued_at, 'unixepoch', 'localtime') AS 签发时间,
       datetime(l.expires_at, 'unixepoch', 'localtime') AS 整份到期,
       f.feature AS 功能,
       CASE WHEN f.days IS NULL THEN '永久' ELSE f.days END AS 功能天数,
       datetime(f.expires_at, 'unixepoch', 'localtime') AS 功能到期
FROM licenses l
JOIN license_features f ON f.license_id = l.id
LEFT JOIN customer_machines m ON m.machine_id = l.machine_id
LEFT JOIN customers c ON c.id = m.customer_id
WHERE l.machine_id = '%s'
ORDER BY l.id DESC, f.feature""" % safe
        self.preset_combo.set("")
        self.sql_text.delete("1.0", "end")
        self.sql_text.insert("1.0", sql)
        self.execute()
        if self.status.cget("text").startswith("返回"):
            self.status.configure(
                text="机器 %s ｜ 发证记录（签发时间 ≠ 激活时间）" % machine_id)

    def execute(self, _event=None):
        sql = self.sql_text.get("1.0", "end").strip()
        if not sql:
            return
        first = sql.lstrip("( \t\r\n").split(" ", 1)[0].lower()
        first = first.split("(", 1)[0]
        if first not in ("select", "pragma", "explain"):
            self.status.configure(
                text="只允许查询（SELECT）；增删改已禁用", foreground="#b00000")
            return
        columns, rows, count, error = 记录.run_sql(sql)
        if error:
            self.status.configure(text="出错：%s" % error, foreground="#b00000")
            return
        self._show(columns, rows, "返回 %d 行" % count)

    @staticmethod
    def _openpyxl():
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font
            return Workbook, Font
        except ImportError:
            return None, None

    @staticmethod
    def _fill_sheet(sheet, columns, rows, headers, Font):
        sheet.append([headers.get(column, column) for column in columns])
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for row in rows:
            sheet.append(["" if value is None else value for value in row])
        for index, column in enumerate(columns, 1):
            values = [str(headers.get(column, column))]
            for row in rows[:200]:
                if index - 1 < len(row):
                    values.append(str(row[index - 1]))
            width = min(60, max(8, max(len(value) for value in values) + 2))
            letter = sheet.cell(row=1, column=index).column_letter
            sheet.column_dimensions[letter].width = width
        sheet.freeze_panes = "A2"

    def export_filtered(self):
        """把当前查询结果导出成 .xlsx。"""
        if not self.last_columns:
            messagebox.showinfo("没有数据", "先执行一条查询，再把结果导出。")
            return
        path = filedialog.asksaveasfilename(
            title="导出筛选结果", defaultextension=".xlsx",
            filetypes=[("Excel 工作簿", "*.xlsx")],
            initialfile="筛选结果.xlsx")
        if not path:
            return
        Workbook, Font = self._openpyxl()
        if Workbook is None:
            messagebox.showerror("缺少 openpyxl",
                                 "请先安装：\npython -m pip install openpyxl")
            return
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "筛选结果"
        self._fill_sheet(sheet, self.last_columns, self.last_rows, {}, Font)
        try:
            workbook.save(path)
        except Exception as error:
            messagebox.showerror("导出失败", str(error))
            return
        self.status.configure(text="已导出筛选结果：%s" % os.path.basename(path),
                              foreground="#0a5a0a")

    def export_all(self):
        """把整个数据库导出成一个多 Sheet 的 .xlsx。"""
        path = filedialog.asksaveasfilename(
            title="导出整个数据库", defaultextension=".xlsx",
            filetypes=[("Excel 工作簿", "*.xlsx")],
            initialfile="发证数据库.xlsx")
        if not path:
            return
        Workbook, Font = self._openpyxl()
        if Workbook is None:
            messagebox.showerror("缺少 openpyxl",
                                 "请先安装：\npython -m pip install openpyxl")
            return
        workbook = Workbook()
        info = workbook.active
        info.title = "说明"
        info.append(["导出时间", time.strftime("%Y-%m-%d %H:%M:%S")])
        info.append(["数据库", os.path.abspath(记录.DB_PATH)])
        info.append([])
        info.append(["表", "行数"])
        for cell in info[4]:
            cell.font = Font(bold=True)

        tables = [
            ("licenses", "授权",
             "SELECT id, serial, product, product_name, machine_id, identity,"
             " kind, date(issued_at,'unixepoch','localtime') AS issued_date,"
             " date(expires_at,'unixepoch','localtime') AS expires_date,"
             " token, created_at FROM licenses",
             {"id": "ID", "serial": "授权编号", "product": "产品标识",
              "product_name": "产品名称", "machine_id": "客户机器标识",
              "identity": "身份码", "kind": "类型",
              "issued_date": "签发日期", "expires_date": "到期日期",
              "token": "授权码", "created_at": "入库时间"}),
            ("license_features", "授权功能",
             "SELECT id, license_id, feature, days,"
             " date(expires_at,'unixepoch','localtime') AS expires_date"
             " FROM license_features",
             {"id": "ID", "license_id": "授权ID", "feature": "功能",
              "days": "天数", "expires_date": "到期日期"}),
            ("customers", "客户",
             "SELECT * FROM customers",
             {"id": "ID", "name": "姓名", "contact": "联系方式",
              "company": "公司", "note": "备注",
              "created_at": "创建时间", "updated_at": "更新时间"}),
            ("customer_machines", "客户机器",
             "SELECT * FROM customer_machines",
             {"machine_id": "客户机器标识", "customer_id": "客户ID",
              "first_seen": "首次登记", "last_seen": "最近见到"}),
        ]
        for table, title, sql, headers in tables:
            columns, rows, count, error = 记录.run_sql(sql)
            if error:
                messagebox.showerror("导出失败", "%s：%s" % (table, error))
                return
            sheet = workbook.create_sheet(title)
            self._fill_sheet(sheet, columns, rows, headers, Font)
            info.append([title, count])

        schema_sheet = workbook.create_sheet("表结构")
        columns, rows, _count, error = 记录.run_sql(
            "SELECT name AS 表名, sql AS 建表语句 FROM sqlite_master"
            " WHERE type = 'table' ORDER BY name")
        if not error:
            self._fill_sheet(schema_sheet, columns, rows, {}, Font)
        try:
            workbook.save(path)
        except Exception as error:
            messagebox.showerror("导出失败", str(error))
            return
        self.status.configure(text="已导出整库：%s" % os.path.basename(path),
                              foreground="#0a5a0a")

    def _wheel_tree(self, event):
        self.tree.yview_scroll(int(-event.delta / 120), "units")
        return "break"

    def _shift_wheel(self, event):
        self.tree.xview_scroll(int(-event.delta / 120), "units")
        return "break"

    def _show_detail(self, _event=None):
        """把选中行的完整内容显示在下方详情框里，自动换行。"""
        selection = self.tree.selection()
        if not selection:
            return
        item = selection[0]
        index = self.tree.index(item)
        columns = self.last_columns or []
        if 0 <= index < len(self.last_rows):
            row = self.last_rows[index]
        else:
            row = list(self.tree.item(item, "values"))
        lines = []
        for column, value in zip(columns, row):
            text = "" if value is None else str(value)
            if column in ("建表语句", "sql", "SQL"):
                text = self._format_sql(text)
            lines.append("%s: %s" % (column, text))
        self.detail_text.configure(state="normal")
        self.detail_text.delete("1.0", "end")
        self.detail_text.insert("1.0", "\n".join(lines))
        self.detail_text.configure(state="disabled")

    @staticmethod
    def _format_sql(text):
        """单行建表语句排成多行；已经有多行的保持原样。"""
        if "\n" in text:
            return text
        return (text.replace("(", "(\n  ")
                    .replace(", ", ",\n  ")
                    .replace(")", "\n)"))

    def _show_cell(self, event):
        """双击单元格：完整内容弹窗显示，方便看长 SQL。"""
        item = self.tree.identify_row(event.y)
        column = self.tree.identify_column(event.x)
        if not item or not column:
            return
        try:
            index = int(column[1:]) - 1
        except ValueError:
            return
        values = self.tree.item(item, "values")
        if index < 0 or index >= len(values):
            return
        text = values[index]
        if not text:
            return
        window = tk.Toplevel(self)
        apply_window_icon(window)
        window.title("单元格内容")
        window.geometry("720x420")
        box = tk.Text(window, wrap="word")
        box.insert("1.0", text)
        box.configure(state="disabled")
        box.pack(fill="both", expand=True, padx=10, pady=(10, 4))
        bar = ttk.Frame(window)
        bar.pack(fill="x", padx=10, pady=(0, 10))

        def copy_text():
            window.clipboard_clear()
            window.clipboard_append(text)

        ttk.Button(bar, text="复制", command=copy_text).pack(side="left")
        ttk.Button(bar, text="关闭", command=window.destroy).pack(side="right")

    def _show(self, columns, rows, text):
        self.last_columns = list(columns)
        self.last_rows = [list(row) for row in rows]
        self.tree.delete(*self.tree.get_children())
        self.tree.configure(columns=columns)
        font = tkfont.nametofont("TkDefaultFont")

        def flatten(value):
            # Treeview 单元格不能多行；把换行/连续空白压成单个空格，避免行高错乱
            return " ".join(("" if value is None else str(value)).split())

        widths = []
        for index, column in enumerate(columns):
            longest = font.measure(str(column))
            for row in rows[:200]:
                longest = max(longest, font.measure(flatten(row[index])))
            widths.append(min(700, max(90, longest + 28)))
        if sum(widths) > 900:          # 总宽压到窗口内，超长内容双击看全文
            scale = 900.0 / sum(widths)
            widths = [max(70, int(width * scale)) for width in widths]
        for column, width in zip(columns, widths):
            self.tree.heading(column, text=column)
            self.tree.column(column, width=width, anchor="w", stretch=False)
        for row in rows:
            self.tree.insert("", "end", values=[flatten(value) for value in row])
        self.status.configure(text=text, foreground="#555")
        self.status.configure(text=text, foreground="#555")

BASE_WINDOW = TkinterDnD.Tk if TkinterDnD is not None else tk.Tk


class App(BASE_WINDOW):
    def __init__(self):
        super().__init__()
        apply_window_icon(self)
        global _ACTIVE_APP
        _ACTIVE_APP = self
        self.title("一机一码授权工具（GUI）")
        self.minsize(760, 540)
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)
        self.mode_var = tk.StringVar(value="python")
        self.pack_host = ttk.Frame(self.notebook)
        self.pack_tab = PackTab(self.pack_host)
        self.csharp_tab = CSharpPackTab(self.pack_host)
        self.pack_tab.pack(fill="both", expand=True)
        self.issue_tab = IssueTab(self.notebook, self.query_machine_records)
        记录.init()
        test_rows = 记录.run_sql(
            "SELECT count(*) FROM customers"
            " WHERE note LIKE '测试案例%'")[1]
        has_test = bool(test_rows and test_rows[0][0])
        self.test_var = tk.BooleanVar(value=has_test)
        self.db_tab = DatabaseTab(self.notebook, self.test_var,
                                  self.toggle_test_data)
        self.sample_host = ttk.Frame(self.notebook)
        self.sample_tab = PythonSampleTab(self.sample_host)
        self.csharp_sample_tab = CSharpSampleTab(self.sample_host)
        self.sample_tab.pack(fill="both", expand=True)
        self.customer_tab = CustomerTab(self.notebook, self.test_var,
                                        self.toggle_test_data)
        self.topmost_var = tk.BooleanVar(value=False)
        self.settings_tab = SettingsTab(self.notebook, self.mode_var,
                                        self.apply_mode,
                                        self.topmost_var,
                                        self.apply_topmost)
        self.notebook.add(self.pack_host, text="① Python 加壳")
        self.notebook.add(self.issue_tab, text="② 发证")
        self.notebook.add(self.db_tab, text="③ 数据库")
        self.notebook.add(self.customer_tab, text="④ 客户")
        self.notebook.add(self.sample_host, text="⑤ 生成 Python 测试代码")
        self.notebook.add(self.settings_tab, text="⑥ 设置")
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        if has_test:
            labels = [item[0] for item in self.db_tab.PRESETS]
            label = "客户列表（含机器数）"
            if label in labels:
                self.db_tab.preset_combo.current(labels.index(label))
                self.db_tab._apply_preset()
        self.issue_tab.refresh_products()
        self._fix_tree_rows()
        self._fit_to_screen()
        self._last_normal_geometry = self.geometry()
        self._load_window_settings()
        self.after(120, lambda: apply_window_icon(self))
        self.bind("<Configure>", self._track_window_geometry)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    SETTINGS_FILE = os.path.join(TOOL_DIR, "界面设置.json")

    def _track_window_geometry(self, event):
        if event.widget is self and self.state() == "normal":
            self._last_normal_geometry = self.geometry()

    def _load_window_settings(self):
        try:
            with open(self.SETTINGS_FILE, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        geometry = data.get("geometry")
        if isinstance(geometry, str):
            self._apply_saved_geometry(geometry)
            self.update_idletasks()
            self._last_normal_geometry = self.geometry()
        mode = data.get("mode")
        if mode in ("python", "csharp"):
            self.mode_var.set(mode)
            self.apply_mode()
        topmost = data.get("topmost")
        if isinstance(topmost, bool):
            self.topmost_var.set(topmost)
        self._apply_topmost()
        if data.get("zoomed"):
            self.after(80, lambda: self.state("zoomed"))

    def _apply_saved_geometry(self, geometry):
        match = re.match(r"^(\d+)x(\d+)([+-]\d+)([+-]\d+)$", geometry)
        if not match:
            return
        width, height, x, y = (int(value) for value in match.groups())
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        width = min(max(width, 760), screen_width - 40)
        height = min(max(height, 540), screen_height - 40)
        x = max(0, min(x, screen_width - width))
        y = max(0, min(y, screen_height - height))
        self.geometry("%dx%d+%d+%d" % (width, height, x, y))

    def _on_close(self):
        global _ACTIVE_APP
        # 系统时间测试工具可能改过时间；关闭主程序前先尝试恢复。
        try:
            import 系统时间测试工具
            if not 系统时间测试工具.restore_if_changed():
                if not messagebox.askyesno(
                        "恢复系统时间失败",
                        "测试工具改过系统时间，但自动恢复失败。\n\n"
                        "可能是权限不足。仍然关闭主程序吗？\n"
                        "关闭后请手动恢复系统时间。", parent=self):
                    return
        except Exception:
            pass
        self._save_window_settings()
        if _ACTIVE_APP is self:
            _ACTIVE_APP = None
        self.destroy()

    def _save_window_settings(self):
        geometry = (self.geometry() if self.state() == "normal"
                    else self._last_normal_geometry or self.geometry())
        data = {"geometry": geometry, "zoomed": self.state() == "zoomed",
                "mode": self.mode_var.get(),
                "topmost": bool(self.topmost_var.get())}
        try:
            with open(self.SETTINGS_FILE, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def _apply_topmost(self):
        try:
            self.attributes("-topmost", bool(self.topmost_var.get()))
        except tk.TclError:
            pass

    def apply_topmost(self):
        self._apply_topmost()
        self._save_window_settings()

    def apply_mode(self):
        """切换 Python / C# 加壳：第一个和第五个页签跟着切。"""
        csharp = self.mode_var.get() == "csharp"
        self.pack_tab.pack_forget()
        self.csharp_tab.pack_forget()
        self.sample_tab.pack_forget()
        self.csharp_sample_tab.pack_forget()
        if csharp:
            self.csharp_tab.pack(fill="both", expand=True)
            self.csharp_sample_tab.pack(fill="both", expand=True)
            self.notebook.tab(self.pack_host, text="① C# 加壳")
            self.notebook.tab(self.sample_host, text="⑤ 生成 C# 测试代码")
        else:
            self.pack_tab.pack(fill="both", expand=True)
            self.sample_tab.pack(fill="both", expand=True)
            self.notebook.tab(self.pack_host, text="① Python 加壳")
            self.notebook.tab(self.sample_host, text="⑤ 生成 Python 测试代码")
        self.update_idletasks()

    def query_machine_records(self, machine_id):
        """从发证页跳到数据库页，按机器执行一次普通查询。"""
        self.notebook.select(self.db_tab)
        self.db_tab.query_machine(machine_id)

    def _on_tab_changed(self, _event=None):
        """切到发证页时自动刷新产品列表（加壳后新登记的产品立刻可选）。"""
        try:
            current = self.nametowidget(self.notebook.select())
        except Exception:
            return
        if current is self.issue_tab:
            self.issue_tab.refresh_products(force=False)
        if current is self.customer_tab:
            self.customer_tab.refresh()

    def toggle_test_data(self):
        """勾选：补齐 100 个测试客户；取消：删除测试客户。"""
        if self.test_var.get():
            记录.seed_test_customers(100)
        else:
            if not messagebox.askyesno(
                    "删除测试案例",
                    "取消勾选会删除自动生成的测试客户（真实客户不受影响）。继续吗？"):
                self.test_var.set(True)
                return
            记录.clear_test_customers()
        if hasattr(self, "customer_tab"):
            self.customer_tab.refresh()
        if hasattr(self, "db_tab"):
            label = ("客户列表（含机器数）" if self.test_var.get()
                     else "最近 50 条授权")
            labels = [item[0] for item in self.db_tab.PRESETS]
            if label in labels:
                self.db_tab.preset_combo.current(labels.index(label))
                self.db_tab._apply_preset()
            else:
                self.db_tab.execute()

    def _fix_tree_rows(self):
        """高 DPI 下 Treeview 的行高不会自动缩放，会挤在一起；按字体重新算。"""
        style = ttk.Style(self)
        font = tkfont.nametofont("TkDefaultFont")
        style.configure("Treeview", rowheight=font.metrics("linespace") + 8)
        style.configure("Treeview.Heading", font=font)

    def _fit_to_screen(self):
        """按内容需求定大小，并夹到屏幕范围内；避免高 DPI 下被截断。"""
        self.update_idletasks()
        width = min(max(self.winfo_reqwidth(), 900), self.winfo_screenwidth() - 40)
        height = min(max(self.winfo_reqheight(), 640), self.winfo_screenheight() - 40)
        self.geometry("%dx%d+0+0" % (width, height))


if __name__ == "__main__":
    set_app_user_model_id()
    App().mainloop()
