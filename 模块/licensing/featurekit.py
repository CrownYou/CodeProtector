# -*- coding: utf-8 -*-
"""受控功能模块：加密、解密、只在内存里加载。

产物格式::

    b"LCF1" | 功能名长度(2B, LE) | 功能名 | nonce(12B) | AES-GCM 密文

密文里是 marshal 过的 code 对象（不是源码），加载时直接 exec，
因此：

* 磁盘上从来没有明文的 .py / .pyc；
* 没拿到密钥，文件只是一堆随机字节；
* 模块名会被写进 ``sys.modules``，同项目内部互相 import 仍然可用。

注意：marshal 的字节格式与 Python 版本相关，构建和运行必须用同一版本
（同一台机器上一般没问题）。要跨版本，就改成保存源码字符串再 compile。
"""
import hashlib
import marshal
import os
import struct
import sys
import types

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"LCF1"
KEY_SALT = b"LC1-feature"


def _aes(key: bytes) -> AESGCM:
    """由任意长度的密钥材料派生 32 字节 AES 密钥。"""
    return AESGCM(hashlib.sha256(KEY_SALT + key).digest())


def encrypt_bytes(payload: bytes, feature: str, key: bytes) -> bytes:
    name = feature.encode("utf-8")
    if len(name) > 0xFFFF:
        raise ValueError("功能名过长")
    nonce = os.urandom(12)
    ciphertext = _aes(key).encrypt(nonce, payload, name)
    return MAGIC + struct.pack("<H", len(name)) + name + nonce + ciphertext


def decrypt_bytes(blob: bytes, feature: str, key: bytes) -> bytes:
    if not blob.startswith(MAGIC):
        raise ValueError("不是受控功能模块（magic 不匹配）")
    offset = len(MAGIC)
    length, = struct.unpack("<H", blob[offset:offset + 2])
    offset += 2
    name = blob[offset:offset + length]
    offset += length
    # 模块名既做 AAD 又做显式比对：拿到 export.bin 改名叫 admin.bin 也用不了
    if name.decode("utf-8") != feature:
        raise ValueError("模块属于功能 %r，不是 %r" % (name.decode("utf-8"), feature))
    nonce = blob[offset:offset + 12]
    offset += 12
    return _aes(key).decrypt(nonce, blob[offset:], name)


def compile_source(source: str, filename: str = "<licensed>") -> bytes:
    """源码 -> code 对象 -> marshal 字节。"""
    return marshal.dumps(compile(source, filename, "exec"))


def build_module(source_path: str, feature: str, key: bytes, out_path: str) -> str:
    """把某个功能的源码编译、加密、写出 .bin。厂商侧构建时调用。"""
    # utf-8-sig：兼容记事本保存的"带 BOM 的 UTF-8"，否则 Python 会报
    # invalid non-printable character U+FEFF
    with open(source_path, "r", encoding="utf-8-sig") as handle:
        source = handle.read()
    blob = encrypt_bytes(compile_source(source, os.path.basename(source_path)), feature, key)
    directory = os.path.dirname(os.path.abspath(out_path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(out_path, "wb") as handle:
        handle.write(blob)
    return out_path


def load_module(feature: str, key: bytes, path: str):
    """解密并从内存中建立模块对象（不落盘）。"""
    with open(path, "rb") as handle:
        blob = handle.read()
    code = marshal.loads(decrypt_bytes(blob, feature, key))
    module = types.ModuleType(feature)
    module.__file__ = "<licensed:%s>" % feature
    module.__dict__["__license_feature__"] = feature
    sys.modules[feature] = module
    try:
        exec(code, module.__dict__)
    except BaseException:
        sys.modules.pop(feature, None)
        raise
    return module


class Loader(object):
    """把"授权 -> 解密 -> 模块"串起来的薄封装，供主程序持有。"""

    def __init__(self, entitlement, device_key, module_dir: str):
        self.entitlement = entitlement
        self.device_key = device_key
        self.module_dir = module_dir
        self._cache = {}

    def granted(self) -> list:
        return [name for name in self.entitlement.features if self.entitlement.has(name)]

    def __getitem__(self, feature: str):
        if feature not in self._cache:
            key = self.entitlement.feature_key(feature, self.device_key)
            self._cache[feature] = load_module(
                feature, key, os.path.join(self.module_dir, feature + ".bin"))
        return self._cache[feature]
