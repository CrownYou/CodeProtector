# -*- coding: utf-8 -*-
"""许可证 token：序列化、签名、校验、功能密钥解包。

为什么不是只有"功能列表"
------------------------
如果 token 里只有 ``["export"]``，那么"允许使用导出功能"就只是一个
布尔判断，改一个字节就能绕过。所以这里让 token 同时是**钥匙的载体**：

    每个功能 = 一个独立的加密模块，模块的内容密钥 FK 由厂商用
    设备公钥包裹后放进 token。没有授权 => 没有 FK => 模块是密文。

包裹用 X25519 临时密钥 + HKDF + AES-GCM（ECIES 的做法），
所以：

* token 拷到另一台机器，设备私钥不同 => 解不开 FK => 该功能仍是密文。
  这比"校验机器指纹"强：改掉指纹比较也没用，钥匙本身就是绑定设备的；
* token 被改动（加一个功能）=> Ed25519 签名校验失败。

token 文本格式（三段 base64url，点号分隔，可手工复制粘贴）::

    LC1.<claims>.<keys>.<签名>

* ``claims``：产品、机器指纹、功能清单、有效期 —— 签名保护的对象；
* ``keys``：``{功能id: {e: 临时公钥, n: nonce, c: 密文}}``；
* ``签名``：Ed25519，覆盖 b"LC1" + claims 字节 + keys 字节。

其中 ``keys`` 的 AES-GCM 附加认证数据（AAD）取 ``claims`` 的规范字节，
防止把某个功能的密钥块挪到另一份授权里去凑数。

已知局限（必须写进论文/文档）
----------------------------
离线模式下功能密钥对同一产品的所有客户是相同的（派生自厂商侧
content_secret），因此客户若从内存里抠出 FK，可以解密该功能模块并转发给
别人。要消除这个风险，必须让模块按客户单独加密并通过在线下发，
即把强度推到"服务端"那一档。
"""
import hashlib
import json
import os
import time
import zlib

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import fingerprint
from ._util import b64u, canonical, unb64u

TOKEN_PREFIX = "LC1"
REQUEST_PREFIX = "LCR1"
STATEMENT_PREFIX = "PCS1"      # 厂商签名的"产品声明"（公开数据，随程序发布）
WRAP_INFO = b"LC1-wrap"


# --------------------------------------------------------------------------- #
# 异常
# --------------------------------------------------------------------------- #
class LicenseError(Exception):
    """许可证相关错误的基类。调用方可以只捕获它。"""


class MalformedToken(LicenseError):
    """文本不是合法 token / 结构损坏。"""


class BadSignature(LicenseError):
    """签名不匹配：被篡改，或不是本产品的厂商私钥签发。"""


class WrongProduct(LicenseError):
    """产品不匹配（A 产品的授权拿来开 B 产品）。"""


class WrongMachine(LicenseError):
    """机器指纹不匹配。"""


class Expired(LicenseError):
    """整份授权已过期。"""


class NotYetValid(LicenseError):
    """签发时间在未来（通常意味着本机时钟被往前调了）。"""


class NotEntitled(LicenseError):
    """该功能不在授权内，或该功能已单独过期。"""


class UnwrapError(LicenseError):
    """功能密钥解包失败：token 不是发给这台机器的。"""


class ClockRollback(LicenseError):
    """检测到系统时间回拨。"""


class ClockRevoked(LicenseError):
    """异常回拨次数达到上限，收费授权已停止。"""


# --------------------------------------------------------------------------- #
# 密钥工具
# --------------------------------------------------------------------------- #
def new_ed25519_keys(password: str = None) -> tuple:
    """生成厂商签名密钥对：(私钥 PEM, 公钥 PEM)。

    password 不为空时，私钥用标准 PKCS#8 加密 PEM 保存。
    """
    private_key = Ed25519PrivateKey.generate()
    if password:
        encryption = serialization.BestAvailableEncryption(
            password.encode("utf-8"))
    else:
        encryption = serialization.NoEncryption()
    priv_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        encryption,
    )
    pub_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return priv_pem, pub_pem


