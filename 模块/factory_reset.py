# -*- coding: utf-8 -*-
"""设置页的“恢复出厂设置”：分类勾选后清理本机工具数据。"""
import os
import sys
import tkinter as tk
from tkinter import messagebox, ttk

from runtime_paths import app_dir, resource_dir

# 模块/factory_reset.py -> 资源模块目录和用户数据根
_MODULE_DIR = os.path.join(resource_dir(), "模块")
_PROJECT_ROOT = app_dir()
for _path in (_MODULE_DIR, _PROJECT_ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import 重置  # noqa: E402


class FactoryResetDialog(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("恢复出厂设置")
        self.transient(master)
        self.resizable(False, False)
        self.result = None
        self.variables = {}
        self.counts = {}
        self.targets = 重置.category_targets()

        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="选择要清理的数据（默认全选）：",
                  font=("Microsoft YaHei UI", 10, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 8))
        for row, (key, label, desc) in enumerate(重置.CATEGORY_INFO, 1):
            var = tk.BooleanVar(value=True)
            self.variables[key] = var
            ttk.Checkbutton(body, text=label, variable=var).grid(
                row=row, column=0, sticky="w", pady=(4, 0))
            count = len(self.targets.get(key, []))
            ttk.Label(body, text="%s（%d 项）" % (desc, count),
                      foreground="#666").grid(
                row=row, column=1, sticky="w", padx=(12, 0), pady=(4, 0))
        ttk.Label(
            body,
            text="清理不可恢复。密钥、产品登记、发证数据库被清理后，旧授权将无法续签。",
            foreground="#b00000", wraplength=420, justify="left").grid(
            row=len(重置.CATEGORY_INFO) + 1, column=0, columnspan=2,
            sticky="w", pady=(10, 0))
        buttons = ttk.Frame(body)
        buttons.grid(row=len(重置.CATEGORY_INFO) + 2, column=0,
                     columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="清理", command=self._run).pack(side="left")
        ttk.Button(buttons, text="取消", command=self.destroy).pack(
            side="left", padx=8)
        self.grab_set()
        self.wait_window(self)

    def _run(self):
        selected = [key for key, var in self.variables.items() if var.get()]
        if not selected:
            messagebox.showwarning("没选类别", "至少勾选一项要清理的数据。",
                                   parent=self)
            return
        targets = []
        for key in selected:
            targets.extend(self.targets.get(key, []))
        targets = 重置.prune(targets)
        if not targets:
            messagebox.showinfo("没有可清理项", "所选类别当前没有数据。",
                                parent=self)
            return
        preview = "\n".join(重置.describe(path) for path in targets[:12])
        if len(targets) > 12:
            preview += "\n…… 共 %d 项" % len(targets)
        if not messagebox.askyesno(
                "确认恢复出厂设置",
                "将删除以下数据，且不可恢复：\n\n%s\n\n继续吗？" % preview,
                parent=self):
            return
        failed = []
        for path in targets:
            if not 重置.remove(path):
                failed.append(path)
        self.result = {"removed": len(targets) - len(failed),
                       "failed": failed}
        if failed:
            messagebox.showwarning(
                "部分清理失败",
                "成功 %d 项，失败 %d 项。\n失败项可能正在被占用，关闭工具后重试。"
                % (len(targets) - len(failed), len(failed)), parent=self)
        else:
            messagebox.showinfo(
                "恢复完成",
                "已清理 %d 项。\n\n建议关闭并重新打开工具，让界面重新加载。"
                % len(targets), parent=self)
        self.destroy()


def run(master):
    return FactoryResetDialog(master).result
