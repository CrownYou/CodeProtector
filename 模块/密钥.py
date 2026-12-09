# -*- coding: utf-8 -*-
"""一机一码授权工具共用的一套密钥规则。

两条铁律：
    1. 私钥每次都必须由人手工输入，程序不记忆路径；私钥可以用使用密码加密，
       密码默认不保存，开启“本次运行记住密码”时也只存内存；
    2. 公钥可以绑定到一个绝对路径，用来核对手工输入的私钥
       是不是"这个产品该用的那一把"，防止拿错密钥签出对不上的授权。

一个产品只需要一个文件：
    <产品名称>_private.pem    签名私钥（内容密钥由它确定性推导，不再单独存文件）
公钥 <产品名称>_public.pem 可有可无（没有就从私钥推）。
密钥放在 密钥/<产品名称>/ 下，文件名带产品名称，读写目录时一眼就能认出来。
"""
import getpass
import hashlib
import json
import os
import shutil
import tempfile
import time

from cryptography.hazmat.primitives import serialization

from runtime_paths import app_dir

from licensing import Issuer, token as tokenlib

MODULE_DIR = os.path.dirname(os.path.abspath(__file__))   # 模块
TOOL_DIR = app_dir()                                      # 工具（放密钥和记录）
KEYS_ROOT = os.path.join(TOOL_DIR, "密钥")
PUBLIC_BINDING_FILE = os.path.join(TOOL_DIR, "公钥绑定.json")


# 本次运行的可选密码缓存。只存在内存里，绝不写盘。
_REMEMBER_PASSWORDS = False
_PASSWORD_CACHE = {}


def _cache_key(path):
    return os.path.normcase(os.path.abspath(str(path)))


def set_remember_passwords(value):
    """设置“本次运行记住密码”；关闭时立即清空缓存。"""
    global _REMEMBER_PASSWORDS
    _REMEMBER_PASSWORDS = bool(value)
    if not _REMEMBER_PASSWORDS:
        _PASSWORD_CACHE.clear()


def remember_passwords():
    return _REMEMBER_PASSWORDS


def remember_password(path, password):
    if _REMEMBER_PASSWORDS and password:
        _PASSWORD_CACHE[_cache_key(path)] = str(password)


def known_password(path):
    if not _REMEMBER_PASSWORDS or not path:
        return ""
    resolved = resolve_private(path) or path
    return _PASSWORD_CACHE.get(_cache_key(resolved), "")


def forget_password(path):
    _PASSWORD_CACHE.pop(_cache_key(path), None)


def clear_passwords():
    _PASSWORD_CACHE.clear()


def is_private_key_encrypted(private_path):
    resolved = resolve_private(private_path)
    if not resolved:
        return False
    return tokenlib.private_key_is_encrypted(resolved)


def change_private_password(private_path, old_password, new_password):
    """用旧密码解密、用新密码重新加密，原子替换并保留 .bak。"""
    resolved = resolve_private(private_path)
    if resolved is None:
        raise ValueError("找不到可用的私钥：%s" % private_path)
    if not new_password:
        raise ValueError("新密码不能为空。")
    try:
        key = tokenlib.load_private_key(resolved, old_password or None)
    except Exception as error:
        raise ValueError("旧密码错误，或私钥文件已损坏。") from error
    encrypted = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(new_password.encode("utf-8")),
    )
    directory = os.path.dirname(resolved)
    old_encrypted = tokenlib.private_key_is_encrypted(resolved)
    fd, temporary = tempfile.mkstemp(prefix=".key-", suffix=".tmp",
                                     dir=directory)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encrypted)
        # 只备份已加密的旧文件；旧文件未加密时不能把明文私钥留成 .bak。
        if old_encrypted:
            shutil.copyfile(resolved, resolved + ".bak")
        os.replace(temporary, resolved)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
    if _REMEMBER_PASSWORDS:
        remember_password(resolved, new_password)
    return resolved


def safe_name(name):
    """把产品名称变成可以当文件名/目录名的一小段。"""
    text = str(name or "").strip()
    cleaned = "".join("_" if ch in '\\/:*?"<>|' else ch for ch in text)
    return cleaned or "product"


def keys_dir(name):
    """这个产品默认的密钥目录：密钥/<产品名称>/。"""
    return os.path.join(KEYS_ROOT, safe_name(name))


def private_path(name):
    return os.path.join(keys_dir(name), "%s_private.pem" % safe_name(name))


def public_pem_path(name):
    return os.path.join(keys_dir(name), "%s_public.pem" % safe_name(name))


def resolve_private(path):
    """把用户给的路径解析成私钥文件：.pem 文件，或含唯一 *_private.pem 的目录。"""
    if not path:
        return None
    candidate = os.path.abspath(str(path).strip().strip('"').strip("'"))
    if os.path.isfile(candidate):
        return candidate if candidate.lower().endswith(".pem") else None
    if os.path.isdir(candidate):
        found = sorted(name for name in os.listdir(candidate)
                       if name.endswith("_private.pem") or name == "ed25519_private.pem")
        if len(found) == 1:
            return os.path.join(candidate, found[0])
    return None


