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
import json
import os
import time

from . import featurekit, fingerprint, token as tokenlib
from ._util import b64u, unb64u, canonical
from .storage import Store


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

    # -- 本地状态 ---------------------------------------------------------- #
    def _state(self) -> dict:
        if self._state_cache is None:
            self._state_cache = self.store.read()
        return self._state_cache

    def _flush(self) -> None:
        self.store.write(self._state())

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
        path = os.path.join(folder, "%s-%s.json" % (serial, stamp))
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False, indent=2)

    def activate(self, token_text: str, now: float = None) -> tokenlib.Entitlement:
        """校验并保存授权。校验不过不会落盘。"""
        moment = time.time() if now is None else now
        entitlement = tokenlib.verify_token(token_text, self.issuer_public_key,
                                            self.product, self.machine(), now=moment)
        # 尽早暴露"授权不是发给这台机器的"：真解一次密钥，失败就拒绝保存
        for feature in entitlement.features:
            entitlement.feature_key(feature, self.device_key(), moment)
        state = self._state()
        old_token = (state.get("token") or "").strip()
        if old_token and old_token != token_text.strip():
            try:
                self._backup_previous(old_token)
            except OSError:
                pass                      # 备份失败不阻止激活
        state["token"] = token_text.strip()
        state["serial"] = entitlement.serial
        self.store.check_clock(state, moment, self.clock_slack)
        self._flush()
        return entitlement

    # -- 日常校验 ---------------------------------------------------------- #
    def current(self, now: float = None) -> tokenlib.Entitlement:
        """读取已保存的授权并重新校验（每次启动都要重新验，不要信缓存）。"""
        state = self._state()
        token_text = state.get("token")
        if not token_text:
            raise tokenlib.LicenseError("尚未激活")
        moment = time.time() if now is None else now
        entitlement = tokenlib.verify_token(token_text, self.issuer_public_key,
                                            self.product, self.machine(), now=moment)
        self.store.check_clock(state, moment, self.clock_slack)
        self._flush()
        return entitlement

    def status(self, now: float = None) -> dict:
        """给界面用的状态摘要，不抛异常。"""
        try:
            entitlement = self.current(now)
        except tokenlib.LicenseError as error:
            return {"ok": False, "reason": type(error).__name__, "message": str(error),
                    "activated": bool(self._state().get("token"))}
        return {"ok": True, "reason": "OK", "message": "授权有效",
                "activated": True, "entitlement": entitlement,
                "kind": entitlement.kind, "is_trial": entitlement.is_trial,
                "days_left": entitlement.days_left(now),
                "permanent": entitlement.is_permanent(now),
                "summary": entitlement.summary()}

    # -- 受控功能 ---------------------------------------------------------- #
    def unlock(self, feature: str, module_dir: str, now: float = None):
        """解密并加载一个受控功能模块。

        没有该功能授权时，拿不到密钥、读不出明文，函数根本不会出现。
        """
        if feature in self._modules:
            return self._modules[feature]
        entitlement = self.current(now)
        key = entitlement.feature_key(feature, self.device_key(), now)
        module = featurekit.load_module(feature, key, os.path.join(module_dir, feature + ".bin"))
        self._modules[feature] = module
        return module

    def has(self, feature: str, now: float = None) -> bool:
        try:
            return self.current(now).has(feature, now)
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
