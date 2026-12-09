# -*- coding: utf-8 -*-
"""Windows 系统时间测试工具（仅用于测试防回拨）。

这个工具会修改本机系统时间，必须由管理员运行。
它不会自动改时间，只有点击按钮才执行。
"""
import ctypes
import datetime
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes
from tkinter import messagebox, ttk

if os.name != "nt":
    raise SystemExit("这个工具只支持 Windows。")

user32 = ctypes.windll.user32
advapi32 = ctypes.windll.advapi32
kernel32 = ctypes.windll.kernel32
TOKEN_ADJUST_PRIVILEGES = 0x0020
TOKEN_QUERY = 0x0008
SE_PRIVILEGE_ENABLED = 0x00000002


# 工具改过时间后，关闭工具或主程序时恢复“真实当前时间”。
_PENDING_RESTORE = False
_BASELINE_WALL = None
_BASELINE_MONO = None


def _ensure_baseline():
    """第一次打开时间工具时记录真实时间基准。"""
    global _BASELINE_WALL, _BASELINE_MONO
    if _BASELINE_WALL is None:
        _BASELINE_WALL = current_local()
        _BASELINE_MONO = time.monotonic()


def real_now():
    """按单调时钟推算真实当前时间，不受系统时间回拨/前拨影响。"""
    _ensure_baseline()
    elapsed = time.monotonic() - _BASELINE_MONO
    return _BASELINE_WALL + datetime.timedelta(seconds=elapsed)


def mark_time_changed():
    global _PENDING_RESTORE
    _ensure_baseline()
    _PENDING_RESTORE = True


def clear_pending_restore():
    global _PENDING_RESTORE
    _PENDING_RESTORE = False


def restore_if_changed():
    """恢复真实当前时间；没有改动时直接返回 True。"""
    if not _PENDING_RESTORE:
        return True
    try:
        set_local_time(real_now())
    except Exception:
        return False
    clear_pending_restore()
    return True


class SYSTEMTIME(ctypes.Structure):
    _fields_ = [
        ("wYear", wintypes.WORD),
        ("wMonth", wintypes.WORD),
        ("wDayOfWeek", wintypes.WORD),
        ("wDay", wintypes.WORD),
        ("wHour", wintypes.WORD),
        ("wMinute", wintypes.WORD),
        ("wSecond", wintypes.WORD),
        ("wMilliseconds", wintypes.WORD),
    ]


class LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class LUID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Luid", LUID), ("Attributes", wintypes.DWORD)]


class TOKEN_PRIVILEGES(ctypes.Structure):
    _fields_ = [("PrivilegeCount", wintypes.DWORD),
                ("Privileges", LUID_AND_ATTRIBUTES * 1)]


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def enable_system_time_privilege():
    """启用 SeSystemtimePrivilege；失败时返回错误码。"""
    token = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(
            kernel32.GetCurrentProcess(),
            TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY,
            ctypes.byref(token)):
        return ctypes.get_last_error()
    try:
        luid = LUID()
        if not advapi32.LookupPrivilegeValueW(
                None, "SeSystemtimePrivilege", ctypes.byref(luid)):
            return ctypes.get_last_error()
        privileges = TOKEN_PRIVILEGES()
        privileges.PrivilegeCount = 1
        privileges.Privileges[0].Luid = luid
        privileges.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED
        if not advapi32.AdjustTokenPrivileges(
                token, False, ctypes.byref(privileges), 0, None, None):
            return ctypes.get_last_error()
        return 0
    finally:
        kernel32.CloseHandle(token)


def local_systemtime():
    value = SYSTEMTIME()
    kernel32.GetLocalTime(ctypes.byref(value))
    return value


def current_local():
    value = local_systemtime()
    return datetime.datetime(
        value.wYear, value.wMonth, value.wDay,
        value.wHour, value.wMinute, value.wSecond)


def set_local_time(moment):
    value = SYSTEMTIME()
    value.wYear = moment.year
    value.wMonth = moment.month
    value.wDay = moment.day
    value.wHour = moment.hour
    value.wMinute = moment.minute
    value.wSecond = moment.second
    value.wMilliseconds = 0
    error = enable_system_time_privilege()
    if error:
        raise OSError(error, "无法启用 SeSystemtimePrivilege，请以管理员身份运行")
    if not kernel32.SetLocalTime(ctypes.byref(value)):
        error = ctypes.get_last_error()
        raise OSError(error, "SetLocalTime 失败，请确认以管理员身份运行")


