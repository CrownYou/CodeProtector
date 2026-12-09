# -*- coding: utf-8 -*-
"""发证模块：产品、功能、期限都从打包时登记的清单里**选**，不用手打。

只额外需要两样东西：客户的身份码（粘贴）和厂商私钥（手工输入）。

由 一机一码授权工具.py 调用。
"""
import os
import re
import sys
import time

from runtime_paths import app_dir, resource_dir

MODULE_DIR = os.path.join(resource_dir(), "模块")   # 资源目录
TOOL_DIR = app_dir()                                # 用户数据目录
SANDBOX_DIR = TOOL_DIR
PROJECT_ROOT = TOOL_DIR
sys.path.insert(0, PROJECT_ROOT)      # 兜底：项目根也有 licensing
sys.path.insert(0, MODULE_DIR)        # 模块/licensing（库副本）+ 密钥/产品登记

import 产品登记  # noqa: E402
import 记录  # noqa: E402
import 密钥  # noqa: E402

BASE_FEATURE = "core"          # 基础功能（免费那部分）的固定名字，启动器会检查它
RECORD_DIR = os.path.join(SANDBOX_DIR, "发证记录")
NAME_PATTERN = re.compile(r"^[A-Za-z0-9_\-]+$")


def rel(path):
    try:
        return os.path.relpath(path, PROJECT_ROOT)
    except ValueError:
        return path


def format_date(timestamp):
    return time.strftime("%Y-%m-%d", time.localtime(timestamp))


def ask(prompt, default=""):
    try:
        text = input(prompt).strip()
    except EOFError:
        raise SystemExit("\n（输入结束，已退出）")
    return text or default


def split_names(text):
    """把 "pdf, word" / "pdf word" / "pdf，word" 都拆成列表。"""
    return [item for item in re.split(r"[,，、\s]+", text) if item]


# --------------------------------------------------------------------------- #
# 【1/5】产品
# --------------------------------------------------------------------------- #
def describe_product(product):
    """给人看的"名称（标识）"。"""
    name = 产品登记.name_of(product)
    return "%s（%s）" % (name, product) if name else product


def ask_product():
    print()
    print("【1/5】选择产品（加壳时已经登记过，直接选）")
    items = 产品登记.products()
    if not items:
        raise SystemExit("  （还没有登记过产品：先加壳一次，就会自动登记）")
    for index, (product, record) in enumerate(items, 1):
        features = "、".join(record.get("features", [])) or "（没有收费功能）"
        print("  %d) %-20s 功能：%s" % (index, describe_product(product), features))
    while True:
        choice = ask("请选择 [1]：", "1")
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            product = items[int(choice) - 1][0]
            return product, 产品登记.features_of(product)
        print("  请输入 1~%d 之间的序号。" % len(items))


# --------------------------------------------------------------------------- #
# 【3/5】功能
# --------------------------------------------------------------------------- #
def choose_features(available):
    print()
    print("【3/5】授权哪些功能（基础功能 %r 自动包含）" % BASE_FEATURE)
    if not available:
        print("  这个产品没有登记收费功能，只发基础功能。")
        return []
    print("  可售功能：" + "、".join(available))
    print("  1) 全部")
    print("  2) 只选一部分")
    if ask("请选择 [1]：", "1") != "2":
        return list(available)

    print("  序号：" + "   ".join("%d.%s" % (index, name)
                                for index, name in enumerate(available, 1)))
    while True:
        text = ask("输入序号（逗号分隔，例如 1,3）：")
        picks = split_names(text)
        if not picks:
            print("  至少选一个。")
            continue
        try:
            indexes = [int(item) for item in picks]
        except ValueError:
            print("  只填序号，例如 1,3。")
            continue
        if any(index < 1 or index > len(available) for index in indexes):
            print("  序号超范围（1~%d）。" % len(available))
            continue
        return [available[index - 1] for index in sorted(set(indexes))]


# --------------------------------------------------------------------------- #
# 【2/5】期限
# --------------------------------------------------------------------------- #
def ask_term():
    print()
    print("【2/5】授权类型")
    print("  1) 正式授权（自己定天数，0 = 永久）")
    print("  2) 试用授权（14 天，全部功能）")
    if ask("请选择 [1]：", "1") == "2":
        return True, 14

    text = ask("  正式授权多少天（回车=365，0=永久）：")
    if text == "0":
        return False, None
    if not text:
        return False, 365
    if not text.isdigit() or int(text) <= 0:
        print("  天数不合法，按 365 天处理。")
        return False, 365
    return False, int(text)


# --------------------------------------------------------------------------- #
# 【4/5】身份码
# --------------------------------------------------------------------------- #
def ask_identity():
    print()
    print("【4/5】客户的身份码")
    print("      就是客户程序启动时显示的那串 LCR1...，粘贴进来。")
    print("      本机自测：先运行对应程序的启动器，把它显示的身份码复制过来。")
    while True:
        identity = ask("身份码：")
        if identity.startswith("LCR1.") and len(identity) > 60:
            return identity
        print("      这不像身份码（应该以 LCR1. 开头且很长），请重新粘贴。")


