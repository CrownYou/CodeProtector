# -*- coding: utf-8 -*-
"""一机一码 + 功能级授权（离线签发版）。

分三个角色，边界要清楚：

* ``issuer``：厂商侧。持有 Ed25519 私钥和内容密钥，负责签发。
  这两个东西绝对不能进客户端安装包。
* ``client``：客户机侧。只持有验签公钥，负责激活、日常校验、解密受控功能。
* ``featurekit``：功能模块的加密与内存加载。

最低限度可用的代码::

    # 厂商（只在自己机器上跑）
    from licensing import Issuer
    Issuer.create("copyhelper", "keys")                 # 首次
    issuer = Issuer.load("copyhelper", "keys")
    result = issuer.issue(客户发来的请求码, ["copy", "export:30"], days=365)

    # 客户机
    from licensing import Device
    device = Device("copyhelper", "keys/ed25519_public.pem")
    device.request_code()      # 发给厂商
    device.activate(授权码)
    device.unlock("export", "mod")    # 没授权就抛异常
"""
from . import featurekit, fingerprint, storage, token
from .client import Device
from .issuer import Issuer

__all__ = ["Issuer", "Device", "fingerprint", "featurekit", "storage", "token"]
__version__ = "1.0.0"
