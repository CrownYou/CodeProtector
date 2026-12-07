# -*- coding: utf-8 -*-
"""生成测试代码页的公共基类与 Python/C# 两个实现。"""
import os

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import 示例
import csharp_sample


class PathRow(ttk.Frame):
    def __init__(self, master, variable, kind, title):
        super().__init__(master)
        self.variable = variable
        self.kind = kind
        self.title = title
        ttk.Entry(self, textvariable=variable).pack(side="left", fill="x",
                                                   expand=True)
        ttk.Button(self, text="浏览…", width=8, command=self._browse).pack(
            side="left", padx=(6, 0))

    def _browse(self):
        path = (filedialog.askdirectory(title=self.title)
                if self.kind == "dir"
                else filedialog.askopenfilename(title=self.title))
        if path:
            self.variable.set(path)


class GeneratorTabBase(ttk.Frame):
    """模板方法：界面/预览/状态统一，子类只负责 plan() 和真正生成。"""

    TITLE = "生成测试代码"
    BUTTON = "生成示例程序"

    def __init__(self, master, default_dir, default_name, names):
        super().__init__(master, padding=12)
        self.out_var = tk.StringVar(value=default_dir)
        self.name_var = tk.StringVar(value=default_name)
        self.free_var = tk.StringVar(value="2")
        self.paid_var = tk.StringVar(value="3")
        self.doc_var = tk.BooleanVar(value=True)
        self._names = list(names)
        self._build_ui()
        self._refresh_preview()

    # -- 子类实现 ---------------------------------------------------------- #
    def plan(self):
        raise NotImplementedError

    def folder_name(self, name):
        return name

    def generate_program(self, parent, plan, overwrite, with_doc):
        raise NotImplementedError

    # -- 公共界面 ---------------------------------------------------------- #
    def _build_ui(self):
        form = ttk.Frame(self)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="输出位置：").grid(row=0, column=0, sticky="w")
        PathRow(form, self.out_var, "dir", "选择输出文件夹").grid(
            row=0, column=1, sticky="ew", padx=6, pady=2)
        ttk.Label(form,
                  text="会在里面新建一个以软件名命名的文件夹。",
                  foreground="#666").grid(row=1, column=0, columnspan=2,
                                          sticky="w", padx=6)

        ttk.Label(form, text="软件名称：").grid(row=2, column=0, sticky="w")
        self.name_combo = ttk.Combobox(form, textvariable=self.name_var,
                                       state="readonly", width=18,
                                       values=self._names)
        self.name_combo.grid(row=2, column=1, sticky="w", padx=6, pady=2)
        self.name_combo.bind("<<ComboboxSelected>>", self._refresh_preview)

        countbox = ttk.Frame(form)
        countbox.grid(row=3, column=1, sticky="w", padx=6, pady=2)
        ttk.Label(form, text="功能数量：").grid(row=3, column=0, sticky="w")
        ttk.Label(countbox, text="免费").pack(side="left")
        self.free_spin = ttk.Spinbox(countbox, from_=1, to=2, width=4,
                                     textvariable=self.free_var,
                                     command=self._refresh_preview)
        self.free_spin.pack(side="left", padx=(4, 12))
        ttk.Label(countbox, text="收费").pack(side="left")
        self.paid_spin = ttk.Spinbox(countbox, from_=1, to=5, width=4,
                                     textvariable=self.paid_var,
                                     command=self._refresh_preview)
        self.paid_spin.pack(side="left", padx=4)
        self.free_var.trace_add("write", lambda *_a: self._refresh_preview())
        self.paid_var.trace_add("write", lambda *_a: self._refresh_preview())
        ttk.Checkbutton(form, text="同步生成开发文档（开发规范/接口说明）",
                        variable=self.doc_var,
                        command=self._refresh_preview).grid(
            row=4, column=1, sticky="w", padx=6, pady=(4, 0))

        previewbox = ttk.LabelFrame(self, text="将生成", padding=8)
        previewbox.pack(fill="both", expand=True, pady=(10, 0))
        self.preview = tk.Text(previewbox, height=8, wrap="word")
        self.preview.pack(fill="both", expand=True)
        self.preview.configure(state="disabled")

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=8)
        ttk.Button(bar, text=self.BUTTON, command=self.generate).pack(side="left")
        ttk.Button(bar, text="打开输出位置", command=self.open_folder).pack(
            side="left", padx=8)
        self.status = ttk.Label(bar, text="", foreground="#555")
        self.status.pack(side="right")

    def _counts(self):
        try:
            free_count = max(1, int(self.free_var.get()))
        except ValueError:
            free_count = 1
        try:
            paid_count = max(1, int(self.paid_var.get()))
        except ValueError:
            paid_count = 1
        return free_count, paid_count

    def _refresh_preview(self, _event=None):
        try:
            plan = self.plan()
        except Exception:
            return
        lines = ["软件：%s" % plan["name"], "", "免费功能（不需要授权）："]
        lines += ["  %s" % label for _code, label in plan["free"]]
        lines += ["", "收费功能（需要授权）："]
        lines += ["  %s（代号 %s）" % (label, code)
                  for code, label in plan["paid"]]
        lines += ["", "文件：" + "、".join(plan["files"])]
        if self.doc_var.get():
            lines.append(plan.get("doc", "开发文档.md（开发规范、接口说明、调试、打包步骤）"))
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", "\n".join(lines))
        self.preview.configure(state="disabled")

    def generate(self):
        parent = self.out_var.get().strip()
        if not parent:
            messagebox.showwarning("输出位置不对", "请先选择或输入输出位置。")
            return
        try:
            os.makedirs(parent, exist_ok=True)
        except OSError as error:
            messagebox.showerror("不能创建输出目录",
                                 "无法创建：\n%s\n\n%s" % (parent, error))
            return
        if not os.path.isdir(parent):
            messagebox.showwarning("输出位置不对", "请选择一个有效的文件夹。")
            return
        plan = self.plan()
        target = os.path.join(parent, self.folder_name(plan["name"]))
        overwrite = False
        if os.path.isdir(target) and os.listdir(target):
            if not messagebox.askyesno(
                    "目录已存在",
                    "%s 里已经有东西了。\n覆盖生成会覆盖同名文件，继续吗？" % target):
                return
            overwrite = True
        try:
            path = self.generate_program(parent, plan, overwrite,
                                         self.doc_var.get())
        except Exception as error:
            messagebox.showerror("生成失败", str(error))
            return
        self.status.configure(text="已生成：%s" % path, foreground="#0a5a0a")
        self.after_generate(path, plan)

    def after_generate(self, path, plan):
        """生成后把主程序/名称自动填到对应的加壳页。"""

    def open_folder(self):
        path = self.out_var.get().strip()
        if path and os.path.isdir(path):
            os.startfile(path)


