# -*- coding: utf-8 -*-
"""客户机侧：设备身份、激活、加载受控功能模块。

典型用法（主程序里）::

    from licensing import Device

    device = Device("copyhelper", open("keys/ed25519_public.pem", "rb").read())
    if not device.current():            # 未激活/过期/换了机器
        print(device.request_code())    # 让用户把这串发给厂商
    device.activate(用户粘贴的授权码)
    export = device.unlock("export", "mod")   # 没授权就是抛异常，函数根本不存在
"""
import hashlib
import json
import os
import threading
import time

from . import featurekit, fingerprint, token as tokenlib
from ._util import b64u, unb64u, canonical
from .storage import Store, protect


class Device(object):
    """一台客户机上的授权状态。

    ``seal=True`` 时本地状态用 DPAPI 加密；测试里可以关掉。
    """

    def __init__(self, product: str, issuer_public_key, root: str = None,
                 seal: bool = True, clock_slack: int = 86400, salt: str = None,
                 machine: dict = None):
        self.product = product
        self.issuer_public_key = tokenlib.load_public_key(issuer_public_key)
        self.clock_slack = clock_slack
        self._salt = salt
        # 仅用于演示/测试：伪造一台"别的电脑"的指纹。真实运行时不要传。
        self._machine_override = machine
        self.store = Store(product, root=root, seal=seal)
        self._state_cache = None
        self._device_key = None
        self._modules = {}
        self._mono_start = time.monotonic()
        self._lock = threading.RLock()
        self._mono_base = 0.0
        self._effective_now = 0.0
        self._grace_started = None
        self.clock_warning = ""
        self.rollback_strikes = 0
        self.revoked = False

    # -- 本地状态 ---------------------------------------------------------- #
    def _state(self) -> dict:
        if self._state_cache is None:
            self._state_cache = self.store.read()
        return self._state_cache

    def _flush(self) -> None:
        self.store.write(self._state())

    def _effective_time(self, state: dict, raw: float) -> float:
        last_seen = int(state.get("last_seen", 0))
        if not self._mono_base:
            self._mono_base = max(float(raw), float(last_seen))
        monotonic_now = self._mono_base + (time.monotonic() - self._mono_start)
        return max(float(raw), float(last_seen), monotonic_now)

    def _sync_clock_state(self, state: dict) -> None:
        self.clock_warning = str(state.get("clock_warning") or "")
        self.rollback_strikes = int(state.get("rollback_strikes", 0))
        self.revoked = bool(state.get("revoked"))

    def _apply_grace(self, state: dict, raw: float) -> None:
        """异常回拨后给 5 分钟恢复时间；超时后从异常触发时间继续倒计时。"""
        if not state.get("grace_active"):
            self._grace_started = None
            return
        last_seen = int(state.get("last_seen", 0))
        if last_seen and raw + 5 >= last_seen:
            state["grace_active"] = False
            state["grace_anchor"] = 0
            self._grace_started = None
            return
        if self._grace_started is None:
            self._grace_started = time.monotonic()
            return
        if time.monotonic() - self._grace_started < 300:
            return
        anchor = int(state.get("grace_anchor") or raw)
        state["last_seen"] = anchor
        state["last_clock"] = int(raw)
        state["grace_active"] = False
        state["grace_anchor"] = 0
        state["clock_warning"] = (
            "时间未在 5 分钟内恢复，已按异常触发时间继续倒计时。")
        self._mono_base = 0.0
        self._grace_started = None

    def device_key(self) -> tokenlib.DeviceKey:
        """设备密钥，首次使用时生成并和授权一起加密保存。"""
        if self._device_key is None:
            raw = self._state().get("dkey")
            if raw:
                self._device_key = tokenlib.DeviceKey.from_bytes(unb64u(raw))
            else:
                self._device_key = tokenlib.DeviceKey()
                self._state()["dkey"] = b64u(self._device_key.to_bytes())
                self._flush()
        return self._device_key

    def machine(self) -> dict:
        """当前机器身份（哈希后的组件）。"""
        if self._machine_override is not None:
            return self._machine_override
        return fingerprint.identity(self.product, salt=self._salt)

    # -- 申请 -------------------------------------------------------------- #
    def current_features(self, now: float = None) -> dict:
        """本机授权里的功能 → 到期时间戳（永久用 token 的总到期）。

        还没激活或校验不过时返回空字典。已经过期的功能也会带上原来的到期时间，
        厂家发证时就能显示"已过期"，而不是当成"没买过"。
        """
        moment = time.time() if now is None else now
        try:
            entitlement = self.current(moment)
        except tokenlib.LicenseError:
            return {}
        return {name: int(entitlement.feature_expiry(name) or entitlement.expires_at)
                for name in entitlement.features}

    def request_code(self) -> str:
        """设备请求码：交给厂商去签发。含设备公钥，不含任何私密信息。

        ``have`` 里带上"本机当前有哪些功能、各到什么时候"，
        厂家发证时就能保留客户已经买过的功能，不会一续期就把它弄丢。
        """
        data = {"v": 1, "prod": self.product,
                "pub": b64u(self.device_key().public_bytes()),
                "id": self.machine()["id"], "cmp": self.machine()["cmp"],
                "n": b64u(os.urandom(8)),
                "have": self.current_features()}
        return "%s.%s" % (tokenlib.REQUEST_PREFIX, b64u(canonical(data)))

    # -- 激活 -------------------------------------------------------------- #
    def _backup_previous(self, old_token: str) -> None:
        """激活新授权前，把旧授权备份到 历史/ 目录，方便日后回滚。"""
        try:
            serial = tokenlib.split_token(old_token)[0].get("serial") or "previous"
        except tokenlib.LicenseError:
            serial = "previous"
        folder = os.path.join(self.store.root, "历史")
        os.makedirs(folder, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        record = {"token": old_token, "serial": serial,
                  "backed_up_at": stamp, "note": "激活新授权前的自动备份"}
        plain = json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8")
        encrypted = protect(plain, b"lc-history")
        path = os.path.join(folder, "%s-%s.bin" % (serial, stamp))
        with open(path, "wb") as handle:
            handle.write(encrypted)

    def activate(self, token_text: str, now: float = None) -> tokenlib.Entitlement:
        """校验并保存授权。校验不过不会落盘。"""
        moment = time.time() if now is None else now
        token_text = token_text.strip()
        token_hash = hashlib.sha256(token_text.encode("utf-8")).hexdigest()
        state = self._state()
        used = state.get("used_token_hashes")
        if not isinstance(used, list):
            used = []
        if token_hash in used:
            raise tokenlib.LicenseError("这个授权码已经使用过了，请向厂家申请新授权码。")
        if state.get("revoked") and token_hash == state.get("revoked_token_hash"):
            raise tokenlib.ClockRevoked("这个授权码已被取消授权，请向厂家申请新授权码。")

        entitlement = tokenlib.verify_token(token_text, self.issuer_public_key,
                                            self.product, self.machine(), now=moment)
        # 尽早暴露"授权不是发给这台机器的"：真解一次密钥，失败就拒绝保存
        for feature in entitlement.features:
            if entitlement.has(feature, moment):
                entitlement.feature_key(feature, self.device_key(), moment)

        # 新授权码可以清除 revoked 和 strike 记录；旧 token 哈希仍保留。
        state["revoked"] = False
        state["revoked_token_hash"] = ""
        state["rollback_strikes"] = 0
        state["rollback_counted"] = False
        state["rollback_events"] = []
        state["rollback_total"] = 0
        state["clock_warning"] = ""
        old_token = (state.get("token") or "").strip()
        if old_token and old_token != token_text:
            try:
                self._backup_previous(old_token)
            except OSError:
                pass                      # 备份失败不阻止激活
        used = [item for item in used if isinstance(item, str) and item]
        if old_token and old_token != token_text:
            old_hash = hashlib.sha256(old_token.encode("utf-8")).hexdigest()
            if old_hash not in used:
                used.append(old_hash)
        used.append(token_hash)
        state["used_token_hashes"] = used[-20:]
        state["token"] = token_text
        state["serial"] = entitlement.serial
        # 新授权码从当前真实时间重新起算，避免旧测试留下的未来 last_seen
        # 把新授权里的短周期功能直接判成过期。
        state["last_seen"] = int(moment)
        state["last_clock"] = int(moment)
        state["rollback_events"] = []
        state["rollback_total"] = 0
        state["grace_active"] = False
        state["grace_anchor"] = 0
        self.store.check_clock(state, moment)
        self._mono_base = 0.0
        self._grace_started = None
        self._sync_clock_state(state)
        self._flush()
        return entitlement

    # -- 日常校验 ---------------------------------------------------------- #
    def current(self, now: float = None) -> tokenlib.Entitlement:
        """读取已保存的授权并重新校验（每次启动都要重新验，不要信缓存）。"""
        with self._lock:
            return self._current_unlocked(now)

    def _current_unlocked(self, now: float = None) -> tokenlib.Entitlement:
        state = self._state()
        token_text = state.get("token")
        if not token_text:
            raise tokenlib.LicenseError("尚未激活")
        moment = time.time() if now is None else now
        self.store.check_clock(state, moment)
        self._apply_grace(state, moment)
        self._sync_clock_state(state)
        if state.get("revoked"):
            self._flush()
            raise tokenlib.ClockRevoked(
                "已封禁：检测到第 %d 次异常回拨，收费授权已停止。"
                "请联系厂家重新发授权码。" % self.rollback_strikes)
        effective = self._effective_time(state, moment)
        state["last_seen"] = max(int(state.get("last_seen", 0)), int(effective))
        entitlement = tokenlib.verify_token(token_text, self.issuer_public_key,
                                            self.product, self.machine(),
                                            now=effective)
        self._effective_now = effective
        self._flush()
        return entitlement

    def status(self, now: float = None) -> dict:
        """给界面用的状态摘要，不抛异常。"""
        try:
            entitlement = self.current(now)
        except tokenlib.LicenseError as error:
            return {"ok": False, "reason": type(error).__name__, "message": str(error),
                    "activated": bool(self._state().get("token")),
                    "clock_warning": self.clock_warning,
                    "rollback_strikes": self.rollback_strikes,
                    "revoked": self.revoked}
        now = self._effective_now or (time.time() if now is None else now)
        return {"ok": True, "reason": "OK", "message": "授权有效",
                "activated": True, "entitlement": entitlement,
                "kind": entitlement.kind, "is_trial": entitlement.is_trial,
                "days_left": entitlement.days_left(now),
                "permanent": entitlement.is_permanent(now),
                "now": now,
                "clock_warning": self.clock_warning,
                "rollback_strikes": self.rollback_strikes,
                "revoked": self.revoked,
                "summary": entitlement.summary()}

    # -- 受控功能 ---------------------------------------------------------- #
    def unlock(self, feature: str, module_dir: str, now: float = None):
        """解密并加载一个受控功能模块。

        没有该功能授权时，拿不到密钥、读不出明文，函数根本不会出现。
        """
        if feature in self._modules:
            self.current(now)   # 已加载的功能也要重新检查时钟/授权
            return self._modules[feature]
        entitlement = self.current(now)
        moment = self._effective_now if now is None else now
        key = entitlement.feature_key(feature, self.device_key(), moment)
        module = featurekit.load_module(feature, key, os.path.join(module_dir, feature + ".bin"))
        self._modules[feature] = module
        return module

    def has(self, feature: str, now: float = None) -> bool:
        try:
            entitlement = self.current(now)
            moment = self._effective_now if now is None else now
            return entitlement.has(feature, moment)
        except tokenlib.LicenseError:
            return False

    def stored_serial(self) -> str:
        """只用于显示：把已保存授权里的序列号读出来（不表示授权有效）。"""
        text = self._state().get("token")
        if not text:
            return ""
        try:
            return tokenlib.split_token(text)[0].get("serial", "")
        except tokenlib.LicenseError:
            return ""
