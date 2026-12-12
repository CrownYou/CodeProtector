# -*- coding: utf-8 -*-
"""授权核心：产品信息、设备、授权状态、门口窗口。

启动器（启动器.py）和授权查看器（授权查看.pyw）共用这一份：
    - 公钥只在这里写死一次（打包时替换 PUBLIC_KEY_PEM）；
    - 产品名以厂家签名的"产品声明"为准；
    - 授权的验签/机器绑定/产品校验都由 licensing.Device 完成。
"""
import json
import os
import sys
import time
import importlib
import tkinter as tk
from tkinter import messagebox, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
# 原则：只操作自己所在目录里的东西，绝不向上翻别人的文件夹。
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from licensing import Device  # noqa: E402
from licensing import token as tokenlib  # noqa: E402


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

CONFIG_PATH = os.path.join(HERE, "配置.json")
MODULE_DIR = os.path.join(HERE, "mod")
WINDOW_ICON = os.path.join(HERE, "图标.ico")

# 信任锚：公钥在打包时写死进这份源码，不再作为单独的 公钥.pem 文件发布。
PUBLIC_KEY_PEM = None


def _load_json(path, what):
    if not os.path.exists(path):
        messagebox.showerror("缺少文件", "构建目录里没有 %s。\n请重新加壳。\n\n%s"
                             % (what, path))
        raise SystemExit(1)
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


CONFIG = _load_json(CONFIG_PATH, "配置.json")
PRODUCT = CONFIG.get("product", "sandbox")
TITLE = CONFIG.get("title") or PRODUCT
CONTACT = str(CONFIG.get("contact") or "").strip()
FEATURE_INFO = CONFIG.get("feature_info")
if not isinstance(FEATURE_INFO, dict):
    FEATURE_INFO = {}
if not FEATURE_INFO:
    try:
        with open(os.path.join(HERE, "功能清单.json"), "r",
                  encoding="utf-8") as _handle:
            _catalog = json.load(_handle)
        if isinstance(_catalog.get("features"), dict):
            FEATURE_INFO = _catalog["features"]
    except (OSError, ValueError, TypeError):
        FEATURE_INFO = {}

# 名字以厂家签名的"产品声明"为准；声明缺失/验不过才退回配置里的标题
CERTIFICATE = CONFIG.get("certificate")
if CERTIFICATE:
    try:
        claims = tokenlib.verify_statement(CERTIFICATE, PUBLIC_KEY_PEM)
        if claims.get("prod") == PRODUCT and claims.get("title"):
            TITLE = str(claims["title"])
    except tokenlib.LicenseError:
        pass

DATA_DIR = os.path.join(HERE, "授权", PRODUCT)
DEVICE = Device(PRODUCT, PUBLIC_KEY_PEM, root=DATA_DIR)


def format_date(timestamp):
    return time.strftime("%Y-%m-%d", time.localtime(timestamp))


def feature_name(code):
    item = FEATURE_INFO.get(code) or {}
    return str(item.get("name") or code)


def feature_description(code):
    item = FEATURE_INFO.get(code) or {}
    return str(item.get("description") or "")


def apply_window_icon(window):
    """把打包时附带的图标应用到窗口左上角。"""
    if not os.path.isfile(WINDOW_ICON):
        return
    try:
        window.iconbitmap(WINDOW_ICON)
    except tk.TclError:
        pass
    try:
        window.iconbitmap(default=WINDOW_ICON)
    except tk.TclError:
        pass


def refresh_identity_file():
    """每次启动都把身份码刷新一份：里面带着"现在有哪些功能、各到什么时候"。"""
    try:
        identity = DEVICE.request_code()
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(os.path.join(DATA_DIR, "身份码.txt"), "w", encoding="utf-8") as handle:
            handle.write(identity)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# 状态 / 功能
# --------------------------------------------------------------------------- #
def feature_codes():
    """程序里实际带了的收费功能代号：core + mod/*.bin。"""
    codes = ["core"]
    if os.path.isdir(MODULE_DIR):
        for name in sorted(os.listdir(MODULE_DIR)):
            if name.endswith(".bin") and name[:-4] not in ("main", "core"):
                codes.append(name[:-4])
    return codes