def load_private_key(data, password: str = None) -> Ed25519PrivateKey:
    """接受 PEM 字节或文件路径；password 用于解密加密 PEM。"""
    if isinstance(data, (str, os.PathLike)) and os.path.exists(str(data)):
        with open(str(data), "rb") as handle:
            data = handle.read()
    if isinstance(data, str):
        data = data.encode("utf-8")
    if not private_key_is_encrypted(data):
        password = None
    if password is not None:
        password = password.encode("utf-8") if isinstance(password, str) \
            else password
    key = serialization.load_pem_private_key(data, password=password)
    if not isinstance(key, Ed25519PrivateKey):
        raise LicenseError("签名私钥必须是 Ed25519，请重新生成厂商密钥")
    return key


def private_key_is_encrypted(data) -> bool:
    """判断 PEM 是否使用了密码加密。"""
    if isinstance(data, (str, os.PathLike)) and os.path.exists(str(data)):
        with open(str(data), "rb") as handle:
            data = handle.read()
    if isinstance(data, str):
        data = data.encode("utf-8")
    return b"ENCRYPTED PRIVATE KEY" in data


def load_public_key(data) -> Ed25519PublicKey:
    """接受 PEM 字节、文件路径或已加载的公钥对象。"""
    if isinstance(data, Ed25519PublicKey):
        return data
    if isinstance(data, (str, os.PathLike)) and os.path.exists(str(data)):
        with open(str(data), "rb") as handle:
            data = handle.read()
    if isinstance(data, str):
        data = data.encode("utf-8")
    key = serialization.load_pem_public_key(data)
    if not isinstance(key, Ed25519PublicKey):
        raise LicenseError("验签公钥必须是 Ed25519")
    return key


# --------------------------------------------------------------------------- #
# 产品声明：厂家用私钥签一句"这个产品叫什么"，公开随程序发布
# --------------------------------------------------------------------------- #
def sign_statement(private_key, claims: dict) -> str:
    """用厂商私钥签一段声明，返回 ``PCS1.<body>.<sig>``。"""
    body = b64u(canonical(claims))
    signature = private_key.sign(body.encode("ascii"))
    return "%s.%s.%s" % (STATEMENT_PREFIX, body, b64u(signature))


def verify_statement(text: str, public_key) -> dict:
    """验证产品声明并返回里面的内容（不通过就抛 BadSignature）。"""
    parts = (text or "").strip().replace("\r", "").replace("\n", "").split(".")
    if len(parts) != 3 or parts[0] != STATEMENT_PREFIX:
        raise MalformedToken("产品声明格式不正确")
    body = parts[1]
    try:
        load_public_key(public_key).verify(unb64u(parts[2]), body.encode("ascii"))
    except Exception as exc:
        raise BadSignature("产品声明的签名校验失败：内容被改过，或不是这个产品的声明") from exc
    try:
        claims = json.loads(unb64u(body).decode("utf-8"))
    except Exception as exc:
        raise MalformedToken("产品声明内容损坏") from exc
    if not isinstance(claims, dict):
        raise MalformedToken("产品声明内容损坏")
    return claims


class DeviceKey(object):
    """客户机上的 X25519 设备密钥，用于解包功能密钥。

    私钥可以序列化成 32 字节，交给 DPAPI 保管；它一旦泄漏，
    该机器的所有功能密文都可解，因此必须加密存放。
    """

    def __init__(self, private_key: X25519PrivateKey = None):
        self._key = private_key or X25519PrivateKey.generate()

    @classmethod
    def from_bytes(cls, raw: bytes):
        return cls(X25519PrivateKey.from_private_bytes(raw))

    def to_bytes(self) -> bytes:
        return self._key.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )

    def public_bytes(self) -> bytes:
        return self._key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )

    @property
    def private(self) -> X25519PrivateKey:
        return self._key


def derive_feature_key(content_secret: bytes, product: str, feature: str) -> bytes:
    """由厂商的内容密钥派生出某功能的 AES-256 密钥。

    ``content_secret`` 只存在厂商侧，用来加密交付出去的功能模块。
    """
    info = b"LC1-fk/" + product.encode("utf-8") + b"/" + feature.encode("utf-8")
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(content_secret)


def _kek(shared: bytes, ephemeral_pub: bytes, device_pub: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                info=WRAP_INFO + ephemeral_pub + device_pub).derive(shared)


