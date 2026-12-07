# -*- coding: utf-8 -*-
"""厂商侧：生成密钥、签发授权。

私钥和内容密钥只应该留在厂商机器上（或发证服务器上），
绝不能进客户端的安装包。
"""
import json
import os
import time

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import token as tokenlib
from ._util import b64u, unb64u, canonical

def private_filename(product: str) -> str:
    """私钥文件名带上产品名，避免多个产品的 pem 混在一起分不清。"""
    return "%s_private.pem" % product


def public_filename(product: str) -> str:
    return "%s_public.pem" % product


def _random_serial(product: str) -> str:
    """人可读的授权序列号，便于售后核对与吊销。"""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = os.urandom(6)
    tail = "".join(alphabet[b % len(alphabet)] for b in raw)
    return "%s-%s-%s" % (product[:8].upper() or "LIC", time.strftime("%Y%m%d"), tail)


def _parse_features(features) -> dict:
    """接受 ``["copy", "export"]`` 或 ``{"copy": None, "export": 30}``。

    值是天数（相对签发时间的功能单独有效期），None 表示跟随整份授权。
    """
    if features is None:
        return {}
    if isinstance(features, dict):
        return {str(k): (None if v is None else int(v)) for k, v in features.items()}
    result = {}
    for item in features:
        name = str(item).strip()
        if not name:
            continue
        if ":" in name:                       # 命令行写法 export:30
            name, _, days = name.partition(":")
            result[name] = int(days)
        else:
            result[name] = None
    return result