def explain_private_path():
    return "私钥 .pem 文件（形如 <产品名称>_private.pem），也可以给包含它的目录"


# --------------------------------------------------------------------------- #
# 公钥绑定（唯一允许被记住的东西）
# --------------------------------------------------------------------------- #
def load_public_bindings():
    if not os.path.exists(PUBLIC_BINDING_FILE):
        return {}
    try:
        with open(PUBLIC_BINDING_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _write_public_bindings(bindings):
    with open(PUBLIC_BINDING_FILE, "w", encoding="utf-8") as handle:
        json.dump(bindings, handle, ensure_ascii=False, indent=2, sort_keys=True)


def _public_pem_from_record(record):
    """读取绑定记录里的公钥 PEM 内容。"""
    if not isinstance(record, dict):
        return None
    value = record.get("public_key_pem")
    if not value:
        return None
    if isinstance(value, bytes):
        return value.strip()
    value = str(value).strip()
    if "BEGIN" not in value:
        return None
    return value.encode("utf-8")


def bind_public(product, public_key):
    """把产品绑定到公钥内容。

    public_key 既可以是 PEM 内容，也可以是公钥文件路径；写盘时只保存
    PEM 内容，不保存路径，因此公钥文件以后移动/删除都不影响核对。
    """
    if isinstance(public_key, bytes):
        pem = public_key
    else:
        value = str(public_key).strip()
        if "BEGIN" in value:
            pem = value.encode("utf-8")
        elif os.path.isfile(value):
            with open(value, "rb") as handle:
                pem = handle.read()
        else:
            raise ValueError("不是有效的公钥 PEM 内容或文件：%s" % value)
    if b"BEGIN" not in pem:
        raise ValueError("公钥内容不是 PEM 格式")
    pem = pem.strip()
    bindings = load_public_bindings()
    bindings[product] = {
        "public_key_pem": pem.decode("utf-8"),
        "fingerprint": public_fingerprint(pem),
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _write_public_bindings(bindings)


def bound_public_pem(product):
    """返回绑定的公钥 PEM 内容。"""
    record = load_public_bindings().get(product)
    return _public_pem_from_record(record)


def bound_public(product):
    """给界面显示的绑定摘要，不再返回文件路径。"""
    pem = bound_public_pem(product)
    if pem:
        return "公钥指纹 %s" % public_fingerprint(pem)
    record = load_public_bindings().get(product)
    if record:
        return "绑定记录不是公钥内容格式或内容缺失，请换绑"
    return None


def unbind_public(product):
    bindings = load_public_bindings()
    if product in bindings:
        bindings.pop(product)
        _write_public_bindings(bindings)
        return True
    return False


def public_fingerprint(public_pem):
    key = public_pem
    if isinstance(key, str):
        key = key.encode("utf-8")
    key = key.strip()
    return hashlib.sha256(key).hexdigest()[:16]


def check_against_binding(product, issuer_public_pem):
    """返回 (状态, 说明)。状态：ok / unbound / missing / mismatch。"""
    bindings = load_public_bindings()
    record = bindings.get(product)
    if not record:
        return "unbound", "这个产品还没有绑定公钥"
    expected = bound_public_pem(product)
    if expected is None:
        return "missing", "绑定记录不是公钥内容格式或内容缺失，请换绑"
    if public_fingerprint(expected) == public_fingerprint(issuer_public_pem):
        return "ok", "公钥核对通过（%s）" % public_fingerprint(expected)
    return "mismatch", (
        "你输入的私钥和绑定的公钥不是同一套（绑定指纹：%s）"
        % public_fingerprint(expected))


# --------------------------------------------------------------------------- #
# 非交互接口（GUI 用）
# --------------------------------------------------------------------------- #
def create_keys(name, password=None):
    """生成一套新密钥（不覆盖）。返回私钥路径；已存在抛 ValueError。"""
    path = private_path(name)
    if os.path.exists(path):
        raise ValueError("这个产品已经有一套密钥了：\n%s" % path)
    Issuer.create(name, keys_dir(name), password=password)
    return path


def regenerate_keys(name, password=None):
    """备份旧密钥后生成新密钥，返回 (新私钥, 备份目录或空)。"""
    old_dir = keys_dir(name)
    backup = ""
    if os.path.isdir(old_dir) and os.listdir(old_dir):
        stamp = time.strftime("%Y%m%d_%H%M%S")
        backup = os.path.join(KEYS_ROOT, safe_name(name) + "_备份_" + stamp)
        suffix = 1
        while os.path.exists(backup):
            suffix += 1
            backup = os.path.join(KEYS_ROOT, "%s_备份_%s_%d"
                                  % (safe_name(name), stamp, suffix))
        shutil.move(old_dir, backup)
    path = private_path(name)
    Issuer.create(name, keys_dir(name), password=password)
    return path, backup


def remember_public(name, issuer):
    """把公钥写到 密钥/<名称>/<名称>_public.pem，返回路径。"""
    path = public_pem_path(name)
    os.makedirs(keys_dir(name), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(issuer.public_key_pem())
    return path


def load_issuer(product, private_path_or_dir, password=None,
                allow_mismatch=False):
    """非交互：加载私钥并核对公钥绑定。

    password 用于解密加密私钥；为空时尝试本次运行缓存。
    返回 (issuer, 私钥文件, status, detail)；status 是 ok / missing / unbound。
    默认遇到 mismatch 直接抛 ValueError；allow_mismatch=True 时返回 issuer，
    由调用方决定是否换绑。
    """
    resolved = resolve_private(private_path_or_dir)
    if resolved is None:
        raise ValueError("找不到可用的私钥：%s\n需要形如 <产品名称>_private.pem 的文件"
                         % private_path_or_dir)
    password = password or known_password(resolved)
    try:
        issuer = Issuer.load(product, resolved, password=password or None)
    except ValueError:
        raise
    if password:
        remember_password(resolved, password)
    status, detail = check_against_binding(product, issuer.public_key_pem())
    if status in ("mismatch", "missing") and not allow_mismatch:
        raise ValueError(detail + "\n\n请使用换绑功能重新绑定公钥。")
    return issuer, resolved, status, detail


# --------------------------------------------------------------------------- #
# 控制台版（打包流程用）
# --------------------------------------------------------------------------- #
def generate_secret(name, password=None):
    """在默认位置生成一套新密钥；已有就不覆盖。返回私钥路径或 None。"""
    path = private_path(name)
    if os.path.exists(path):
        print("      默认位置已有一套密钥：%s（不会覆盖）" % path)
        return None
    Issuer.create(name, keys_dir(name), password=password)
    print("      已生成新密钥 -> %s" % path)
    print("      请立刻备份这个私钥文件：丢了，这个产品以后就无法再签发授权。")
    return path


def offer_bind_public(product, issuer, private_file):
    """自动把公钥绑定到私钥旁边（不再询问）。"""
    stem = os.path.splitext(os.path.basename(private_file))[0]
    if stem.endswith("_private"):
        stem = stem[: -len("_private")]
    candidate = os.path.join(os.path.dirname(private_file), stem + "_public.pem")
    with open(candidate, "wb") as handle:
        handle.write(issuer.public_key_pem())
    bind_public(product, candidate)
    print("      已自动绑定公钥 -> %s（以后每次都会核对）" % candidate)


def choose_secret(product, name, action="构建"):
    """让用户手工提供私钥，返回 (issuer, 私钥文件路径)。

    只需要一个私钥 .pem 文件；私钥永远不记忆，每次都要你输入。
    """
    print()
    print("【密钥】产品 %r 的私钥 —— 每次%s都要手工提供，程序不记忆。" % (name, action))
    print("      只需要私钥文件（%s_private.pem）；也可以给包含它的目录。" % safe_name(name))
    print("      1) 手工输入私钥文件路径")
    print("      2) 生成一对新的（第一次用这个产品时）")
    print("      3) 退回到解绑公钥（如果拿错密钥了）")
    print("      4) 退出")
    generated_password = None
    while True:
        choice = input("      请选择 [1]：").strip() or "1"
        if choice == "4":
            raise SystemExit(0)
        if choice == "3":
            print("      已解除公钥绑定" if unbind_public(product) else "      本来就没有绑定")
            continue
        if choice == "2":
            password = getpass.getpass("      新私钥密码（至少 6 位）：")
            if len(password) < 6:
                print("      密码至少 6 位。")
                continue
            if password != getpass.getpass("      再输一次密码："):
                print("      两次密码不一致。")
                continue
            generated = generate_secret(name, password=password)
            if generated is None:
                continue
            private_file = generated
            generated_password = password
            break
        text = input("      私钥文件：").strip()
        private_file = resolve_private(text)
        if private_file is None:
            print("      没找到可用的私钥（%s）" % explain_private_path())
            continue
        break

    issuer = Issuer.load(product, private_file,
                         password=generated_password or getpass.getpass(
                             "      私钥密码：")
                         if is_private_key_encrypted(private_file) else None)
    status, detail = check_against_binding(product, issuer.public_key_pem())
    if status == "mismatch":
        raise SystemExit(
            "      %s\n"
            "      用错密钥签出来的授权装不进这个产品的构建，已停止。\n"
            "      要换绑请选 3（解绑）后重来。" % detail)
    print("      %s" % detail)
    if status == "missing":
        raise SystemExit(
            "      %s\n"
            "      请先换绑公钥，不能直接忽略旧绑定。" % detail)
    if status == "unbound":
        offer_bind_public(product, issuer, private_file)
    return issuer, private_file