# --------------------------------------------------------------------------- #
# 签发
# --------------------------------------------------------------------------- #
def preview(product, features, trial, days, identity):
    print()
    print("=" * 58)
    print("即将签发")
    print("=" * 58)
    print("  产品：%s" % describe_product(product))
    print("  身份码：  %s…（共 %d 字符）" % (identity[:24], len(identity)))
    if trial:
        print("  类型：    试用 %d 天（全部功能）" % days)
    elif days is None:
        print("  类型：    正式，永久")
    else:
        print("  类型：    正式，%d 天" % days)
    print("  功能：")
    for name in [BASE_FEATURE] + features:
        if trial:
            when = "%d 天后到期" % days
        elif days is None:
            when = "永久"
        else:
            when = "%d 天" % days
        print("      %-8s %s" % (name, when))
    return ask("  确认签发吗？(Y/n)：", "y").lower() in ("y", "yes", "是")


def make_features(chosen, trial, days):
    """返回 (features, token_days, kind)。

    chosen: 收费功能代号列表
    trial:  是否试用（试用=14 天、全部功能）
    days:   正式授权的天数；None 或 0 表示永久
    """
    chosen = list(chosen)
    if trial:
        return ({name: None for name in [BASE_FEATURE] + chosen}, 14, "trial")
    if not days:
        return ({name: None for name in [BASE_FEATURE] + chosen}, 36500, "paid")
    features = {BASE_FEATURE: None}
    for name in chosen:
        features[name] = int(days)
    return (features, 36500, "paid")


def save_record(product, serial, token):
    """把签出的授权码存一份到 发证记录/<产品>/<序列号>.txt，返回路径。"""
    target_dir = os.path.join(RECORD_DIR, product)
    os.makedirs(target_dir, exist_ok=True)
    target = os.path.join(target_dir, serial + ".txt")
    with open(target, "w", encoding="utf-8") as handle:
        handle.write(token)
    return target


def save_result(product, identity, request, result, features, kind,
                save_txt=False):
    """写发证数据库（完整 token 已在 licenses.token 里）。

    默认只写数据库；save_txt=True 时额外留一份 txt 备份。
    """
    path = ""
    if save_txt:
        path = save_record(product, result["serial"], result["token"])
    记录.add_license(product, 产品登记.name_of(product) or product,
                     identity, request, result, features, kind)
    return path


def issue(product, features, days, kind, identity, issuer):
    request = issuer.read_request(identity)
    result = issuer.issue(identity, features, days=days, kind=kind)
    token = result["token"]

    print()
    print("=" * 58)
    print("签发结果")
    print("=" * 58)
    print("  产品：%s" % describe_product(product))
    print("  序列号：  %s" % result["serial"])
    print("  类型：    %s" % ("试用" if kind == "trial" else "正式"))
    print("  功能：")
    for name, own_days in features.items():
        expiry = result["exp"] if own_days is None else min(
            result["exp"], int(time.time()) + own_days * 86400)
        permanent = expiry - time.time() > 20 * 365 * 86400
        print("      %-8s %s" % (name, "永久" if permanent else "到期 " + format_date(expiry)))
    print()
    print("  授权码（%d 个字符，整段发给客户）：" % len(token))
    print()
    print(token)
    print()

    try:
        save_result(product, identity, request, result, features, kind)
    except Exception as error:
        print("  警告：写数据库失败（%s），授权码没有存档" % error)
    else:
        print("  已写入数据库：%s" % rel(os.path.join(TOOL_DIR, "发证记录.db")))
    print()
    print("  客户怎么用：打开程序 → 在启动窗口里粘贴这一整段授权码。")
    return 0


def run(_build_dir=None):
    """完整的发证流程（交互式；产品和功能从登记表里选）。"""
    print()
    print("=" * 58)
    print("② 发证：签发授权码")
    print("=" * 58)

    product, available = ask_product()
    trial, days = ask_term()
    if trial:
        chosen = list(available)
        print()
        print("试用授权自动包含全部功能：%s" % ("、".join(chosen) or "（这个产品没有收费功能）"))
    else:
        chosen = choose_features(available)
    identity = ask_identity()

    print()
    print("【5/5】厂商私钥（每次都要手工输入，程序不记忆）")
    issuer, _key_dir = 密钥.choose_secret(product, action="发证")

    features, token_days, kind = make_features(chosen, trial, days)

    if not preview(product, chosen, trial, days, identity):
        print("已取消。")
        return 1
    return issue(product, features, token_days, kind, identity, issuer)


if __name__ == "__main__":
    sys.exit(run())
