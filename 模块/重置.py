# -*- coding: utf-8 -*-
"""一键把项目恢复到初始状态。

文件位置：<项目根>/模块/重置.py

会删除：
    <程序目录>/<程序>/*_dist/     构建产物（授权状态在它内部，一起删掉）
    <程序目录>/<程序>/授权/       老版本遗留的授权目录
    发证记录/、发证记录*.db       签发记录和数据库
    密钥/<产品>/                  各产品的密钥（可用 --keep-keys 保留）
    公钥绑定.json、产品登记.json
    图标/、界面设置.json
    CSharp示例/、Python示例/      生成的测试示例
    各种 __pycache__、C# bin/obj

会保留：
    <程序目录>/<程序>/主程序.py、context.py、src/
    一机一码授权工具.py、模块/、README.md、重置.py 本身

用法（在项目根目录执行）：
    python 模块/重置.py
    python 模块/重置.py --dry-run
    python 模块/重置.py --yes
    python 模块/重置.py --keep-keys
"""
import argparse
import glob
import os
import shutil
import sys

from runtime_paths import app_dir, resource_dir

MODULE_DIR = os.path.join(resource_dir(), "模块")
SANDBOX = app_dir()
TOOL_DIR = SANDBOX
PROGRAMS = os.path.join(SANDBOX, "我的程序")
PYTHON_SAMPLES = os.path.join(SANDBOX, "Python示例")
CSHARP_SAMPLES = os.path.join(SANDBOX, "CSharp示例")
CSHARP_CORE = os.path.join(resource_dir(), "模块", "csharp")
KEYS_ROOT = os.path.join(SANDBOX, "密钥")
BINDING_FILE = os.path.join(SANDBOX, "公钥绑定.json")
REGISTRY_FILE = os.path.join(SANDBOX, "产品登记.json")
DB_FILE = os.path.join(SANDBOX, "发证记录.db")
UI_SETTINGS = os.path.join(SANDBOX, "界面设置.json")
ICON_ROOT = os.path.join(SANDBOX, "图标")
RECORD_DIR = os.path.join(SANDBOX, "发证记录")
PROGRAM_ROOTS = (PROGRAMS, PYTHON_SAMPLES, TOOL_DIR)
LEGACY_DB_BACKUPS = ("发证记录_旧盐备份.db",)

CATEGORY_INFO = [
    ("build", "构建产物 / 绿色包", "各程序的 *_dist、旧构建目录"),
    ("licenses", "客户授权状态", "各程序目录下的 授权/"),
    ("records", "发证记录 / 数据库", "发证记录、发证记录.db、客户数据"),
    ("keys", "产品密钥 / 公钥绑定", "密钥/、公钥绑定.json"),
    ("registry", "产品登记", "产品名称、功能、别名、软件信息"),
    ("appinfo", "软件图标 / 界面设置", "图标/、界面设置.json"),
    ("samples_csharp", "C# 测试示例", "CSharp示例（用于加壳的示例程序）"),
    ("samples_python", "Python 测试示例", "Python示例（生成的 Python 测试程序）"),
    ("cache", "构建缓存", "__pycache__、C# bin/obj"),
]


def rel(path):
    try:
        return os.path.relpath(path, SANDBOX)
    except ValueError:
        return path


def prune(targets):
    """如果某个目录本身要删，就不重复列出它的子项。"""
    kept = []
    for path in targets:
        redundant = False
        for other in targets:
            if other == path or not os.path.isdir(other):
                continue
            try:
                if os.path.commonpath([path, other]) == other:
                    redundant = True
                    break
            except ValueError:
                continue
        if not redundant:
            kept.append(path)
    return kept