def wrap_feature_key(feature_key: bytes, device_pub: bytes, aad: bytes) -> dict:
    """把功能密钥包裹给某台设备（ECIES 式）。"""
    ephemeral = X25519PrivateKey.generate()
    ephemeral_pub = ephemeral.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    shared = ephemeral.exchange(X25519PublicKey.from_public_bytes(device_pub))
    nonce = os.urandom(12)
    ciphertext = AESGCM(_kek(shared, ephemeral_pub, device_pub)).encrypt(nonce, feature_key, aad)
    return {"e": b64u(ephemeral_pub), "n": b64u(nonce), "c": b64u(ciphertext)}


def unwrap_feature_key(blob: dict, device_key: DeviceKey, aad: bytes) -> bytes:
    """用设备私钥取出功能密钥。设备不对时抛 ``UnwrapError``。"""
    try:
        ephemeral_pub = unb64u(blob["e"])
        shared = device_key.private.exchange(X25519PublicKey.from_public_bytes(ephemeral_pub))
        kek = _kek(shared, ephemeral_pub, device_key.public_bytes())
        return AESGCM(kek).decrypt(unb64u(blob["n"]), unb64u(blob["c"]), aad)
    except (KeyError, ValueError, TypeError, InvalidTag) as exc:
        raise UnwrapError("功能密钥无法解包：授权不是发给这台机器的") from exc


# --------------------------------------------------------------------------- #
# 签发与解析
# --------------------------------------------------------------------------- #
def pack_segment(obj: dict) -> str:
    """把一段结构压成 base64url 文本。

    压缩只是为了缩短客户要复制的字符串（JSON 里的重复键名占很大比例），
    不影响签名安全性：签名始终针对**未压缩**的规范字节。
    """
    return b64u(zlib.compress(canonical(obj), 9))


def unpack_segment(text: str) -> dict:
    return json.loads(zlib.decompress(unb64u(text)).decode("utf-8"))


def _signed_message(claims: dict, keys: dict) -> bytes:
    return b"LC1\x00" + canonical(claims) + b"\x00" + canonical(keys)


def build_token(claims: dict, keys: dict, private_key: Ed25519PrivateKey) -> str:
    """签出 token 文本。"""
    signature = private_key.sign(_signed_message(claims, keys))
    return "%s.%s.%s.%s" % (TOKEN_PREFIX, pack_segment(claims), pack_segment(keys), b64u(signature))


def split_token(token: str) -> tuple:
    """拆出 (claims, keys, 签名原文)。只做解码，不做信任判断。"""
    text = (token or "").strip().replace("\r", "").replace("\n", "").replace(" ", "")
    parts = text.split(".")
    if len(parts) != 4 or parts[0] != TOKEN_PREFIX:
        raise MalformedToken("授权码格式不正确：应为 4 段以 LC1 开头的文本")
    try:
        return unpack_segment(parts[1]), unpack_segment(parts[2]), unb64u(parts[3])
    except Exception as exc:
        raise MalformedToken("授权码内容损坏，可能是复制时截断了") from exc