def feature_rows(status):
    """每个功能的状态：已开通（剩 N 天）/ 已过期 / 未开通。"""
    rows = []
    entitlement = status.get("entitlement") if status.get("ok") else None
    entitled = {name for name in entitlement.features if name != "core"} if entitlement else set()
    available = set(feature_codes()) - {"core"}
    codes = sorted(available | entitled)
    now = float(status.get("now") or time.time())
    for code in codes:
        if entitlement and code in entitled:
            if code not in available:
                rows.append({"code": code, "name": feature_name(code),
                             "description": feature_description(code),
                             "state": "retired", "text": "已下线"})
                continue
            expiry = int(entitlement.feature_expiry(code) or entitlement.expires_at)
            if expiry <= now:
                rows.append({"code": code, "name": feature_name(code),
                             "description": feature_description(code),
                             "state": "expired",
                             "text": "已过期（%s）" % format_date(expiry)})
            elif expiry - now > 20 * 365 * 86400:
                rows.append({"code": code, "name": feature_name(code),
                             "description": feature_description(code),
                             "state": "ok", "text": "长期有效"})
            else:
                days = max(1, int((expiry - now + 86399) // 86400))
                rows.append({"code": code, "name": feature_name(code),
                             "description": feature_description(code),
                             "state": "ok",
                             "text": "剩 %d 天（%s 到期）" % (days, format_date(expiry))})
        else:
            rows.append({"code": code, "name": feature_name(code),
                         "description": feature_description(code),
                         "state": "missing", "text": "未开通"})
    return rows


def status_line(status):
    warning = status.get("clock_warning") or ""
    now = float(status.get("now") or time.time())
    if not status.get("ok"):
        if status.get("revoked"):
            message = status.get("message", "")
            text = message if message.startswith("已封禁") else "已封禁：" + message
        else:
            text = "未激活：%s" % status.get("message", "")
    else:
        entitlement = status["entitlement"]
        kind = "试用" if entitlement.is_trial else "正式"
        if entitlement.is_permanent(now):
            text = "已激活（%s授权，长期有效）" % kind
        else:
            text = "已激活（%s授权）｜整份授权 %s 到期" % (
                kind, format_date(entitlement.expires_at))
    return ("⚠ %s\n%s" % (warning, text)) if warning else text


def _paid_features(entitlement):
    """core 是免费基础功能，不在授权列表里展示。"""
    return [name for name in entitlement.features if name != "core"]


def describe_entitlement(entitlement, now=None):
    names = _paid_features(entitlement)
    lines = ["功能：%s" % ("、".join(names) if names else "（无收费功能）"), ""]
    now = time.time() if now is None else now
    for name in names:
        expiry = entitlement.feature_expiry(name)
        if expiry is None:
            lines.append("  %s：未包含" % feature_name(name))
            continue
        if not entitlement.has(name, now=now):
            lines.append("  %s：已过期" % feature_name(name))
            continue
        if expiry - now > 20 * 365 * 86400:
            lines.append("  %s：永久" % feature_name(name))
        else:
            days = max(0, int((expiry - now + 86399) // 86400))
            lines.append("  %s：%d 天" % (feature_name(name), days))
    lines.append("")
    lines.append("序列号：%s" % entitlement.serial)
    return "\n".join(lines)


STATE_COLORS = {"ok": "#0a5a0a", "expired": "#b00000",
                "missing": "#777777", "retired": "#8a5a00"}


# --------------------------------------------------------------------------- #
# 门口：没激活时用
# --------------------------------------------------------------------------- #
def gate_window(status):
    """没激活时的窗口。返回 True 表示继续进程序。"""
    refresh_identity_file()
    identity = DEVICE.request_code()

    result = {"go": False}
    root = tk.Tk()
    apply_window_icon(root)
    root.title("%s - 激活" % TITLE)
    root.minsize(560, 460)

    tk.Label(root, text="%s 还没有激活" % TITLE,
             font=("Microsoft YaHei", 15, "bold")).pack(pady=(16, 2))
    tk.Label(root, text="免费功能可以直接体验；收费功能需要授权码。",
             fg="#555").pack()
    if CONTACT:
        tk.Label(root, text="您联系厂家的方式：%s" % CONTACT,
                 fg="#005aa0").pack(pady=(4, 0))

    box = tk.Frame(root)
    box.pack(fill="both", expand=True, padx=18, pady=10)

    tk.Label(box, text="身份码（复制这一串发给厂商）：", anchor="w").pack(fill="x")
    identity_text = tk.Text(box, height=5, wrap="char", font=("Consolas", 9))
    identity_text.insert("1.0", identity)
    identity_text.configure(state="disabled")
    identity_text.pack(fill="x", pady=(4, 6))

    def copy_identity():
        root.clipboard_clear()
        root.clipboard_append(identity)
        messagebox.showinfo("已复制", "身份码已经复制到剪贴板。", parent=root)

    tk.Button(box, text="复制身份码", command=copy_identity).pack(anchor="e")

    tk.Label(box, text="粘贴授权码：", anchor="w").pack(fill="x", pady=(12, 0))
    code_text = tk.Text(box, height=6, wrap="char", font=("Consolas", 9))
    code_text.pack(fill="x", pady=(4, 6))

    def paste_token():
        try:
            text = root.clipboard_get()
        except tk.TclError:
            hint.configure(text="剪贴板里没有文本。")
            return
        code_text.delete("1.0", "end")
        code_text.insert("1.0", text.strip())
        hint.configure(text="已粘贴授权码。")

    tk.Button(box, text="粘贴", command=paste_token).pack(anchor="e")

    hint = tk.Label(box, text=str(status.get("message", "")), fg="#b00000", anchor="w")
    hint.pack(fill="x")

    buttons = tk.Frame(root)
    buttons.pack(fill="x", padx=18, pady=(0, 16))

    def try_activate():
        code = code_text.get("1.0", "end").strip()
        if not code:
            hint.configure(text="先把授权码粘贴进来。")
            return
        try:
            entitlement = DEVICE.activate(code)
        except tokenlib.LicenseError as error:
            hint.configure(text="激活失败：%s" % error)
            return
        messagebox.showinfo("激活成功", describe_entitlement(entitlement),
                            parent=root)
        result["go"] = True
        root.destroy()

    def try_free():
        result["go"] = True
        root.destroy()

    def quit_app():
        result["go"] = False
        root.destroy()

    tk.Button(buttons, text="激活", width=12, command=try_activate).pack(side="left")
    tk.Button(buttons, text="不激活，只体验免费功能", width=24,
              command=try_free).pack(side="left", padx=10)
    tk.Button(buttons, text="退出", width=10, command=quit_app).pack(side="right")

    root.protocol("WM_DELETE_WINDOW", quit_app)
    root.update_idletasks()
    width = min(max(root.winfo_reqwidth(), 620), root.winfo_screenwidth() - 80)
    height = min(max(root.winfo_reqheight(), 560), root.winfo_screenheight() - 80)
    root.geometry("%dx%d+40+40" % (width, height))
    root.mainloop()
    return result["go"]


# --------------------------------------------------------------------------- #
# 授权状态窗口：已激活后随时查看 / 继续激活
# --------------------------------------------------------------------------- #
def _qt_binding(parent):
    """返回当前宿主使用的 Qt 绑定；不是 Qt 程序时返回 None。"""
    names = ("PySide6", "PyQt6", "PySide2", "PyQt5")
    if parent is not None:
        # 父窗口来自哪个绑定，只探测那个绑定，避免同时加载 PyQt/PySide。
        module_name = type(parent).__module__.split(".", 1)[0]
        if module_name in names:
            names = (module_name,)
    for name in names:
        # 父窗口来自哪个绑定，那个绑定一定已经加载；Tk 宿主不要额外导入 Qt
        if parent is not None and name not in sys.modules:
            continue
        try:
            widgets = importlib.import_module(name + ".QtWidgets")
            qtcore = importlib.import_module(name + ".QtCore")
            qtgui = importlib.import_module(name + ".QtGui")
        except Exception:
            continue
        if parent is not None:
            if isinstance(parent, widgets.QWidget):
                return name, widgets, qtcore, qtgui
        elif widgets.QApplication.instance() is not None:
            return name, widgets, qtcore, qtgui
    return None


def show_license_dialog(parent=None):
    """在业务程序里打开授权状态/续期窗口。

    parent 传 Tk 窗口时用 Toplevel；传 PyQt/PySide 的 QWidget 时用 Qt 对话框。
    不传 parent 时：Qt 程序若已有 QApplication 就用 Qt，否则用独立 Tk 窗口。
    返回 True 表示本次发生了激活/续期。
    """
    binding = _qt_binding(parent)
    if binding is not None:
        return _show_license_qt(parent, binding)
    return _show_license_tk(parent)


def license_window():
    """独立查看器入口：保持 授权查看.pyw 的原有调用方式。"""
    return show_license_dialog(None)


def _show_license_tk(parent=None):
    refresh_identity_file()
    identity = DEVICE.request_code()
    result = {"changed": False}

    if parent is None:
        parent = getattr(tk, "_default_root", None)
    owner = None
    if parent is not None and hasattr(parent, "winfo_toplevel"):
        try:
            owner = parent.winfo_toplevel()
        except tk.TclError:
            owner = None
    if parent is None or not hasattr(parent, "winfo_toplevel"):
        window = tk.Tk()
        owns_root = True
    else:
        try:
            window = tk.Toplevel(parent)
            owns_root = False
        except tk.TclError:
            window = tk.Tk()
            owns_root = True
            owner = None

    apply_window_icon(window)
    window.title("%s - 授权状态" % TITLE)
    window.minsize(560, 480)
    if owner is not None:
        try:
            window.transient(owner)
        except tk.TclError:
            pass

    tk.Label(window, text=TITLE, font=("Microsoft YaHei", 15, "bold")).pack(pady=(16, 2))
    if CONTACT:
        tk.Label(window, text="您联系厂家的方式：%s" % CONTACT,
                 fg="#005aa0").pack()
    info = tk.Label(window, text="", fg="#333", anchor="w", justify="left")
    info.pack(fill="x", padx=18)

    featurebox = tk.LabelFrame(window, text="功能", padx=8, pady=6)
    featurebox.pack(fill="both", expand=True, padx=18, pady=(8, 6))

    table_frame = tk.Frame(featurebox)
    table_frame.pack(fill="both", expand=True)
    table_frame.columnconfigure(0, weight=1)
    table_frame.rowconfigure(0, weight=1)
    columns = ("name", "description", "status")
    style = ttk.Style(window)
    style.configure("License.Treeview", rowheight=30,
                    font=("Microsoft YaHei", 10))
    feature_tree = ttk.Treeview(
        table_frame, columns=columns, show="headings", height=8,
        selectmode="browse", style="License.Treeview")
    feature_tree.heading("name", text="功能")
    feature_tree.heading("description", text="说明")
    feature_tree.heading("status", text="状态")
    feature_tree.column("name", width=260, minwidth=180, stretch=False)
    feature_tree.column("description", width=400, minwidth=220, stretch=False)
    feature_tree.column("status", width=440, minwidth=320, stretch=False)
    for state, color in STATE_COLORS.items():
        feature_tree.tag_configure(state, foreground=color)
    feature_tree.grid(row=0, column=0, sticky="nsew")
    feature_scroll = ttk.Scrollbar(
        table_frame, orient="vertical", command=feature_tree.yview)
    feature_scroll.grid(row=0, column=1, sticky="ns")
    feature_hscroll = ttk.Scrollbar(
        table_frame, orient="horizontal", command=feature_tree.xview)
    feature_hscroll.grid(row=1, column=0, sticky="ew")
    feature_tree.configure(yscrollcommand=feature_scroll.set,
                           xscrollcommand=feature_hscroll.set)
    feature_note = tk.Label(featurebox, text="", fg="#666", anchor="w",
                            justify="left", wraplength=720)
    feature_note.pack(fill="x", pady=(6, 0))

    def refresh():
        status = DEVICE.status()
        info.configure(text=status_line(status))
        for item in feature_tree.get_children():
            feature_tree.delete(item)
        rows = feature_rows(status)
        for row in rows:
            name = row["name"]
            if name != row["code"]:
                name = "%s（%s）" % (name, row["code"])
            feature_tree.insert(
                "", "end", values=(name, row.get("description", ""),
                                   row["text"]), tags=(row["state"],))
        notes = []
        if any(row["state"] == "missing" for row in rows):
            notes.append("如需开通这些功能，把下面的身份码发给厂家。")
        if any(row["state"] == "retired" for row in rows):
            notes.append("已下线：新版本里已经没有这个功能，授权到期后自然失效。")
        feature_note.configure(text="\n".join(notes))

    refresh()

    box = tk.Frame(window)
    box.pack(fill="both", expand=True, padx=18, pady=(0, 6))
    tk.Label(box, text="身份码（要加买功能，把这一串发给厂商）：", anchor="w").pack(fill="x")
    identity_text = tk.Text(box, height=4, wrap="char", font=("Consolas", 9))
    identity_text.insert("1.0", identity)
    identity_text.configure(state="disabled")
    identity_text.pack(fill="x", pady=(4, 4))

    def copy_identity():
        try:
            window.clipboard_clear()
            window.clipboard_append(identity)
        except tk.TclError:
            pass
        messagebox.showinfo("已复制", "身份码已经复制到剪贴板。", parent=window)

    tk.Button(box, text="复制身份码", command=copy_identity).pack(anchor="e")

    tk.Label(box, text="粘贴新的授权码：", anchor="w").pack(fill="x", pady=(10, 0))
    code_text = tk.Text(box, height=5, wrap="char", font=("Consolas", 9))
    code_text.pack(fill="x", pady=(4, 4))

    hint = tk.Label(box, text="", fg="#b00000", anchor="w")
    hint.pack(fill="x")

    def paste_token():
        try:
            text = window.clipboard_get()
        except tk.TclError:
            hint.configure(text="剪贴板里没有文本。")
            return
        code_text.delete("1.0", "end")
        code_text.insert("1.0", text.strip())
        hint.configure(text="已粘贴授权码。")

    tk.Button(box, text="粘贴", command=paste_token).pack(anchor="e")

    buttons = tk.Frame(window)
    buttons.pack(fill="x", padx=18, pady=(0, 14))

    def try_activate():
        code = code_text.get("1.0", "end").strip()
        if not code:
            hint.configure(text="先把授权码粘贴进来。")
            return
        try:
            entitlement = DEVICE.activate(code)
        except tokenlib.LicenseError as error:
            hint.configure(text="激活失败：%s" % error)
            return
        result["changed"] = True
        hint.configure(text="")
        code_text.delete("1.0", "end")
        messagebox.showinfo(
            "激活成功",
            describe_entitlement(entitlement) + "\n\n业务功能已经刷新，无需重启。",
            parent=window)
        refresh()

    def close_dialog():
        try:
            window.destroy()
        except tk.TclError:
            pass

    tk.Button(buttons, text="激活", width=12, command=try_activate).pack(side="left")
    tk.Button(buttons, text="关闭", width=10, command=close_dialog).pack(side="right")

    window.protocol("WM_DELETE_WINDOW", close_dialog)
    window.update_idletasks()
    if owns_root:
        width = min(max(window.winfo_reqwidth(), 620), window.winfo_screenwidth() - 80)
        height = min(max(window.winfo_reqheight(), 600), window.winfo_screenheight() - 80)
        window.geometry("%dx%d+40+40" % (width, height))
        window.mainloop()
    else:
        try:
            window.grab_set()
        except tk.TclError:
            pass
        window.focus_set()
        window.wait_window()
    return result["changed"]


def _show_license_qt(parent, binding):
    _name, widgets, qtcore, qtgui = binding
    refresh_identity_file()
    identity = DEVICE.request_code()

    class LicenseDialog(widgets.QDialog):
        def __init__(self):
            super().__init__(parent)
            self.changed = False
            self.setWindowTitle("%s - 授权状态" % TITLE)
            self.setMinimumSize(700, 620)
            self.setModal(True)
            if os.path.isfile(WINDOW_ICON):
                self.setWindowIcon(qtgui.QIcon(WINDOW_ICON))

            outer = widgets.QVBoxLayout(self)
            title = widgets.QLabel(TITLE)
            title.setStyleSheet("font-size: 18px; font-weight: bold;")
            outer.addWidget(title)
            if CONTACT:
                contact = widgets.QLabel("您联系厂家的方式：%s" % CONTACT)
                contact.setStyleSheet("color: #005aa0;")
                outer.addWidget(contact)

            self.info = widgets.QLabel("")
            self.info.setWordWrap(True)
            outer.addWidget(self.info)

            group = widgets.QGroupBox("功能")
            group_layout = widgets.QVBoxLayout(group)
            self.feature_layout = group_layout
            outer.addWidget(group, 1)

            outer.addWidget(widgets.QLabel("身份码（要加买功能，把这一串发给厂商）："))
            self.identity = widgets.QPlainTextEdit()
            self.identity.setReadOnly(True)
            self.identity.setPlainText(identity)
            self.identity.setMaximumHeight(86)
            self.identity.setFont(qtgui.QFont("Consolas", 9))
            outer.addWidget(self.identity)

            copy = widgets.QPushButton("复制身份码")
            copy.clicked.connect(self.copy_identity)
            row = widgets.QHBoxLayout()
            row.addStretch(1)
            row.addWidget(copy)
            outer.addLayout(row)

            outer.addWidget(widgets.QLabel("粘贴新的授权码："))
            self.token = widgets.QPlainTextEdit()
            self.token.setMaximumHeight(100)
            self.token.setFont(qtgui.QFont("Consolas", 9))
            outer.addWidget(self.token)

            paste = widgets.QPushButton("粘贴")
            paste.clicked.connect(self.paste_token)
            row2 = widgets.QHBoxLayout()
            row2.addStretch(1)
            row2.addWidget(paste)
            outer.addLayout(row2)

            self.hint = widgets.QLabel("")
            self.hint.setStyleSheet("color: #b00000;")
            self.hint.setWordWrap(True)
            outer.addWidget(self.hint)

            buttons = widgets.QHBoxLayout()
            activate = widgets.QPushButton("激活")
            activate.clicked.connect(self.activate)
            close = widgets.QPushButton("关闭")
            close.clicked.connect(self.close)
            buttons.addWidget(activate)
            buttons.addStretch(1)
            buttons.addWidget(close)
            outer.addLayout(buttons)

            self.refresh()

        def refresh(self):
            status = DEVICE.status()
            self.info.setText(status_line(status))
            while self.feature_layout.count():
                item = self.feature_layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
            rows = feature_rows(status)
            for item in rows:
                row_widget = widgets.QWidget()
                row = widgets.QVBoxLayout(row_widget)
                row.setContentsMargins(0, 0, 0, 0)
                top = widgets.QHBoxLayout()
                name_text = item["name"]
                if name_text != item["code"]:
                    name_text = "%s（%s）" % (name_text, item["code"])
                name = widgets.QLabel(name_text)
                name.setMinimumWidth(180)
                value = widgets.QLabel(item["text"])
                value.setStyleSheet("color: %s;" % STATE_COLORS[item["state"]])
                top.addWidget(name)
                top.addWidget(value)
                top.addStretch(1)
                row.addLayout(top)
                if item.get("description"):
                    desc = widgets.QLabel(item["description"])
                    desc.setStyleSheet("color: #777;")
                    desc.setWordWrap(True)
                    row.addWidget(desc)
                self.feature_layout.addWidget(row_widget)
            if any(item["state"] == "missing" for item in rows):
                note = widgets.QLabel("如需开通这些功能，把上面的身份码发给厂家。")
                note.setStyleSheet("color: #666;")
                note.setWordWrap(True)
                self.feature_layout.addWidget(note)
            if any(item["state"] == "retired" for item in rows):
                note = widgets.QLabel("已下线：新版本里已经没有这个功能，授权到期后自然失效。")
                note.setStyleSheet("color: #8a5a00;")
                note.setWordWrap(True)
                self.feature_layout.addWidget(note)

        def copy_identity(self):
            widgets.QApplication.clipboard().setText(identity)
            self.hint.setText("身份码已复制。")

        def paste_token(self):
            text = widgets.QApplication.clipboard().text().strip()
            if not text:
                self.hint.setText("剪贴板里没有文本。")
                return
            self.token.setPlainText(text)
            self.hint.setText("已粘贴授权码。")

        def activate(self):
            code = self.token.toPlainText().strip()
            if not code:
                self.hint.setText("先把授权码粘贴进来。")
                return
            try:
                entitlement = DEVICE.activate(code)
            except tokenlib.LicenseError as error:
                self.hint.setText("激活失败：%s" % error)
                return
            self.changed = True
            self.hint.setText("")
            self.token.clear()
            self.refresh()
            widgets.QMessageBox.information(
                self, "激活成功",
                describe_entitlement(entitlement) + "\n\n业务功能已经刷新，无需重启。")

    dialog = LicenseDialog()
    exec_method = getattr(dialog, "exec", None) or getattr(dialog, "exec_")
    exec_method()
    return bool(dialog.changed)
