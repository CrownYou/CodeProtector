# -*- coding: utf-8 -*-
"""内部工具：规范序列化与 base64url。"""
import base64
import json


def canonical(obj) -> bytes:
    """把对象规范化为可用于签名/哈希的字节串。

    签名必须针对确定的字节序列，因此这里固定：
    键排序、无多余空格、保留中文原文（UTF-8）。
    千万不要用 str(dict) 或 repr(dict) 作为签名原文——
    那种表示依赖插入顺序和引号处理，换一个 Python 版本就可能变。
    """
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def b64u(data: bytes) -> str:
    """base64url，去掉填充符，便于人工复制粘贴。"""
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def unb64u(text: str) -> bytes:
    """还原 base64url，自动补齐被去掉的 '='。"""
    text = text.strip()
    pad = (-len(text)) % 4
    return base64.urlsafe_b64decode(text + "=" * pad)


def short(value, keep: int = 8) -> str:
    """把长串缩短显示，日志里用。"""
    text = str(value)
    return text if len(text) <= keep * 2 else text[:keep] + "..." + text[-keep:]
