# -*- coding: utf-8 -*-
"""Python/C# 加壳页共用的功能别名对话框与登记读写。"""
import tkinter as tk
from tkinter import ttk

import 产品登记


def load_aliases(product, codes):
    """只取当前功能集合里的别名。"""
    known = 产品登记.aliases_of(product)
    return {code: known[code] for code in codes if known.get(code)}


def save_aliases(product, name, codes, aliases):
    """有登记就只更新别名；还没登记就先建一条，保证下次能读回。"""
    if 产品登记.name_of(product):
        产品登记.set_aliases(product, aliases)
    else:
        产品登记.register(product, name, list(codes), aliases=aliases)


class AliasDialog(tk.Toplevel):
    """通用别名编辑窗口；rows 是 [(代号, 文件说明)]。"""

    def __init__(self, master, rows, aliases, title="别名管理", note=""):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        self.result = None
        self.variables = {}
        ttk.Label(
            self, text="源码里已有名称时以源码为准；这里只给没有源码元数据的老功能兜底：",
            foreground="#666").grid(
            row=0, column=0, columnspan=3, sticky="w", padx=12, pady=(12, 4))
        start_row = 1
        if note:
            ttk.Label(self, text=note, foreground="#0a5a0a",
                      justify="left").grid(
                row=1, column=0, columnspan=3, sticky="w",
                padx=12, pady=(0, 8))
            start_row = 2
        for index, (code, description) in enumerate(rows, start_row):
            ttk.Label(self, text=code).grid(
                row=index, column=0, sticky="w", padx=12, pady=3)
            ttk.Label(self, text=description, foreground="#777").grid(
                row=index, column=1, sticky="w", padx=(0, 6))
            var = tk.StringVar(value=aliases.get(code, ""))
            ttk.Entry(self, textvariable=var, width=26).grid(
                row=index, column=2, sticky="ew", padx=(0, 12), pady=3)
            self.variables[code] = var
        buttons = ttk.Frame(self)
        buttons.grid(row=start_row + len(rows), column=0, columnspan=3,
                     sticky="e", padx=12, pady=12)
        ttk.Button(buttons, text="保存", command=self._save).pack(side="left")
        ttk.Button(buttons, text="取消", command=self.destroy).pack(
            side="left", padx=8)
        self.grab_set()
        self.wait_window(self)

    def _save(self):
        self.result = {code: var.get().strip()
                       for code, var in self.variables.items()
                       if var.get().strip()}
        self.destroy()


def ask(master, rows, aliases, title="别名管理", note=""):
    """打开对话框，返回新别名 dict；取消返回 None。"""
    dialog = AliasDialog(master, rows, aliases, title, note)
    return dialog.result