def _program_dirs():
    seen = set()
    for root in PROGRAM_ROOTS:
        if not os.path.isdir(root):
            continue
        for program in sorted(os.listdir(root)):
            program_dir = os.path.join(root, program)
            if program_dir in seen or not os.path.isdir(program_dir):
                continue
            if (os.path.exists(os.path.join(program_dir, "主程序.py"))
                    or os.path.exists(os.path.join(program_dir, "context.py"))):
                seen.add(program_dir)
                yield program_dir


def collect(keep_keys=False):
    """返回要删除的路径列表（目录/文件混在一起）。"""
    targets = []

    for program_dir in _program_dirs():
        for name in sorted(os.listdir(program_dir)):
            path = os.path.join(program_dir, name)
            if not os.path.isdir(path):
                continue
            if name.endswith("_dist") or name == "授权":
                targets.append(path)

    for legacy in ("构建", "授权"):
        path = os.path.join(SANDBOX, legacy)
        if os.path.isdir(path):
            targets.append(path)
    for path in glob.glob(os.path.join(SANDBOX, "构建_*")):
        if os.path.isdir(path):
            targets.append(path)

    for path in (RECORD_DIR, DB_FILE):
        if os.path.exists(path):
            targets.append(path)
    for backup_name in LEGACY_DB_BACKUPS:
        path = os.path.join(SANDBOX, backup_name)
        if os.path.exists(path):
            targets.append(path)

    if os.path.exists(UI_SETTINGS):
        targets.append(UI_SETTINGS)
    if os.path.isdir(ICON_ROOT):
        targets.append(ICON_ROOT)
    if os.path.isdir(CSHARP_SAMPLES):
        targets.append(CSHARP_SAMPLES)
    if os.path.isdir(PYTHON_SAMPLES):
        targets.append(PYTHON_SAMPLES)

    if os.path.exists(REGISTRY_FILE):
        targets.append(REGISTRY_FILE)

    if not keep_keys:
        if os.path.isdir(KEYS_ROOT):
            for product in sorted(os.listdir(KEYS_ROOT)):
                path = os.path.join(KEYS_ROOT, product)
                if os.path.isdir(path):
                    targets.append(path)
        if os.path.exists(BINDING_FILE):
            targets.append(BINDING_FILE)

    for current, dirs, _files in os.walk(SANDBOX):
        if "__pycache__" in dirs:
            targets.append(os.path.join(current, "__pycache__"))
            dirs.remove("__pycache__")
    if os.path.isdir(CSHARP_CORE):
        for current, dirs, _files in os.walk(CSHARP_CORE):
            for name in list(dirs):
                if name in ("bin", "obj"):
                    targets.append(os.path.join(current, name))
                    dirs.remove(name)
    return prune(targets)


def category_targets():
    """按类别收集可清理项，供 GUI 的“恢复出厂设置”使用。"""
    targets = {key: [] for key, _label, _desc in CATEGORY_INFO}

    for program_dir in _program_dirs():
        for name in sorted(os.listdir(program_dir)):
            path = os.path.join(program_dir, name)
            if not os.path.isdir(path):
                continue
            if name.endswith("_dist"):
                targets["build"].append(path)
            elif name == "授权":
                targets["licenses"].append(path)

    for legacy in ("构建", "授权"):
        path = os.path.join(SANDBOX, legacy)
        if os.path.isdir(path):
            targets["build" if legacy == "构建" else "licenses"].append(path)
    for path in glob.glob(os.path.join(SANDBOX, "构建_*")):
        if os.path.isdir(path):
            targets["build"].append(path)

    for path in (RECORD_DIR, DB_FILE):
        if os.path.exists(path):
            targets["records"].append(path)
    for backup_name in LEGACY_DB_BACKUPS:
        path = os.path.join(SANDBOX, backup_name)
        if os.path.exists(path):
            targets["records"].append(path)

    if os.path.isdir(KEYS_ROOT):
        for product in sorted(os.listdir(KEYS_ROOT)):
            path = os.path.join(KEYS_ROOT, product)
            if os.path.isdir(path):
                targets["keys"].append(path)
    if os.path.exists(BINDING_FILE):
        targets["keys"].append(BINDING_FILE)

    if os.path.exists(REGISTRY_FILE):
        targets["registry"].append(REGISTRY_FILE)
    if os.path.isdir(ICON_ROOT):
        targets["appinfo"].append(ICON_ROOT)
    if os.path.exists(UI_SETTINGS):
        targets["appinfo"].append(UI_SETTINGS)
    if os.path.isdir(CSHARP_SAMPLES):
        targets["samples_csharp"].append(CSHARP_SAMPLES)
    if os.path.isdir(PYTHON_SAMPLES):
        targets["samples_python"].append(PYTHON_SAMPLES)

    for current, dirs, _files in os.walk(SANDBOX):
        if "__pycache__" in dirs:
            targets["cache"].append(os.path.join(current, "__pycache__"))
            dirs.remove("__pycache__")
    if os.path.isdir(CSHARP_CORE):
        for current, dirs, _files in os.walk(CSHARP_CORE):
            for name in list(dirs):
                if name in ("bin", "obj"):
                    targets["cache"].append(os.path.join(current, name))
                    dirs.remove(name)

    return {key: prune(value) for key, value in targets.items()}


