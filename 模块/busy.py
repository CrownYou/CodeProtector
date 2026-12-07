# -*- coding: utf-8 -*-
"""Tkinter 后台任务 + 动态进度提示。"""
import queue
import threading
import time


class BusyIndicator:
    """在后台线程执行阻塞任务，主线程只负责转圈和回调。"""

    FRAMES = ("/", "|", "\\", "-")

    def __init__(self, widget, variable, buttons=()):
        self.widget = widget
        self.variable = variable
        self.buttons = tuple(buttons)
        self.queue = queue.Queue()
        self.running = False
        self._label = ""
        self._started = 0.0
        self._frame = 0
        self._thread = None
        self._after_id = None

    def start(self, label, work, on_success, on_error):
        if self.running:
            return False
        self.running = True
        self.on_success = on_success
        self.on_error = on_error
        self._label = label
        self._started = time.monotonic()
        self._frame = 0
        self.variable.set(label + " /  0.0s")
        for button in self.buttons:
            try:
                button.state(["disabled"])
            except Exception:
                pass
        self._thread = threading.Thread(
            target=self._run, args=(work,), daemon=True)
        self._thread.start()
        self._tick()
        return True

    def _run(self, work):
        try:
            self.queue.put(("ok", work()))
        except BaseException as error:      # noqa: BLE001 - 交回主线程处理
            self.queue.put(("error", error))

    def _tick(self):
        if not self.running:
            return
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                self._finish(kind, payload)
                return
        except queue.Empty:
            pass
        elapsed = time.monotonic() - self._started
        self._frame = (self._frame + 1) % len(self.FRAMES)
        self.variable.set("%s %s  %.1fs" % (
            self._label, self.FRAMES[self._frame], elapsed))
        self._after_id = self.widget.after(120, self._tick)

    def _finish(self, kind, payload):
        self.running = False
        self.variable.set("")
        for button in self.buttons:
            try:
                button.state(["!disabled"])
            except Exception:
                pass
        if kind == "ok":
            self.on_success(payload)
        else:
            self.on_error(payload)

    # 由 start 注入，避免子类化；保留属性便于调试。
    on_success = staticmethod(lambda result: None)
    on_error = staticmethod(lambda error: None)

    def stop(self):
        self.running = False
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
