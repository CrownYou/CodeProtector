# -*- coding: utf-8 -*-
"""C# 加壳页签、C# 测试代码生成页签、设置页签。"""
import os
import re
import shutil
import tempfile

from runtime_paths import app_dir, resource_dir

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import 打包
import 密钥
import csharp_pack
import 功能元数据
import 产品登记
import alias_ui
import key_password_ui
import support_qr
from busy import BusyIndicator
from licensing import Issuer

try:
    from tkinterdnd2 import DND_FILES
except Exception:                            # pragma: no cover
    DND_FILES = None

TOOL_DIR = app_dir()
ICON_DIR = os.path.join(TOOL_DIR, "图标")
DEFAULT_ICON = os.path.join(resource_dir(), "模块", "csharp", "Default.ico")


class _PathRow(ttk.Frame):
    def __init__(self, master, variable, kind, title, filetypes=None,
                 allow_dir=False):
        super().__init__(master)
        self.variable = variable
        self.kind = kind
        self.title = title
        self.filetypes = filetypes or [("所有文件", "*.*")]
        self.allow_dir = allow_dir
        self.entry = ttk.Entry(self, textvariable=variable)
        self.entry.pack(side="left", fill="x", expand=True)
        ttk.Button(self, text="浏览…", width=8, command=self._browse).pack(
            side="left", padx=(6, 0))
        if DND_FILES is not None:
            try:
                self.entry.drop_target_register(DND_FILES)
                self.entry.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass

    def _browse(self):
        if self.kind == "dir":
            path = filedialog.askdirectory(title=self.title)
        else:
            path = filedialog.askopenfilename(title=self.title,
                                              filetypes=self.filetypes)
        if path:
            self.variable.set(path)

    def _on_drop(self, event):
        try:
            paths = self.entry.tk.splitlist(event.data)
        except Exception:
            paths = [event.data]
        if not paths:
            return None
        path = paths[0]
        if os.path.isdir(path) and (self.kind == "dir" or self.allow_dir):
            self.variable.set(path)
        elif os.path.isfile(path) and self.kind == "file":
            self.variable.set(path)
        else:
            messagebox.showwarning("拖错了", "这里需要文件或文件夹。", parent=self)
            return None
        return getattr(event, "action", None)