# --------------------------------------------------------------------------- #
# 授权对象
# --------------------------------------------------------------------------- #
class Entitlement(object):
    """验签通过后的授权视图。"""

    def __init__(self, claims: dict, keys: dict, matched: dict = None):
        self.claims = claims
        self._keys = keys or {}
        self.matched = matched or {}

    # -- 基本信息 ---------------------------------------------------------- #
    @property
    def product(self) -> str:
        return self.claims.get("prod", "")

    @property
    def serial(self) -> str:
        return self.claims.get("serial", "")

    @property
    def issued_at(self) -> int:
        return int(self.claims.get("iat", 0))

    @property
    def expires_at(self) -> int:
        return int(self.claims.get("exp", 0))

    @property
    def features(self) -> list:
        return [item.get("id") for item in self.claims.get("feat", []) if item.get("id")]

    def feature_expiry(self, feature: str):
        for item in self.claims.get("feat", []):
            if item.get("id") == feature:
                return item.get("exp")
        return None

    # -- 授权性质 ---------------------------------------------------------- #
    @property
    def kind(self) -> str:
        """``trial`` 试用 / ``paid`` 正式。"""
        return self.claims.get("kind", "paid")

    @property
    def is_trial(self) -> bool:
        return self.kind == "trial"

    def days_left(self, now: float = None) -> int:
        """整份授权还剩几天（向上取整到天）。"""
        moment = time.time() if now is None else now
        return max(0, int((self.expires_at - moment) // 86400))

    def is_permanent(self, now: float = None) -> bool:
        """超过 20 年视为"永久"，界面上不显示具体日期。"""
        moment = time.time() if now is None else now
        return self.expires_at - moment > 20 * 365 * 86400

    # -- 功能查询 ---------------------------------------------------------- #
    def feature_status(self, feature: str, now: float = None) -> str:
        """ok / expired（功能过期）/ license_expired（整份授权过期）/ missing。"""
        moment = time.time() if now is None else now
        expiry = self.feature_expiry(feature)
        if expiry is None:
            return "missing"
        if self.expires_at and moment > self.expires_at:
            return "license_expired"
        return "ok" if moment <= int(expiry) else "expired"

    def upcoming(self, days: int = 7, now: float = None) -> list:
        """快到期、但还没过期的功能：[(名字, 到期时间, 剩余天数)]。

        已经过期的功能不会出现在这里——否则会永远显示"今天到期"。
        """
        moment = time.time() if now is None else now
        limit = moment + days * 86400
        items = []
        for name in self.features:
            expiry = int(self.feature_expiry(name) or self.expires_at)
            if expiry <= moment or expiry > limit:
                continue
            remaining = expiry - moment
            items.append((name, expiry, max(1, int((remaining + 86399) // 86400))))
        return sorted(items, key=lambda item: item[1])

    def has(self, feature: str, now: float = None) -> bool:
        """该功能是否可用（同时检查功能级到期时间）。"""
        expiry = self.feature_expiry(feature)
        if expiry is None:
            return False
        if self.expires_at and (now or time.time()) > self.expires_at:
            return False
        return (now or time.time()) <= int(expiry)

    def require(self, feature: str, now: float = None) -> None:
        if not self.has(feature, now):
            raise NotEntitled("功能 %r 不在授权内或已到期" % feature)

    def feature_key(self, feature: str, device_key: DeviceKey, now: float = None) -> bytes:
        """取出功能解密密钥。没有该项授权时抛 ``NotEntitled``。"""
        self.require(feature, now)
        blob = self._keys.get(feature)
        if not blob:
            raise NotEntitled("功能 %r 没有携带密钥（该授权只包含功能开关）" % feature)
        return unwrap_feature_key(blob, device_key, canonical(self.claims))

    def summary(self) -> dict:
        """给界面显示用的一行摘要。"""
        return {"产品": self.product, "序列号": self.serial,
                "功能": self.features, "签发": self.issued_at, "到期": self.expires_at}


def verify_token(token: str, issuer_public_key, product: str, machine: dict,
                 now: float = None, required: tuple = ()) -> Entitlement:
    """校验 token 并返回授权对象；任何一项不通过都会抛 ``LicenseError`` 子类。"""
    claims, keys, signature = split_token(token)
    public_key = load_public_key(issuer_public_key)

    # 1) 先验签：签名不过，后面的一切字段都不可信，不要先拿它写文件或 eval
    try:
        public_key.verify(signature, _signed_message(claims, keys))
    except (InvalidSignature, ValueError) as exc:
        raise BadSignature("授权码签名校验失败：内容被改动，或不是本产品的授权") from exc

    # 2) 产品
    if claims.get("prod") != product:
        raise WrongProduct("这份授权属于 %r，不是 %r" % (claims.get("prod"), product))

    # 3) 时间
    moment = time.time() if now is None else now
    if claims.get("iat") and moment + 3600 < int(claims["iat"]):
        raise NotYetValid("授权签发时间在未来，请检查本机系统时间")
    if not claims.get("exp") or moment > int(claims["exp"]):
        raise Expired("授权已过期")

    # 4) 机器
    result = fingerprint.match(claims.get("cmp", {}), machine.get("cmp", {}))
    if not result["ok"]:
        raise WrongMachine("授权与当前机器不匹配（命中 %d/%d 项，要求 %d 项）"
                           % (len(result["matched"]), len([1 for v in claims.get("cmp", {}).values() if v]),
                              result["need"]))

    # 5) 必须包含的功能
    entitlement = Entitlement(claims, keys, result)
    for feature in required:
        entitlement.require(feature, moment)
    return entitlement


def fingerprint_note(enrolled: dict, device_key: DeviceKey) -> str:
    """调试辅助：给一个短的可核对标识。"""
    return hashlib.sha256(canonical(enrolled) + device_key.public_bytes()).hexdigest()[:16]
