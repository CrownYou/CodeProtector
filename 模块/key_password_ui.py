# -*- coding: utf-8 -*-
"""私钥使用密码的输入窗口：生成、解锁、修改密码。"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import 密钥


class PasswordEntry(ttk.Frame):
    """带“显示密码”开关的密码输入框。"""

    def __init__(self, master, variable, width=22):
        super().__init__(master)
        self.variable = variable
        self.entry = ttk.Entry(self, textvariable=variable, width=width,
                               show="*")
        self.entry.pack(side="left", fill="x", expand=True)
        self.show_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(self, text="显示", variable=self.show_var,
                        command=self._toggle).pack(side="left", padx=(4, 0))

    def _toggle(self):
        self.entry.configure(show="" if self.show_var.get() else "*")


class _PasswordDialog(tk.Toplevel):
    def __init__(self, master, title, lead, confirm=True):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        self.result = None
        self.confirm = confirm
        self.variable = tk.StringVar()
        self.confirm_variable = tk.StringVar()
        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=lead, justify="left",
                  wraplength=360).grid(row=0, column=0, columnspan=2,
                                       sticky="w", pady=(0, 10))
        ttk.Label(body, text="私钥密码：").grid(row=1, column=0, sticky="w")
        PasswordEntry(body, self.variable, 28).grid(
            row=1, column=1, sticky="ew", padx=(6, 0))
        if confirm:
            ttk.Label(body, text="确认密码：").grid(row=2, column=0,
                                                    sticky="w", pady=(6, 0))
            PasswordEntry(body, self.confirm_variable, 28).grid(
                row=2, column=1, sticky="ew", padx=(6, 0), pady=(6, 0))
        ttk.Label(body, text="密码丢失后无法恢复私钥，请务必记住。",
                  foreground="#b00000").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        buttons = ttk.Frame(body)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="确定", command=self._ok).pack(side="left")
        ttk.Button(buttons, text="取消", command=self.destroy).pack(
            side="left", padx=8)
        self.grab_set()
        self.wait_window(self)

    def _ok(self):
        password = self.variable.get()
        if not password:
            messagebox.showwarning("缺密码", "私钥密码不能为空。", parent=self)
            return
        if len(password) < 6:
            messagebox.showwarning("密码太短", "私钥密码至少 6 位。", parent=self)
            return
        if self.confirm and password != self.confirm_variable.get():
            messagebox.showwarning("密码不一致", "两次输入的密码不一致。",
                                   parent=self)
            return
        self.result = password
        self.destroy()


def ask_new_password(master, title="设置私钥密码",
                     lead="为私钥设置使用密码。密码只用于加密私钥，不会写入配置文件。"):
    return _PasswordDialog(master, title, lead, confirm=True).result


def ask_password(master, title="输入私钥密码",
                 lead="该私钥已加密，请输入使用密码。"):
    return _PasswordDialog(master, title, lead, confirm=False).result


class ChangePasswordDialog(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("修改私钥密码")
        self.transient(master)
        self.resizable(False, False)
        self.result = False
        self.path_var = tk.StringVar()
        self.old_var = tk.StringVar()
        self.new_var = tk.StringVar()
        self.new_confirm_var = tk.StringVar()
        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text="私钥文件：").grid(row=0, column=0, sticky="w")
        ttk.Entry(body, textvariable=self.path_var, width=44).grid(
            row=0, column=1, sticky="ew", padx=(6, 0))
        ttk.Button(body, text="浏览…", command=self._browse).grid(
            row=0, column=2, padx=(6, 0))
        ttk.Label(body, text="旧密码：").grid(row=1, column=0, sticky="w",
                                              pady=(8, 0))
        PasswordEntry(body, self.old_var, 30).grid(
            row=1, column=1, columnspan=2, sticky="ew", padx=(6, 0),
            pady=(8, 0))
        ttk.Label(body, text="新密码：").grid(row=2, column=0, sticky="w",
                                              pady=(8, 0))
        PasswordEntry(body, self.new_var, 30).grid(
            row=2, column=1, columnspan=2, sticky="ew", padx=(6, 0),
            pady=(8, 0))
        ttk.Label(body, text="确认新密码：").grid(row=3, column=0, sticky="w",
                                                  pady=(8, 0))
        PasswordEntry(body, self.new_confirm_var, 30).grid(
            row=3, column=1, columnspan=2, sticky="ew", padx=(6, 0),
            pady=(8, 0))
        ttk.Label(body, text="修改密码需要旧密码；修改后旧密码立即失效。",
                  foreground="#666").grid(row=4, column=0, columnspan=3,
                                          sticky="w", pady=(8, 0))
        buttons = ttk.Frame(body)
        buttons.grid(row=5, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="修改密码", command=self._change).pack(
            side="left")
        ttk.Button(buttons, text="取消", command=self.destroy).pack(
            side="left", padx=8)
        self.grab_set()
        self.wait_window(self)

    def _browse(self):
        path = filedialog.askopenfilename(
            title="选择私钥文件",
            filetypes=[("私钥 pem", "*_private.pem"), ("所有文件", "*.*")])
        if path:
            self.path_var.set(path)

    def _change(self):
        path = 密钥.resolve_private(self.path_var.get().strip())
        if not path:
            messagebox.showwarning("缺私钥", "请选择有效的私钥 .pem 文件。",
                                   parent=self)
            return
        new = self.new_var.get()
        if not new:
            messagebox.showwarning("缺新密码", "新密码不能为空。", parent=self)
            return
        if len(new) < 6:
            messagebox.showwarning("密码太短", "新密码至少 6 位。", parent=self)
            return
        if new != self.new_confirm_var.get():
            messagebox.showwarning("密码不一致", "两次输入的新密码不一致。",
                                   parent=self)
            return
        try:
            密钥.change_private_password(path, self.old_var.get(), new)
        except Exception as error:
            messagebox.showerror("修改失败", str(error), parent=self)
            return
        messagebox.showinfo("修改成功",
                            "私钥密码已修改。旧密码立即失效。\n\n%s" % path,
                            parent=self)
        self.result = True
        self.destroy()


def change_password(master):
    return ChangePasswordDialog(master).result
