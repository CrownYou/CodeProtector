# -*- coding: utf-8 -*-
"""客户机本地存储：DPAPI 加密 + 防时间回拨。

三件东西必须一起保管，所以塞进同一个加密文件：

1. 设备私钥（X25519）—— 泄漏了等于把功能密钥送给别人；
2. 授权 token 文本 —— 是客户资产，丢了他要重新申请；
3. 最后见到的 UTC 时间 —— 只靠系统时钟判断有效期，把表拨回去就能续命，
   所以要记一个"历史最晚时间"，发现时间倒退就拒绝启动。

用 Windows DPAPI（``CryptProtectData``，机器范围）加密：文件被拷到别的
机器上根本解不开，等于顺手又加了一层绑定。
"""
import ctypes
import json
import os
import time
from ctypes import wintypes

from .token import ClockRollback

CRYPTPROTECT_UI_FORBIDDEN = 0x1
CRYPTPROTECT_LOCAL_MACHINE = 0x4

CRYPTPROTECT_LAST_ERROR = 0xFFFFFFFF  # 仅用于可读性

_crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> _Blob:
    buffer = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))


def protect(data: bytes, entropy: bytes = b"") -> bytes:
    """用当前用户的 DPAPI 加密（机器范围）。"""
    out = _Blob()
    entropy_blob = _blob(entropy) if entropy else None
    ok = _crypt32.CryptProtectData(
        ctypes.byref(_blob(data)), "license-store",
        ctypes.byref(entropy_blob) if entropy_blob else None,
        None, None,
        CRYPTPROTECT_UI_FORBIDDEN | CRYPTPROTECT_LOCAL_MACHINE,
        ctypes.byref(out),
    )
    if not ok:
        raise OSError(ctypes.get_last_error(), "DPAPI CryptProtectData 失败")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        _kernel32.LocalFree(out.pbData)


def unprotect(data: bytes, entropy: bytes = b"") -> bytes:
    """解开 DPAPI 加密的数据；拷到别的机器/别的用户会失败。"""
    out = _Blob()
    entropy_blob = _blob(entropy) if entropy else None
    ok = _crypt32.CryptUnprotectData(
        ctypes.byref(_blob(data)), None,
        ctypes.byref(entropy_blob) if entropy_blob else None,
        None, None,
        CRYPTPROTECT_UI_FORBIDDEN | CRYPTPROTECT_LOCAL_MACHINE,
        ctypes.byref(out),
    )
    if not ok:
        raise OSError(ctypes.get_last_error(), "DPAPI CryptUnprotectData 失败")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        _kernel32.LocalFree(out.pbData)


def default_root(product: str) -> str:
    """默认放到 %PROGRAMDATA%\\<产品>\\，普通用户改不动，重装程序也不丢。"""
    base = os.environ.get("PROGRAMDATA") or os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, product)


class Store(object):
    """一份被加密的状态文件。"""

    def __init__(self, product: str, root: str = None, seal: bool = True, entropy: bytes = b"lc-state"):
        self.product = product
        self.root = root or default_root(product)
        self.seal = seal
        self.entropy = entropy
        self.path = os.path.join(self.root, "license.dat")

    # -- 读写 -------------------------------------------------------------- #
    def read(self) -> dict:
        if not os.path.exists(self.path):
            return {}
        with open(self.path, "rb") as handle:
            raw = handle.read()
        try:
            plain = unprotect(raw, self.entropy) if self.seal else raw
            data = json.loads(plain.decode("utf-8"))
        except (OSError, ValueError):
            return {}  # 损坏或换了机器：当作全新状态，走重新激活流程
        return data if isinstance(data, dict) else {}

    def write(self, data: dict) -> None:
        os.makedirs(self.root, exist_ok=True)
        raw = json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
        payload = protect(raw, self.entropy) if self.seal else raw
        temp = self.path + ".tmp"
        with open(temp, "wb") as handle:
            handle.write(payload)
        os.replace(temp, self.path)

    # -- 防回拨 ------------------------------------------------------------ #
    def check_clock(self, data: dict, now: float = None, slack: int = 86400) -> dict:
        """时间只许往前走；倒退超过 ``slack`` 秒视为回拨。

        返回更新后的状态（``last_seen`` 取历史最大值）。
        """
        moment = int(time.time() if now is None else now)
        last_seen = int(data.get("last_seen", 0))
        if last_seen and moment < last_seen - slack:
            raise ClockRollback("检测到系统时间回拨（%s < %s）" % (moment, last_seen))
        data["last_seen"] = max(last_seen, moment)
        return data
