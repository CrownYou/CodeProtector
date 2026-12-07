# -*- coding: utf-8 -*-
"""授权查看器：查看已开通的功能和剩余天数，也可以继续激活新功能。

双击运行即可（.pyw 不会弹黑框）。加壳时会自动复制到构建目录里。
真正的逻辑全在 授权核心.py，和启动器共用同一份验签代码。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import 授权核心 as core  # noqa: E402


if __name__ == "__main__":
    core.license_window()