class Issuer(object):
    """签发方。一个产品一套密钥。"""

    def __init__(self, product: str, keys_dir: str, private_key=None, content_secret: bytes = None):
        self.product = product
        self.keys_dir = keys_dir
        self.private_key = private_key
        self.content_secret = content_secret
        self._product_secret = None

    # -- 生命周期 ---------------------------------------------------------- #
    @classmethod
    def create(cls, product: str, keys_dir: str,
               password: str = None) -> "Issuer":
        """生成 Ed25519 签名密钥对。

        文件名带产品名：<产品>_private.pem / <产品>_public.pem，
        这样多个产品的密钥文件放在一起也不会认错。
        内容密钥不再单独存文件，而是由私钥推导出来。
        password 不为空时，私钥以加密 PKCS#8 保存。
        """
        os.makedirs(keys_dir, exist_ok=True)
        private_path = os.path.join(keys_dir, private_filename(product))
        public_path = os.path.join(keys_dir, public_filename(product))
        if os.path.exists(private_path):
            raise FileExistsError("密钥已存在，拒绝覆盖（旧授权会全部失效）：%s" % keys_dir)
        priv_pem, pub_pem = tokenlib.new_ed25519_keys(password)
        with open(private_path, "wb") as handle:
            handle.write(priv_pem)
        with open(public_path, "wb") as handle:
            handle.write(pub_pem)
        private_key = tokenlib.load_private_key(priv_pem, password)
        return cls(product, keys_dir, private_key, cls._derive_content_secret(private_key, product))

    @staticmethod
    def _derive_content_secret(private_key, product: str) -> bytes:
        """从私钥确定性地推导"内容密钥"。

        以前它是一份随机的 content_secret.bin，厂商发证时必须连它一起带上；
        现在由私钥推导：同样的私钥永远得到同样的内容密钥，
        所以"只带私钥"就够，也不会因为丢了这个文件而无法续签。
        """
        seed = private_key.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
        return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                    info=b"LC1-content/" + product.encode("utf-8")).derive(seed)

    @classmethod
    def load(cls, product: str, keys_dir: str,
             password: str = None) -> "Issuer":
        """加载厂商密钥。

        ``keys_dir`` 既可以是目录，也可以直接指向私钥 .pem 文件 ——
        这样发证时只拖私钥就行。目录里只认 <产品>_private.pem。
        password 用于解密加密私钥。
        """
        path = os.path.abspath(str(keys_dir))
        if os.path.isfile(path):
            private_path = path
            directory = os.path.dirname(path)
        else:
            directory = path
            private_path = os.path.join(directory, private_filename(product))
            if not os.path.exists(private_path):
                raise FileNotFoundError(
                    "目录里没有 %s：%s" % (private_filename(product), directory))

        with open(private_path, "rb") as handle:
            data = handle.read()
            if not tokenlib.private_key_is_encrypted(data):
                raise ValueError(
                    "私钥没有使用密码加密，请重新生成带密码的私钥。")
            try:
                private_key = tokenlib.load_private_key(data, password)
            except Exception as error:
                raise ValueError(
                    "私钥已加密，需要正确的使用密码才能打开。") from error
        # 内容密钥永远由私钥推导，不再有单独的文件
        content_secret = cls._derive_content_secret(private_key, product)
        return cls(product, directory, private_key, content_secret)

    def public_key_pem(self) -> bytes:
        return self.private_key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def save_public_key(self, path: str = None) -> str:
        """把公钥写到文件，随程序一起发布。"""
        path = path or os.path.join(self.keys_dir, public_filename(self.product))
        with open(path, "wb") as handle:
            handle.write(self.public_key_pem())
        return path

    def feature_key(self, feature: str) -> bytes:
        """某功能模块的加密密钥（用它去加密交付的功能模块）。

        多产品隔离的第 4 层：先用产品名把"厂商总密钥"派生成"本产品密钥"，
        再由它派生功能密钥。所以即使两款产品共用一个密钥目录，
        A 的功能密钥也算不出 B 的功能密钥。
        """
        if self._product_secret is None:
            self._product_secret = HKDF(
                algorithm=hashes.SHA256(), length=32, salt=None,
                info=b"LC1-product/" + self.product.encode("utf-8"),
            ).derive(self.content_secret)
        return tokenlib.derive_feature_key(self._product_secret, self.product, feature)

    # -- 签发 -------------------------------------------------------------- #
    @staticmethod
    def read_request(request_code: str) -> dict:
        """只解析请求码内容，不校验产品（发证工具用它识别是哪个产品）。"""
        text = (request_code or "").strip().replace("\r", "").replace("\n", "").replace(" ", "")
        parts = text.split(".")
        if len(parts) != 2 or parts[0] != tokenlib.REQUEST_PREFIX:
            raise tokenlib.MalformedToken("设备请求码格式不正确")
        try:
            data = json.loads(unb64u(parts[1]).decode("utf-8"))
            unb64u(data["pub"])
        except Exception as exc:
            raise tokenlib.MalformedToken("设备请求码内容损坏") from exc
        return data

    def parse_request(self, request_code: str) -> dict:
        """解析客户发来的设备请求码，并确认它属于本产品。"""
        data = self.read_request(request_code)
        if data.get("prod") != self.product:
            raise tokenlib.WrongProduct("请求码属于产品 %r" % data.get("prod"))
        return data

    def product_statement(self, title: str, issued_at: int = None) -> str:
        """签一份"产品声明"：产品标识 + 名字，随程序发布，启动器据此显示名字。"""
        moment = int(time.time() if issued_at is None else issued_at)
        return tokenlib.sign_statement(self.private_key, {
            "v": 1, "prod": self.product, "title": title, "iat": moment})

    def issue(self, request_code: str, features, days: int = 365,
              serial: str = None, expire_at: int = None,
              issued_at: int = None, kind: str = "paid") -> dict:
        """签发一份授权。

        ``kind="trial"`` 表示试用授权（界面上会显示"试用版"和剩余天数）。
        返回 ``{"token", "serial", "exp", "features", "kind"}``。
        """
        request = self.parse_request(request_code)
        device_pub = unb64u(request["pub"])
        feature_days = _parse_features(features)
        if not feature_days:
            raise ValueError("至少要授权一个功能")

        now = int(issued_at if issued_at is not None else time.time())
        exp = int(expire_at) if expire_at is not None else now + int(days) * 86400
        claims = {
            "v": 1,
            "prod": self.product,
            "iat": now,
            "exp": exp,
            "serial": serial or _random_serial(self.product),
            "id": request.get("id", ""),
            "cmp": request.get("cmp", {}),
            "kind": kind,
            "feat": [],
        }
        for name in sorted(feature_days):
            item = {"id": name, "exp": exp if feature_days[name] is None
                    else min(exp, now + int(feature_days[name]) * 86400)}
            claims["feat"].append(item)

        aad = canonical(claims)
        keys = {}
        for name in feature_days:
            keys[name] = tokenlib.wrap_feature_key(self.feature_key(name), device_pub, aad)

        return {"token": tokenlib.build_token(claims, keys, self.private_key),
                "serial": claims["serial"], "exp": exp, "kind": kind,
                "features": [item["id"] for item in claims["feat"]]}

    def issue_trial(self, request_code: str, features, days: int = 14,
                    serial: str = None, issued_at: int = None) -> dict:
        """签发试用授权：全功能、限期、到期锁定。"""
        return self.issue(request_code, features, days=days, serial=serial,
                          issued_at=issued_at, kind="trial")