class PythonSampleTab(GeneratorTabBase):
    TITLE = "生成 Python 测试代码"
    BUTTON = "生成示例程序"

    def __init__(self, master):
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        default = os.path.join(project_root, "Python示例")
        os.makedirs(default, exist_ok=True)
        super().__init__(master, default, 示例.preset_names()[0],
                         示例.preset_names())

    def plan(self):
        index = max(0, 示例.preset_names().index(self.name_var.get()))
        free_count, paid_count = self._counts()
        data = 示例.plan(index, free_count, paid_count)
        return {
            "name": data["name"],
            "free": data["free"],
            "paid": data["paid"],
            "files": ["主程序.py", "src/context.py"]
                     + ["src/func_%s.py" % code for code, _label in data["paid"]]
                     + ["说明.txt"],
            "index": index,
            "doc": "开发文档.md（开发规范、接口说明、调试、打包步骤）",
        }

    def folder_name(self, name):
        return 示例.folder_name(name)

    def generate_program(self, parent, plan, overwrite, with_doc):
        return 示例.generate(parent, plan["index"],
                             int(self.free_var.get()), int(self.paid_var.get()),
                             overwrite=overwrite, with_doc=with_doc)

    def after_generate(self, path, plan):
        app = self.winfo_toplevel()
        pack = getattr(app, "pack_tab", None)
        if pack is not None:
            pack.main_var.set(os.path.join(path, "主程序.py"))
            pack.name_var.set(plan["name"])


class CSharpSampleTab(GeneratorTabBase):
    TITLE = "生成 C# 测试代码"
    BUTTON = "生成示例程序"

    def __init__(self, master):
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        default = os.path.join(project_root, "CSharp示例")
        os.makedirs(default, exist_ok=True)
        super().__init__(master, default, csharp_sample.DEFAULT_NAME,
                         csharp_sample.names())

    def plan(self):
        free_count, paid_count = self._counts()
        data = csharp_sample.plan(self.name_var.get(), free_count, paid_count)
        return {
            "name": data["name"],
            "free": data["free"],
            "paid": data["paid"],
            "files": data["files"],
            "doc": "开发文档.md（生成结构、功能代号、加壳步骤）",
        }

    def folder_name(self, name):
        return name

    def generate_program(self, parent, plan, overwrite, with_doc):
        return csharp_sample.generate(parent, plan["name"],
                                      int(self.free_var.get()),
                                      int(self.paid_var.get()),
                                      overwrite=overwrite,
                                      with_doc=with_doc)

    def after_generate(self, path, plan):
        app = self.winfo_toplevel()
        pack = getattr(app, "csharp_tab", None)
        if pack is not None:
            pack.main_var.set(os.path.join(path, plan["name"],
                                           plan["name"] + ".csproj"))
            pack.name_var.set(plan["name"])