class TimeToolWindow(tk.Toplevel):
    def __init__(self, master=None):
        super().__init__(master)
        if master is not None:
            self.transient(master)
        self.title("系统时间测试工具（管理员）")
        self.geometry("660x580")
        self.resizable(False, False)
        self.original = current_local()
        _ensure_baseline()
        self.days_var = tk.StringVar(value="1")
        self._clock_job = None
        self._stop_clock = threading.Event()
        self._clock_thread = None
        self.protocol("WM_DELETE_WINDOW", self.close_with_restore)
        self.entry_var = tk.StringVar(
            value=self.original.strftime("%Y-%m-%d %H:%M:%S"))

        header = ttk.Frame(self, padding=14)
        header.pack(fill="x")
        ttk.Label(header, text="系统时间测试工具",
                  font=("Microsoft YaHei UI", 15, "bold")).pack(anchor="w")
        ttk.Label(
            header,
            text="仅用于测试防回拨逻辑。修改会影响整台电脑和所有正在运行的程序。",
            foreground="#b00000").pack(anchor="w", pady=(4, 0))

        body = ttk.LabelFrame(self, text="当前系统时间", padding=12)
        body.pack(fill="x", padx=14)
        self.now_var = tk.StringVar()
        ttk.Label(body, textvariable=self.now_var,
                  font=("Consolas", 12)).pack(anchor="w")
        self.admin_var = tk.StringVar()
        ttk.Label(body, textvariable=self.admin_var,
                  foreground="#666").pack(anchor="w", pady=(4, 0))

        form = ttk.LabelFrame(self, text="目标时间", padding=12)
        form.pack(fill="x", padx=14, pady=(10, 0))
        ttk.Label(form, text="YYYY-MM-DD HH:MM:SS").pack(anchor="w")
        entry_row = ttk.Frame(form)
        entry_row.pack(fill="x", pady=(6, 0))
        ttk.Entry(entry_row, textvariable=self.entry_var, width=24,
                  font=("Consolas", 11)).pack(side="left", fill="x", expand=True)
        ttk.Button(entry_row, text="确认设置时间",
                   command=self.apply_entry).pack(side="left", padx=(8, 0))

        quick = ttk.Frame(self)
        quick.pack(fill="x", padx=14, pady=(10, 0))
        for label, seconds in (
                ("-1 天", -86400), ("-1 小时", -3600),
                ("+1 小时", 3600), ("+1 天", 86400)):
            ttk.Button(quick, text=label,
                       command=lambda s=seconds: self.shift(s)).pack(
                side="left", padx=(0, 6))

        days_row = ttk.Frame(self)
        days_row.pack(fill="x", padx=14, pady=(10, 0))
        ttk.Label(days_row, text="天数：").pack(side="left")
        ttk.Spinbox(days_row, from_=1, to=3650, textvariable=self.days_var,
                    width=6).pack(side="left", padx=(4, 10))
        ttk.Button(days_row, text="往前拨",
                   command=lambda: self.shift_days(-1)).pack(
            side="left", padx=(0, 6))
        ttk.Button(days_row, text="往后拨",
                   command=lambda: self.shift_days(1)).pack(
            side="left", padx=(0, 6))

        actions = ttk.Frame(self)
        actions.pack(fill="x", padx=14, pady=(12, 0))
        ttk.Button(actions, text="刷新当前时间",
                   command=self._refresh_now).pack(side="left")
        ttk.Button(actions, text="一键恢复真实当前时间",
                   command=self.restore_now).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="打开 Windows 日期设置",
                   command=self.open_settings).pack(side="left", padx=8)

        self.status_var = tk.StringVar(value="就绪。")
        ttk.Label(self, textvariable=self.status_var,
                  foreground="#0a5a0a").pack(anchor="w", padx=14, pady=(12, 0))
        ttk.Label(
            self,
            text="提示：关闭本工具或主界面时会尝试自动恢复真实当前时间。",
            foreground="#666").pack(anchor="w", padx=14, pady=(4, 0))

        self._refresh_now()
        self._clock_thread = threading.Thread(
            target=self._clock_worker, name="time-tool-clock",
            daemon=True)
        self._clock_thread.start()

    def _refresh_now(self):
        if not self.winfo_exists():
            return
        try:
            self.now_var.set(current_local().strftime("%Y-%m-%d %H:%M:%S"))
            self.admin_var.set("权限：" + ("管理员" if is_admin()
                                        else "普通用户（不能修改时间）"))
        except Exception as error:
            self.now_var.set("读取失败：%s" % error)

    def _set_now_text(self, text, admin):
        if not self.winfo_exists():
            return
        self.now_var.set(text)
        self.admin_var.set(admin)

    def _clock_worker(self):
        """线程读取时间后投递到 Tk，不再依赖会被系统时间影响的 after 定时器。"""
        while not self._stop_clock.wait(0.5):
            try:
                text = current_local().strftime("%Y-%m-%d %H:%M:%S")
                admin = "权限：" + ("管理员" if is_admin()
                                    else "普通用户（不能修改时间）")
            except Exception:
                text, admin = "读取失败", "权限：未知"
            try:
                self.after(0, self._set_now_text, text, admin)
            except (tk.TclError, RuntimeError):
                break

    def update_clock(self):
        self._refresh_now()

    def apply_moment(self, moment, confirm=True, restore=False):
        if not is_admin():
            messagebox.showwarning(
                "需要管理员",
                "修改系统时间需要管理员权限。\n"
                "请关闭工具，右键以管理员身份运行。", parent=self)
            return False
        if confirm and not messagebox.askyesno(
                "确认修改系统时间",
                "即将把系统时间改为：\n\n%s\n\n"
                "这会影响整台电脑。继续吗？"
                % moment.strftime("%Y-%m-%d %H:%M:%S"), parent=self):
            return False
        try:
            set_local_time(moment)
        except Exception as error:
            messagebox.showerror("修改失败", str(error), parent=self)
            self.status_var.set("修改失败：%s" % error)
            return False
        if restore:
            clear_pending_restore()
        else:
            mark_time_changed()
        self.entry_var.set(moment.strftime("%Y-%m-%d %H:%M:%S"))
        self.status_var.set("已修改为：%s" % moment.strftime("%Y-%m-%d %H:%M:%S"))
        self._refresh_now()
        return True

    def apply_entry(self):
        text = self.entry_var.get().strip()
        try:
            moment = datetime.datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            messagebox.showwarning("格式不对",
                                   "请输入 YYYY-MM-DD HH:MM:SS，例如：\n"
                                   "2026-12-08 10:30:00", parent=self)
            return
        self.apply_moment(moment)

    def shift(self, seconds):
        target = current_local() + datetime.timedelta(seconds=seconds)
        self.entry_var.set(target.strftime("%Y-%m-%d %H:%M:%S"))
        self.apply_moment(target)

    def shift_days(self, direction):
        try:
            days = int(self.days_var.get().strip())
        except ValueError:
            messagebox.showwarning("天数不对", "请输入正整数天数。", parent=self)
            return
        if days <= 0:
            messagebox.showwarning("天数不对", "天数必须大于 0。", parent=self)
            return
        self.shift(direction * days * 86400)

    def restore_now(self):
        target = real_now()
        self.entry_var.set(target.strftime("%Y-%m-%d %H:%M:%S"))
        self.apply_moment(target, confirm=False, restore=True)

    def close_with_restore(self):
        """关闭工具前自动恢复被测试改动过的时间。"""
        if not restore_if_changed():
            messagebox.showerror(
                "恢复时间失败",
                "工具改过系统时间，但自动恢复失败。\n"
                "请以管理员身份运行后手动恢复，或点“一键恢复真实当前时间”。",
                parent=self)
            return
        if self._clock_job is not None:
            try:
                self.after_cancel(self._clock_job)
            except tk.TclError:
                pass
            self._clock_job = None
        self._stop_clock.set()
        if self._clock_job is not None:
            try:
                self.after_cancel(self._clock_job)
            except tk.TclError:
                pass
            self._clock_job = None
        self.destroy()
        return True

    def open_settings(self):
        try:
            subprocess.Popen(["cmd", "/c", "start", "",
                              "ms-settings:dateandtime"])
        except Exception as error:
            messagebox.showerror("打开失败", str(error), parent=self)


def open_tool(master):
    """供设置页打开；返回 Toplevel 窗口。"""
    return TimeToolWindow(master)


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    window = TimeToolWindow(root)

    def close_app():
        if window.close_with_restore():
            root.destroy()

    window.protocol("WM_DELETE_WINDOW", close_app)
    root.mainloop()