def describe(path):
    kind = "目录" if os.path.isdir(path) else "文件"
    return "[%s] %s" % (kind, rel(path))


def remove(path):
    try:
        if os.path.isdir(path):
            shutil.rmtree(path)
        elif os.path.exists(path):
            os.remove(path)
        return True
    except OSError as error:
        print("  删除失败：%s（%s）" % (rel(path), error))
        return False


def next_steps():
    print()
    print("接下来这样体验：")
    print("  1) python 一机一码授权工具.py")
    print("  2) 「⑤ 生成测试代码」生成一个示例，或直接在「① 加壳」选主程序；")
    print("     填产品名称，没有密钥就点「生成新密钥」，再点「开始加壳」")
    print("  3) 运行新生成的启动器：")
    print("       <软件名>/<软件名>_dist/启动器.py")
    print("  4) 复制启动器里的身份码，到一机一码授权工具「② 发证」签发授权码")
    print("  5) 把授权码粘回启动器激活；以后加买功能用 授权查看.pyw")


def main(argv=None):
    parser = argparse.ArgumentParser(description="把项目恢复到初始状态")
    parser.add_argument("--yes", action="store_true", help="不再询问，直接删除")
    parser.add_argument("--dry-run", action="store_true",
                        help="只列出要删除的内容，不实际删除")
    parser.add_argument("--keep-keys", action="store_true",
                        help="保留 密钥/ 和 公钥绑定.json，只清产物与授权")
    args = parser.parse_args(argv)

    targets = collect(keep_keys=args.keep_keys)
    print()
    print("=" * 56)
    print("把项目恢复到初始状态")
    print("=" * 56)
    if not targets:
        print("当前没有需要清理的内容。")
        return 0

    print("将删除 %d 项：" % len(targets))
    for path in targets:
        print("  " + describe(path))
    print()
    if args.keep_keys:
        print("保留：密钥/、公钥绑定.json")
    else:
        print("注意：密钥会被删除，已签出的授权因此无法再续签"
              "（可用 --keep-keys 保留）")
    print("保留：<程序>/*.py、<程序>/src/、模块/licensing/、README.md、重置.py")
    print()

    if args.dry_run:
        print("（--dry-run：什么都没删）")
        return 0
    if not args.yes:
        answer = input("确认删除？输入 yes 继续：").strip().lower()
        if answer not in ("yes", "y"):
            print("已取消。")
            return 0

    failed = 0
    for path in targets:
        if not remove(path):
            failed += 1
    print()
    if failed:
        print("完成，但有 %d 项删除失败。" % failed)
    else:
        print("完成，已恢复到初始状态。")
    next_steps()
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
