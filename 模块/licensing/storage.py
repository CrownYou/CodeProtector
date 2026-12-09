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
import hashlib
import json
import os
import time
from ctypes import wintypes

from .token import ClockRevoked, ClockRollback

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
        if isinstance(data, dict) and data.get("state_checksum"):
            expected = data.get("state_checksum")
            body = dict(data)
            body.pop("state_checksum", None)
            actual = hashlib.sha256(
                json.dumps(body, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":")).encode("utf-8")).hexdigest()
            if expected != actual:
                return {}
        return data if isinstance(data, dict) else {}

    def write(self, data: dict) -> None:
        os.makedirs(self.root, exist_ok=True)
        data = dict(data)
        data["state_salt"] = data.get("state_salt") or hashlib.sha256(
            os.urandom(16)).hexdigest()[:32]
        body = dict(data)
        body.pop("state_checksum", None)
        data["state_checksum"] = hashlib.sha256(
            json.dumps(body, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")).hexdigest()
        raw = json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
        payload = protect(raw, self.entropy) if self.seal else raw
        temp = self.path + ".tmp"
        with open(temp, "wb") as handle:
            handle.write(payload)
        os.replace(temp, self.path)

    # -- 防回拨 ------------------------------------------------------------ #
    WINDOW_SECONDS = 3600
    MAX_BACKWARD = 1200
    MAX_STRIKES = 3
    RESTORE_SLACK = 5

    def check_clock(self, data: dict, now: float = None) -> dict:
        """记录 UTC 回拨事件，返回更新后的状态。

        规则：
        - 连续 1 小时滑动窗口内累计回拨 > 20 分钟，记一次异常；
        - 同一个回拨事件只记一次，不随每秒检查重复计数；
        - 时间回到历史最晚时间后，本次事件结束；
        - 第三次异常写入 revoked，收费功能由上层拒绝。
        """
        moment = int(time.time() if now is None else now)
        last_seen = int(data.get("last_seen", 0))
        last_clock = int(data.get("last_clock", last_seen or moment))
        events = data.get("rollback_events")
        if not isinstance(events, list):
            events = []
        events = [item for item in events
                  if isinstance(item, dict)
                  and isinstance(item.get("seconds"), (int, float))]

        delta = 0
        if last_clock and moment < last_clock:
            delta = last_clock - moment
        if delta > 0:
            # 用历史最晚时间作为事件时间，避免回拨后窗口跟着倒退。
            events.append({"at": max(moment, last_seen), "seconds": int(delta)})
        data["last_clock"] = moment

        timeline = max(moment, last_seen)
        events = [item for item in events
                  if timeline - int(item.get("at", 0)) <= self.WINDOW_SECONDS]
        total = sum(int(item.get("seconds", 0)) for item in events)
        data["rollback_events"] = events
        data["rollback_total"] = total
        data["last_seen"] = max(last_seen, moment)

        if total > self.MAX_BACKWARD:
            strikes = int(data.get("rollback_strikes", 0)) + 1
            data["rollback_strikes"] = strikes
            data["rollback_counted"] = False
            # 本次异常已经记过一次；清空累计量，下一次继续回拨才会记下一次。
            data["rollback_events"] = []
            data["rollback_total"] = 0
            if not data.get("grace_active"):
                data["grace_active"] = True
                data["grace_anchor"] = moment
            if strikes >= self.MAX_STRIKES:
                data["revoked"] = True
                token = data.get("token") or ""
                revoked_hash = (
                    hashlib.sha256(token.encode("utf-8")).hexdigest()
                    if token else "")
                data["revoked_token_hash"] = revoked_hash
                if revoked_hash:
                    used = data.get("used_token_hashes")
                    if not isinstance(used, list):
                        used = []
                    if revoked_hash not in used:
                        used.append(revoked_hash)
                    data["used_token_hashes"] = used[-20:]
                data["clock_warning"] = (
                    "检测到第 %d 次异常回拨，收费授权已停止。" % strikes)
            else:
                data["clock_warning"] = (
                    "检测到第 %d 次异常回拨；请在 5 分钟内把时间调回，"
                    "否则将按异常触发时间继续倒计时。第三次将停止收费授权。"
                    % strikes)

        # 时间已经回到回拨前的历史最晚时间，说明本次事件结束。
        # 留几秒误差，避免界面轮询/取整导致“刚好差 1 秒”清不掉警告。
        if last_seen and moment + self.RESTORE_SLACK >= last_seen:
            data["rollback_counted"] = False
            data["rollback_events"] = []
            data["rollback_total"] = 0
            data["clock_warning"] = ""
            data["grace_active"] = False
            data["grace_anchor"] = 0

        data["state_salt"] = data.get("state_salt") or hashlib.sha256(
            os.urandom(16)).hexdigest()[:32]
        return data