class AppInfoDialog(tk.Toplevel):
    """C# 启动器图标与版本信息。"""

    def __init__(self, master, product_name, info):
        super().__init__(master)
        self.title("图标与软件信息")
        self.transient(master)
        self.resizable(False, False)
        self.result = None
        self.product_name = product_name
        self._preview_ref = None
        saved_icon = self._resolve_icon((info or {}).get("icon", ""))
        self._icon_is_default = (not saved_icon or
                                 not os.path.isfile(saved_icon))
        if self._icon_is_default and os.path.isfile(DEFAULT_ICON):
            saved_icon = DEFAULT_ICON
        self.icon_var = tk.StringVar(value=saved_icon)
        self.title_var = tk.StringVar(value=(info or {}).get("title") or product_name)
        self.company_var = tk.StringVar(value=(info or {}).get("company", ""))
        self.version_var = tk.StringVar(
            value=(info or {}).get("version") or "1.0.0.0")
        self.copyright_var = tk.StringVar(value=(info or {}).get("copyright", ""))
        self.description_var = tk.StringVar(
            value=(info or {}).get("description", ""))

        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        fields = [
            ("软件标题：", self.title_var),
            ("公司/作者：", self.company_var),
            ("版本号：", self.version_var),
            ("版权：", self.copyright_var),
            ("描述：", self.description_var),
        ]
        for row, (label, var) in enumerate(fields):
            ttk.Label(body, text=label).grid(row=row, column=0, sticky="w",
                                              pady=3)
            ttk.Entry(body, textvariable=var, width=42).grid(
                row=row, column=1, sticky="ew", padx=(6, 0), pady=3)

        icon_box = ttk.LabelFrame(body, text="启动器图标", padding=8)
        icon_box.grid(row=len(fields), column=0, columnspan=2,
                      sticky="ew", pady=(10, 0))
        address_row = ttk.Frame(icon_box)
        address_row.pack(fill="x")
        self.icon_picker = _PathRow(
            address_row, self.icon_var, "file", "选择启动器图标",
            filetypes=[("Windows 图标", "*.ico"), ("所有文件", "*.*")])
        self.icon_picker.pack(fill="x", expand=True)
        content_row = ttk.Frame(icon_box)
        content_row.pack(fill="x", pady=(10, 0))
        self.preview = tk.Label(content_row, text="未选择图标", width=180,
                                height=180, relief="groove",
                                bg="#f7f7f7", fg="#777")
        self.preview.pack(side="left", anchor="n")
        info_box = ttk.Frame(content_row)
        info_box.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.icon_info = ttk.Label(info_box, text=self._icon_hint(),
                                   foreground="#666", justify="left",
                                   wraplength=520)
        self.icon_info.pack(anchor="nw")
        self.icon_var.trace_add("write", self._on_icon_changed)
        if self.icon_var.get():
            self._show_icon(self.icon_var.get(), self._icon_is_default)

        buttons = ttk.Frame(body)
        buttons.grid(row=len(fields) + 1, column=0, columnspan=2,
                     sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="保存", command=self._save).pack(side="left")
        ttk.Button(buttons, text="取消", command=self.destroy).pack(
            side="left", padx=8)
        self.grab_set()
        self.wait_window(self)

    @staticmethod
    def _resolve_icon(relative):
        if not relative:
            return ""
        if os.path.isabs(relative):
            return relative
        return os.path.join(TOOL_DIR, relative)

    def _icon_hint(self):
        return ("没有选择时使用默认测试图标。\n"
                "支持 .ico，建议包含 256×256、48×48、32×32、16×16。\n"
                "图标会复制到 图标/<产品标识>/app.ico；\n"
                "产品登记只保存相对路径，整个工具文件夹移动后仍然有效。")

    def _on_icon_changed(self, *_args):
        path = self.icon_var.get().strip()
        if path:
            self._icon_is_default = False
            self._show_icon(self._resolve_icon(path))
        else:
            self._icon_is_default = True
            if os.path.isfile(DEFAULT_ICON):
                self._show_icon(DEFAULT_ICON, True)

    def _show_icon(self, path, is_default=False):
        self.preview.configure(text="", image="")
        self._preview_ref = None
        prefix = "当前未设置，预览为默认测试图标。\n" if is_default else ""
        try:
            from PIL import Image, ImageTk
            image = Image.open(path)
            sizes = ""
            if hasattr(image, "ico") and image.ico:
                try:
                    ico_sizes = sorted(image.ico.sizes())
                    sizes = "、".join("%dx%d" % size for size in ico_sizes)
                    largest = max(ico_sizes, key=lambda size: size[0] * size[1])
                    image = image.ico.getimage(largest)
                except Exception:
                    pass
            self.icon_info.configure(
                text="%s类型：ICO\n可用尺寸：%s\n\n%s" %
                     (prefix, sizes or "未知", self._icon_hint()))
            thumb = image.convert("RGBA").resize((176, 176))
            self._preview_ref = ImageTk.PhotoImage(thumb)
            self.preview.configure(image=self._preview_ref)
        except Exception as error:
            self.icon_info.configure(
                text="%s类型：ICO\n无法预览：%s\n\n%s" %
                     (prefix, error, self._icon_hint()))

    def _save(self):
        version = self.version_var.get().strip()
        if not version:
            messagebox.showwarning("缺版本号", "请填写版本号，例如 1.0.0.0。",
                                   parent=self)
            return
        if not all(part.isdigit() for part in version.split(".")) or \
                not 1 <= len(version.split(".")) <= 4:
            messagebox.showwarning("版本号不对",
                                   "版本号用数字和点，例如 1.0.0.0。",
                                   parent=self)
            return
        icon_rel = ""
        source = self.icon_var.get().strip()
        if source:
            source = self._resolve_icon(source)
            if os.path.splitext(source)[1].lower() != ".ico":
                messagebox.showwarning("图标格式",
                                       "启动器图标必须是 .ico 文件。",
                                       parent=self)
                return
            if not os.path.isfile(source):
                messagebox.showwarning("图标不存在", source, parent=self)
                return
            product = 打包.product_id(self.product_name)
            dest_dir = os.path.join(ICON_DIR, product)
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, "app.ico")
            if os.path.abspath(source) != os.path.abspath(dest):
                shutil.copyfile(source, dest)
            icon_rel = os.path.relpath(dest, TOOL_DIR).replace("\\", "/")
        self.result = {
            "title": self.title_var.get().strip() or self.product_name,
            "company": self.company_var.get().strip(),
            "version": version,
            "copyright": self.copyright_var.get().strip(),
            "description": self.description_var.get().strip(),
            "icon": icon_rel,
        }
        self.destroy()


