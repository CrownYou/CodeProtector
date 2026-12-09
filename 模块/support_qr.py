# -*- coding: utf-8 -*-
"""设置页“支持作者”收款码的加密读取。"""
import hashlib
import io
import os

from runtime_paths import resource_dir

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MODULE_DIR = os.path.join(resource_dir(), "模块")
SUPPORT_FILE = os.path.join(MODULE_DIR, "csharp", "LicenseCore.dll")
MAGIC = b"DON1"
_KEY = hashlib.sha256(
    b"CodeProtector.support-author.2026.v1").digest()


def encrypt_bytes(data: bytes, nonce: bytes = None) -> bytes:
    """把图片数据加密成 DON1 容器（生成资源时使用）。"""
    nonce = nonce or os.urandom(12)
    return MAGIC + nonce + AESGCM(_KEY).encrypt(nonce, data, MAGIC)


def decrypt_bytes(blob: bytes) -> bytes:
    if not blob.startswith(MAGIC) or len(blob) < len(MAGIC) + 12 + 16:
        raise ValueError("支持作者图片格式不正确。")
    nonce = blob[len(MAGIC):len(MAGIC) + 12]
    cipher = blob[len(MAGIC) + 12:]
    return AESGCM(_KEY).decrypt(nonce, cipher, MAGIC)


def load_support_image():
    """返回 PIL.Image；需要调用方安装 Pillow。"""
    from PIL import Image
    with open(SUPPORT_FILE, "rb") as handle:
        raw = decrypt_bytes(handle.read())
    return Image.open(io.BytesIO(raw)).convert("RGB")