class CSharpPackTab(ttk.Frame):
    """C# 加壳页：布局尽量和 Python 加壳页一致。"""

    KEY_HINT_BASE = ("私钥会派生出功能密钥来加密主程序/功能 DLL，并给授权码签名；"
                     "公钥由它自动推导，写进启动器验签。")

    def __init__(self, master):
        super().__init__(master, padding=12)
        self.features = []          # (code, assembly, filename)
        self.candidates = []        # (assembly, filename)
        self.aliases = {}           # code -> 人类可读别名
        self.feature_info = {}      # code -> 源码元数据
        self.app_info = {}          # 启动器图标/作者/版本信息
        self.feature_count_var = tk.StringVar(value="已选择功能：0 个")
        self.main_var = tk.StringVar()
        self.name_var = tk.StringVar()
        self.id_var = tk.StringVar(value="（填名称后自动生成）")
        self.contact_var = tk.StringVar()
        self.key_var = tk.StringVar()
        self.key_password_var = tk.StringVar()
        self.build_var = tk.StringVar()
        self.key_hint = tk.StringVar(value=self.KEY_HINT_BASE)
        self.scan_source = ""
        self._temp_source = ""
        self.name_var.trace_add("write", self._update_id)
        self.key_var.trace_add("write", self._update_key_hint)
        self.key_var.trace_add("write", self._on_key_changed)
        self.main_var.trace_add("write", self._on_main_changed)
        self._build_ui()

    def _build_ui(self):
        row = ttk.Frame(self)
        row.pack(fill="x")
        ttk.Label(row, text="主程序（.csproj / 发布目录）：").pack(side="left")
        _PathRow(row, self.main_var, "file", "选择 C# 项目",
                 [("C# 项目", "*.csproj"), ("所有文件", "*.*")],
                 allow_dir=True).pack(
            side="left", fill="x", expand=True, padx=(6, 0))
        ttk.Button(row, text="发布目录…", command=self._choose_publish).pack(
            side="left", padx=(6, 0))

        self.scan_button = None  # 在功能表格右侧的按钮组里创建

        box = ttk.LabelFrame(self, text="收费功能 DLL（代号 / 显示名 / 文件）",
                             padding=8)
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
        ttk.Button(actions, text="别名管理", command=self.manage_aliases).pack(
            fill="x", pady=(0, 4))
        ttk.Button(actions, text="删除选中",
                   command=self.remove_selected).pack(fill="x")

        box2 = ttk.LabelFrame(
            self, text="其他 DLL（可登记为收费功能；不在这里也能手动选文件）",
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
        self.name_entry = ttk.Entry(
            form, textvariable=self.name_var, state="disabled")
        self.name_entry.grid(row=0, column=1, columnspan=2, sticky="ew",
                             padx=6, pady=2)
        ttk.Label(form,
                  text="产品名称 == 主程序集名（自动识别，不能手改）",
                  foreground="#666").grid(row=1, column=0, columnspan=3,
                                          sticky="w", padx=6)
        ttk.Label(form, text="产品标识：").grid(row=2, column=0, sticky="w")
        ttk.Label(form, textvariable=self.id_var, foreground="#666").grid(
            row=2, column=1, columnspan=2, sticky="w", padx=6)
        ttk.Label(form, text="私钥文件：").grid(row=3, column=0, sticky="w")
        _PathRow(form, self.key_var, "file", "选择私钥文件",
                 [("私钥 pem", "*_private.pem"), ("所有文件", "*.*")]).grid(
            row=3, column=1, sticky="ew", padx=6, pady=2)
        ttk.Button(form, text="生成新密钥", command=self.generate_keys).grid(
            row=3, column=2, padx=(6, 0))
        ttk.Label(form, text="私钥密码：").grid(row=4, column=0, sticky="w")
        key_password_ui.PasswordEntry(
            form, self.key_password_var, 24).grid(
            row=4, column=1, columnspan=2, sticky="ew", padx=6, pady=2)
        ttk.Label(form, textvariable=self.key_hint, foreground="#666",
                  wraplength=760, justify="left").grid(
            row=5, column=0, columnspan=3, sticky="w", padx=6)
        ttk.Label(form, text="输出目录：").grid(row=6, column=0, sticky="w")
        _PathRow(form, self.build_var, "dir", "选择输出目录").grid(
            row=6, column=1, columnspan=2, sticky="ew", padx=6, pady=2)
        ttk.Label(form, text="客户联系您的方法：").grid(
            row=7, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.contact_var).grid(
            row=7, column=1, columnspan=2, sticky="ew", padx=6, pady=2)
        ttk.Label(form,
                  text="与产品名称绑定；下次同一产品加壳会自动显示，并显示在启动器/授权查看器里。",
                  foreground="#666").grid(row=8, column=0, columnspan=3,
                                          sticky="w", padx=6)

        pack_row = ttk.Frame(self)
        pack_row.pack(fill="x", pady=8)
        ttk.Button(pack_row, text="图标与软件信息",
                   command=self.manage_app_info).pack(side="left")
        self.pack_button = ttk.Button(
            pack_row, text="开始加壳", command=self.do_pack)
        self.pack_button.pack(side="left", padx=(8, 0))

        logbox = ttk.LabelFrame(self, text="日志", padding=6)
        logbox.pack(fill="both", expand=True)
        self.busy_var = tk.StringVar()
        ttk.Label(logbox, textvariable=self.busy_var,
                  foreground="#0a5a0a").pack(anchor="w")
        self.log_text = tk.Text(logbox, height=4, state="disabled")
        self.log_text.pack(fill="both", expand=True)
        self.busy = BusyIndicator(
            self, self.busy_var, (self.scan_button, self.pack_button))

    # -- 小工具 ------------------------------------------------------------ #
    def log(self, text):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text.rstrip() + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _choose_publish(self):
        path = filedialog.askdirectory(title="选择已经 publish 的目录")
        if path:
            self.main_var.set(path)

    def _on_main_changed(self, *_args):
        self._cleanup_scan()
        self._clear_lists()
        # 换了主程序，产品名/私钥/输出目录都不能沿用上一个项目的值。
        self.name_var.set("")
        self.key_var.set("")
        self.key_password_var.set("")
        self.build_var.set("")
        project = self.main_var.get().strip().strip('"')
        if project and os.path.exists(project):
            expected = self._assembly_name(project)
            if expected:
                self.name_var.set(expected)
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _update_id(self, *_args):
        name = self.name_var.get().strip()
        self.id_var.set(打包.product_id(name) if name else "（填名称后自动生成）")
        self.contact_var.set(
            产品登记.contact_of(打包.product_id(name)) if name else "")
        if name and not getattr(self, "_clearing", False):
            product = 打包.product_id(name)
            self.app_info = 产品登记.app_info_of(product)

    def _update_key_hint(self, *_args):
        path = self.key_var.get().strip()
        if path:
            lock = ("私钥已加密" if 密钥.is_private_key_encrypted(path)
                    else "私钥未加密，建议在设置页设置密码")
            self.key_hint.set(
                "当前密钥：%s（%s；私钥加密主程序/功能 DLL 并签名授权码；"
                "公钥自动推导，内置到启动器验签）"
                % (os.path.basename(path), lock))
        else:
            self.key_hint.set(self.KEY_HINT_BASE)

    def _on_key_changed(self, *_args):
        path = self.key_var.get().strip()
        self.key_password_var.set(密钥.known_password(path) if path else "")

    def _assembly_name(self, project):
        """项目读 AssemblyName；发布目录从 deps/runtimeconfig/apphost 推断。"""
        def from_csproj(path):
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    text = handle.read()
                match = re.search(
                    r"<AssemblyName>\s*([^<\s]+)\s*</AssemblyName>",
                    text, re.IGNORECASE)
                if match:
                    return match.group(1).strip()
            except OSError:
                pass
            return ""

        if os.path.isfile(project):
            return from_csproj(project) or self._source_name(project)

        if os.path.isdir(project):
            try:
                names = os.listdir(project)
            except OSError:
                names = []
            csprojs = [name for name in names
                       if name.lower().endswith(".csproj")]
            if len(csprojs) == 1:
                found = from_csproj(os.path.join(project, csprojs[0]))
                if found:
                    return found
            for suffix in (".deps.json", ".runtimeconfig.json"):
                candidates = [name for name in names
                              if name.lower().endswith(suffix)
                              and not name.lower().startswith("feature.")]
                if len(candidates) == 1:
                    return candidates[0][:-len(suffix)]
            exes = [name for name in names
                    if name.lower().endswith(".exe")
                    and not name.lower().startswith("feature.")]
            if len(exes) == 1:
                return os.path.splitext(exes[0])[0]
            dlls = [name for name in names
                    if name.lower().endswith(".dll")
                    and not name.lower().startswith("feature.")]
            if len(dlls) == 1:
                return os.path.splitext(dlls[0])[0]
        return self._source_name(project)

    def _source_name(self, project):
        if os.path.isdir(project):
            return os.path.basename(os.path.normpath(project))
        return os.path.splitext(os.path.basename(project))[0]

    def _cleanup_scan(self):
        # 只删自己 publish 的临时目录，绝不删用户选的发布目录
        if self._temp_source and os.path.isdir(self._temp_source):
            shutil.rmtree(self._temp_source, ignore_errors=True)
        self.scan_source = ""
        self._temp_source = ""

    def _clear_lists(self):
        self.features = []
        self.candidates = []
        self.aliases = {}
        self.feature_info = {}
        self.feature_count_var.set("已选择功能：0 个")
        self.tree.delete(*self.tree.get_children())
        self.cand_list.delete(0, "end")

    def _default_build(self, project, name):
        """项目文件在 <产品>/<项目>/<项目>.csproj 时，输出到 <产品>/<名称>_dist。"""
        path = os.path.abspath(project)
        project_dir = path if os.path.isdir(path) else os.path.dirname(path)
        parent = os.path.dirname(os.path.normpath(project_dir))
        return os.path.join(parent, name + "_dist")

    def scan(self):
        project = self.main_var.get().strip().strip('"')
        if not project or not os.path.exists(project):
            messagebox.showwarning("先选项目", "选择 C# 项目或发布目录。")
            return
        expected = self._assembly_name(project)
        name = self.name_var.get().strip()
        if not name:
            name = expected
        elif expected and name != expected:
            self.log("产品名称必须等于主程序集名：%s，已自动改为 %s"
                     % (expected, expected))
            name = expected
        self.name_var.set(name)
        if not self.build_var.get().strip():
            self.build_var.set(self._default_build(project, name))
        if not self.key_var.get().strip():
            self.log("尚未选择私钥；第一次请点「生成新密钥」。")
        self._cleanup_scan()
        self._clear_lists()
        self.log("正在扫描 %s ..." % project)
        self.busy.start(
            "正在扫描收费功能",
            lambda: self._scan_work(project, name),
            self._scan_done, self._scan_failed)

    def _scan_work(self, project, name):
        """后台线程：publish + 枚举 DLL，不碰 Tk。"""
        if os.path.isdir(project):
            source = project
            temp_source = ""
        else:
            source = tempfile.mkdtemp(prefix="cs-scan-")
            temp_source = source
            try:
                csharp_pack.publish_app(project, source)
            except Exception:
                shutil.rmtree(source, ignore_errors=True)
                raise
        if not os.path.exists(os.path.join(source, name + ".dll")):
            if temp_source:
                shutil.rmtree(temp_source, ignore_errors=True)
            raise RuntimeError("发布目录里没有 %s.dll" % name)
        features = []
        candidates = []
        for filename in sorted(os.listdir(source)):
            if not filename.lower().endswith(".dll"):
                continue
            assembly = filename[:-4]
            if assembly.lower() == name.lower():
                continue
            if assembly.startswith("Feature."):
                code = assembly[len("Feature."):].lower()
                features.append((code, assembly, filename))
            else:
                candidates.append((assembly, filename))
        return source, temp_source, features, candidates

    def _scan_done(self, result):
        source, temp_source, features, candidates = result
        self.features = features
        self.candidates = candidates
        self.scan_source = source
        self._temp_source = temp_source
        self.feature_info = {}
        for code, assembly, _filename in features:
            source_cs = 功能元数据.csharp_source_for(
                self.main_var.get().strip(), assembly, code)
            if source_cs:
                item = 功能元数据.csharp_metadata(source_cs)
                if item:
                    self.feature_info[code] = item
        product = 打包.product_id(self.name_var.get().strip())
        self.aliases = alias_ui.load_aliases(
            product, [code for code, _assembly, _filename in features])
        self._refresh_lists()
        self.log("主程序：%s" % (self.name_var.get().strip() + ".dll"))
        self.log("功能 DLL：%d 个" % len(self.features))
        if self.feature_info:
            self.log("从源码读取到 %d 个功能名称" % len(self.feature_info))
        for code, _assembly, filename in self.features:
            self.log("  %s -> %s" % (code, filename))
        if not self.features:
            self.log("没有找到 Feature.*.dll；这次只能做整机授权。")

    def _scan_failed(self, error):
        self._cleanup_scan()
        self.log("扫描失败：%s" % error)
        messagebox.showerror("扫描失败", str(error))

    def _refresh_lists(self):
        self.feature_count_var.set(
            "已选择功能：%d 个" % len(self.features))
        self.tree.delete(*self.tree.get_children())
        for code, assembly, filename in self.features:
            info = self.feature_info.get(code) or {}
            self.tree.insert("", "end", values=(
                code, self.aliases.get(code) or info.get("name", ""), filename))
        self.cand_list.delete(0, "end")
        for assembly, filename in self.candidates:
            self.cand_list.insert("end", "%s  -  %s" % (assembly, filename))

    def manage_aliases(self):
        if not self.features:
            messagebox.showinfo("先扫描", "先扫描收费功能，再来设置别名。")
            return
        rows = [(code, filename)
                for code, _assembly, filename in self.features]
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
        self._refresh_lists()
        product = 打包.product_id(self.name_var.get().strip())
        alias_ui.save_aliases(
            product, self.name_var.get().strip(),
            [code for code, _assembly, _filename in self.features],
            self.aliases)
        self.log("功能别名已更新：%s" % "、".join(
            "%s=%s" % (code, alias) for code, alias in self.aliases.items()))

    def remove_selected(self):
        selection = self.tree.selection()
        if not selection:
            return
        remove = sorted({int(self.tree.index(item)) for item in selection},
                        reverse=True)
        for index in remove:
            _code, assembly, filename = self.features.pop(index)
            self.candidates.append((assembly, filename))
        self.candidates.sort()
        self._refresh_lists()

    def _add_module(self, assembly, filename):
        code = simpledialog.askstring(
            "功能代号", "给 %s 填一个代号（例如 report）：" % filename,
            parent=self)
        if not code:
            return
        code = code.strip()
        if not code:
            return
        if any(item[0] == code for item in self.features):
            messagebox.showwarning("代号重复", "功能代号 %s 已经存在。" % code)
            return
        if any(item[2] == filename for item in self.features):
            messagebox.showwarning("重复", "这个 DLL 已经登记为功能。")
            return
        self.features.append((code, assembly, filename))
        self.candidates = [item for item in self.candidates
                           if item != (assembly, filename)]
        self._refresh_lists()

    def add_feature(self):
        selection = self.cand_list.curselection()
        if not selection:
            messagebox.showinfo("未选择", "先在“其他 DLL”里选一个。")
            return
        assembly, filename = self.candidates[selection[0]]
        self._add_module(assembly, filename)

    def add_manual(self):
        if not self.scan_source:
            messagebox.showinfo("先扫描", "先扫描项目，再手动添加 DLL。")
            return
        path = filedialog.askopenfilename(
            title="选择要作为功能的 DLL",
            filetypes=[("DLL", "*.dll"), ("所有文件", "*.*")])
        if not path:
            return
        filename = os.path.basename(path)
        target = os.path.join(self.scan_source, filename)
        if os.path.abspath(path) != os.path.abspath(target):
            shutil.copyfile(path, target)
        assembly = os.path.splitext(filename)[0]
        self._add_module(assembly, filename)

    def generate_keys(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("缺名称", "先填产品名称。")
            return
        try:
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
            if bound or existing:
                password = key_password_ui.ask_new_password(self)
                if password is None:
                    return
                path, backup = 密钥.regenerate_keys(name, password=password)
            else:
                password = key_password_ui.ask_new_password(self)
                if password is None:
                    return
                path, backup = 密钥.create_keys(name, password=password), ""
            issuer, _resolved, _status, _detail = 密钥.load_issuer(
                product, path, password=password, allow_mismatch=True)
            self.key_var.set(path)
            self.key_password_var.set(password)
            密钥.bind_public(product, 密钥.remember_public(name, issuer))
            self.log("已生成新密钥并绑定公钥：%s" % path)
            if backup:
                self.log("旧密钥已备份：%s" % backup)
            messagebox.showinfo(
                "已生成",
                "私钥：\n%s\n\n请立刻备份，丢了就无法再签发授权。%s"
                % (path, ("\n\n旧密钥备份：\n%s" % backup) if backup else ""))
        except Exception as error:
            messagebox.showerror("生成密钥失败", str(error))

    def manage_app_info(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("先选项目", "先选择 C# 项目，识别出产品名称。")
            return
        dialog = AppInfoDialog(self, name, self.app_info)
        if dialog.result is None:
            return
        self.app_info = dialog.result
        product = 打包.product_id(name)
        产品登记.set_app_info(
            product, name, self.app_info,
            features=[code for code, _assembly, _filename in self.features],
            aliases=self.aliases)
        self.log("软件信息已保存：标题=%s，版本=%s，图标=%s" % (
            self.app_info.get("title", ""),
            self.app_info.get("version", ""),
            "已设置" if self.app_info.get("icon") else "未设置"))

    def _confirm_rebind(self, product, name, private_path, issuer, detail):
        """私钥和绑定公钥不一致时，提供换绑确认窗口。"""
        bound = 密钥.bound_public(product) or "（未记录）"
        fingerprint = 密钥.public_fingerprint(issuer.public_key_pem())
        win = tk.Toplevel(self)
        win.title("换绑公钥")
        win.transient(self)
        win.resizable(False, False)
        win.grab_set()

        body = ttk.Frame(win, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="私钥和当前绑定的公钥不一致",
                  font=("Microsoft YaHei UI", 12, "bold")).pack(anchor="w")
        ttk.Label(
            body,
            text=("当前绑定：\n%s\n\n"
                  "新私钥：\n%s\n\n"
                  "新公钥指纹：%s\n\n"
                  "换绑后，旧公钥签发的授权码将无法在新启动器中验证；\n"
                  "旧客户需要用新私钥重新签发授权码。\n\n"
                  "是否把这把私钥绑定为产品「%s」的新公钥？")
                 % (bound, private_path, fingerprint, name),
            justify="left", wraplength=540).pack(anchor="w", pady=(10, 12))
        if detail:
            ttk.Label(body, text=detail, foreground="#b06000",
                      justify="left", wraplength=540).pack(anchor="w")
        result = {"ok": False}

        def do_rebind():
            try:
                密钥.remember_public(name, issuer)
                密钥.bind_public(product, issuer.public_key_pem())
            except OSError as error:
                messagebox.showerror("换绑失败", str(error), parent=win)
                return
            result["ok"] = True
            win.destroy()

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="确认换绑并继续",
                   command=do_rebind).pack(side="left")
        ttk.Button(buttons, text="取消", command=win.destroy).pack(
            side="left", padx=8)
        win.wait_window()
        return result["ok"]

    def do_pack(self):
        project = self.main_var.get().strip().strip('"')
        name = self.name_var.get().strip()
        private_key = self.key_var.get().strip().strip('"')
        output = self.build_var.get().strip().strip('"')
        password = self.key_password_var.get()
        if not project or not os.path.exists(project):
            messagebox.showwarning("先选项目", "选择 C# 项目或发布目录。")
            return
        if not name:
            messagebox.showwarning("缺名称", "填产品名称。")
            return
        if not private_key or not os.path.exists(private_key):
            messagebox.showwarning("缺私钥", "选择包含 <名称>_private.pem 的私钥文件。")
            return
        if not output:
            messagebox.showwarning("缺输出", "选择输出目录。")
            return

        # 先在主线程核对私钥和公钥绑定；不匹配时给用户换绑选项，
        # 而不是让后台线程直接抛错。
        product = csharp_pack.product_id(name)
        try:
            issuer, resolved, status, detail = 密钥.load_issuer(
                product, private_key, password=password,
                allow_mismatch=True)
        except ValueError as error:
            messagebox.showerror("私钥不可用", str(error), parent=self)
            return
        private_key = resolved
        if resolved != self.key_var.get().strip():
            self.key_var.set(resolved)
            self.key_password_var.set(password)
        if status in ("mismatch", "missing"):
            if not self._confirm_rebind(product, name, resolved,
                                         issuer, detail):
                return
            self.log("已换绑公钥：%s" % 密钥.bound_public(product))

        if self.candidates and not self.features:
            if not messagebox.askyesno(
                    "没有选择功能",
                    "没有登记任何功能 DLL，这次只做整机授权。继续吗？"):
                return
        source = self.scan_source or project
        self.log("开始加壳…")
        self.busy.start(
            "正在加壳",
            lambda: csharp_pack.pack(source, name, private_key, output,
                                     list(self.features),
                                     aliases=dict(self.aliases),
                                     app_info=dict(self.app_info),
                                     password=password,
                                     contact=self.contact_var.get().strip(),
                                     metadata_source=self.main_var.get().strip()),
            self._pack_done, self._pack_failed)

    def _pack_done(self, result):
        self.log("加壳完成：%s" % result["output"])
        self.log("产品标识：%s" % result["product"])
        self.log("启动器：%s" % result["launcher"])
        self.log("授权查看：%s" % os.path.join(result["output"], "授权查看.cmd"))
        for code, module in result["modules"].items():
            self.log("  模块 %s -> %s" % (code, module["file"]))
        for item in result.get("plain_features", []):
            self.log("  未选中功能作为明文依赖保留：%s" % item)
        messagebox.showinfo(
            "加壳完成",
            "绿色包：%s\n启动器：%s\n授权查看：授权查看.cmd\n\n"
            "下一步：运行启动器复制身份码，回「发证」给这个 C# 产品签发授权。"
            % (result["output"], os.path.basename(result["launcher"])))

    def _pack_failed(self, error):
        self.log("加壳失败：%s" % error)
        messagebox.showerror("加壳失败", str(error))

    def destroy(self):
        self._cleanup_scan()
        super().destroy()


class SettingsTab(ttk.Frame):
    """设置：切换加壳类型、窗口置顶。"""

    def __init__(self, master, mode_var, on_change,
                 topmost_var=None, on_topmost_change=None):
        super().__init__(master, padding=12)
        self.mode_var = mode_var
        self.on_change = on_change
        self.topmost_var = topmost_var or tk.BooleanVar(value=False)
        self.on_topmost_change = on_topmost_change
        box = ttk.LabelFrame(self, text="加壳类型", padding=12)
        box.pack(fill="x")
        ttk.Radiobutton(box, text="给 Python 加壳", value="python",
                        variable=self.mode_var, command=self._changed).pack(
            anchor="w", pady=4)
        ttk.Radiobutton(box, text="给 C# 加壳", value="csharp",
                        variable=self.mode_var, command=self._changed).pack(
            anchor="w", pady=4)
        ttk.Label(
            box,
            text="切换后，第一个页签会在「Python 加壳」和「C# 加壳」之间切换；\n"
                 "第五个页签会变成对应的「生成测试代码」。",
            foreground="#666", justify="left").pack(anchor="w", pady=(10, 0))

        grid_box = ttk.Frame(self)
        grid_box.pack(fill="x", pady=(12, 0))
        grid_box.columnconfigure(0, weight=1)
        grid_box.columnconfigure(1, weight=1)

        window_box = ttk.LabelFrame(grid_box, text="窗口", padding=12)
        window_box.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 6))
        ttk.Checkbutton(
            window_box, text="窗口置顶",
            variable=self.topmost_var,
            command=self._topmost_changed).pack(anchor="w")
        ttk.Label(
            window_box,
            text="勾选后主窗口保持最前，下次启动继续生效。",
            foreground="#666", justify="left", wraplength=270).pack(
            anchor="w", pady=(8, 0))

        key_box = ttk.LabelFrame(grid_box, text="私钥密码", padding=12)
        key_box.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 6))
        self.remember_password_var = tk.BooleanVar(
            value=密钥.remember_passwords())
        ttk.Checkbutton(
            key_box, text="本次运行记住密码（不写入磁盘）",
            variable=self.remember_password_var,
            command=self._remember_changed).pack(anchor="w")
        ttk.Button(key_box, text="修改私钥密码",
                   command=self._change_key_password).pack(
            anchor="w", pady=(8, 0))
        ttk.Label(
            key_box,
            text="修改密码需要先解密旧私钥；密码丢失后无法恢复，请提前备份。",
            foreground="#666", justify="left", wraplength=270).pack(
            anchor="w", pady=(8, 0))

        test_box = ttk.LabelFrame(grid_box, text="测试工具", padding=12)
        test_box.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(6, 0))
        ttk.Button(test_box, text="打开系统时间测试",
                   command=self._open_time_tool).pack(anchor="w")
        ttk.Label(
            test_box,
            text="用于测试防回拨；会修改整台电脑的系统时间，需要管理员权限。",
            foreground="#b06000", justify="left", wraplength=270).pack(
            anchor="w", pady=(8, 0))

        maintenance = ttk.LabelFrame(grid_box, text="维护", padding=12)
        maintenance.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(6, 0))
        ttk.Button(maintenance, text="恢复出厂设置",
                   command=self._factory_reset).pack(anchor="w")
        ttk.Label(
            maintenance,
            text="可选择清理构建产物、授权、数据库、密钥、产品登记、图标和测试示例。",
            foreground="#666", justify="left", wraplength=270).pack(
            anchor="w", pady=(8, 0))

        support = ttk.LabelFrame(self, text="支持作者", padding=12)
        support.pack(fill="x", pady=(12, 0))
        support_text = (
            "如果这个工具帮你节省了时间，欢迎请作者喝杯咖啡。\n"
            "你的支持会用于持续维护、修复问题，\n"
            "也会用于补充文档和更新示例。\n"
            "也欢迎在 GitHub 提 Issue、点 Star，或分享给同事。\n"
            "赞赏完全自愿，不影响软件功能和授权。")
        ttk.Label(support, text=support_text, justify="left",
                  font=("Microsoft YaHei UI", 10),
                  wraplength=620).pack(side="left", anchor="n")
        try:
            from PIL import Image, ImageTk
            image = support_qr.load_support_image()
            image.thumbnail((260, 300))
            self.support_photo = ImageTk.PhotoImage(image)
            ttk.Label(support, image=self.support_photo).pack(
                side="right", padx=(18, 0))
        except Exception as error:
            ttk.Label(support, text="收款码加载失败：%s" % error,
                      foreground="#b00000").pack(side="right", padx=(18, 0))

    def _open_time_tool(self):
        try:
            import 系统时间测试工具
            系统时间测试工具.open_tool(self)
        except Exception as error:
            messagebox.showerror("打开失败", str(error), parent=self)

    def _factory_reset(self):
        import factory_reset
        factory_reset.run(self)

    def _remember_changed(self):
        密钥.set_remember_passwords(self.remember_password_var.get())

    def _change_key_password(self):
        key_password_ui.change_password(self)

    def _changed(self):
        if self.on_change:
            self.on_change()

    def _topmost_changed(self):
        if self.on_topmost_change:
            self.on_topmost_change()
