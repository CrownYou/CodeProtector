# -*- coding: utf-8 -*-
"""打包模块：把程序切成"主程序 + 加密的收费功能"。

约定很小，也都在同一个文件夹里：
    主程序.py        你的程序（菜单、界面、流程都在这里），加密成 main.bin
    func_<代号>.py   一个收费功能一个文件，入口必须叫 run()，加密成 mod/<代号>.bin
    context.py       组合根注入点，原样发出去

没有包、没有装饰器：收费功能就是"独立的文件"，代号就是文件名。
功能文件顶部的 FEATURE_TITLE / FEATURE_DESCRIPTION 会生成客户端功能清单。
"""
import ast
import hashlib
import json
import os
import shutil
import sys
import time

from runtime_paths import app_dir, resource_dir

MODULE_DIR = os.path.join(resource_dir(), "模块")   # 资源目录
TOOL_DIR = app_dir()                                # 用户数据目录
SANDBOX_DIR = TOOL_DIR
PROJECT_ROOT = TOOL_DIR
sys.path.insert(0, PROJECT_ROOT)      # 兜底：项目根也有 licensing
sys.path.insert(0, MODULE_DIR)        # 模块/licensing + 密钥/产品登记

import 密钥  # noqa: E402
import 产品登记  # noqa: E402
import 功能元数据  # noqa: E402
from licensing import featurekit  # noqa: E402

CONTEXT_FILE = "context.py"
INIT_FILE = "__init__.py"
FEATURE_PREFIX = "func_"


def product_id(name):
    """产品标识 = 产品名称的哈希，固定 13 位，不用人记。"""
    digest = hashlib.sha256(name.strip().encode("utf-8")).hexdigest()
    return "p" + digest[:12]


def safe_folder(name):
    """名称转成可以当目录名的一小段（去掉 Windows 不允许的字符）。"""
    cleaned = "".join("_" if ch in '\\/:*?"<>|' else ch for ch in name.strip())
    return cleaned or "app"


def default_build(main_path, name):
    """默认构建目录：程序根目录下的 <名称>_dist。

    源码放在 src/（或 app/）里时，构建目录放到 src 的上一级，别把产物塞进源码目录。
    """
    main_dir = os.path.dirname(os.path.abspath(main_path))
    base = main_dir
    if os.path.basename(main_dir).lower() in ("src", "app"):
        base = os.path.dirname(main_dir)
    return os.path.join(base, safe_folder(name) + "_dist")


def rel(path):
    try:
        return os.path.relpath(path, PROJECT_ROOT)
    except ValueError:
        return path


def size(path):
    return os.path.getsize(path) if os.path.exists(path) else 0


def top_level_names(path):
    """源码里定义了哪些顶层函数（只解析，不执行）。"""
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            tree = ast.parse(handle.read(), filename=path)
    except SyntaxError as error:
        raise SystemExit("读不懂 %s：第 %s 行 %s"
                         % (os.path.basename(path), error.lineno, error.msg))
    return {node.name for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


# --------------------------------------------------------------------------- #
# 扫描 + 人工确认（加壳的人有最终决定权）
# --------------------------------------------------------------------------- #
def check_code(code):
    if not code or not all(ch.isascii() and (ch.isalnum() or ch in "_-") for ch in code):
        return "功能代号 %r 只能用英文字母、数字、下划线" % code
    return None


def check_entry(program_dir, filename):
    path = os.path.join(program_dir, filename)
    if not os.path.exists(path):
        return "找不到文件：%s" % filename
    if "run" not in top_level_names(path):
        return "%s 里没有 def run()：收费功能入口必须叫 run" % filename
    return None


def code_from_filename(filename):
    stem = os.path.splitext(os.path.basename(filename))[0]
    if stem.startswith(FEATURE_PREFIX):
        stem = stem[len(FEATURE_PREFIX):]
    cleaned = "".join(ch for ch in stem if ch.isascii() and (ch.isalnum() or ch in "_-"))
    return cleaned or "feature"


def source_roots(program_dir):
    """源码可能直接放程序目录，也可能放在 src/ 里。"""
    roots = [program_dir]
    src = os.path.join(program_dir, "src")
    if os.path.isdir(src):
        roots.append(src)
    return roots


def source_file(program_dir, filename):
    """按文件名在程序目录和 src/ 里找文件，返回绝对路径或 None。"""
    for root in source_roots(program_dir):
        path = os.path.join(root, filename)
        if os.path.isfile(path):
            return path
    return None


def scan(program_dir, main_path):
    """扫描程序目录和 src/：func_*.py 算收费功能，其余 .py 列出来等人认。

    返回的 filename 是相对程序目录的路径（如 ``src/func_pdf.py``），
    后面构建、校验都用这个相对路径。
    """
    reserved = {os.path.basename(main_path), CONTEXT_FILE, INIT_FILE}
    features, candidates, problems = [], [], []
    for root in source_roots(program_dir):
        for filename in sorted(os.listdir(root)):
            full = os.path.join(root, filename)
            if not os.path.isfile(full):
                continue
            if not filename.endswith(".py") or filename in reserved:
                continue
            relative = os.path.relpath(full, program_dir)
            if not filename.startswith(FEATURE_PREFIX):
                candidates.append(relative)
                continue
            code = filename[len(FEATURE_PREFIX):-len(".py")]
            problem = check_code(code) or check_entry(program_dir, relative)
            if problem:
                problems.append(problem)
                candidates.append(relative)
                continue
            features.append((code, relative))
    return features, candidates, problems


def show(features, candidates, main_path):
    print()
    print("【2/3】确认收费功能（初稿按文件名识别，你可以改）")
    if features:
        for index, (code, filename) in enumerate(features, 1):
            print("  %d. %-8s ← %s" % (index, code, filename))
    else:
        print("  （没有识别到收费功能）")
    print("  %s 里的代码都按免费处理。" % os.path.basename(main_path))
    if candidates:
        print()
        print("  这些 .py 没被识别（可能是收费功能，也可能是帮手模块）：")
        for filename in candidates:
            print("     - %s" % filename)


def review(features, candidates, program_dir, main_path):
    """让负责加壳的人确认/修改。返回 features；返回 None 表示退出。"""
    while True:
        show(features, candidates, main_path)
        print()
        print("  回车 = 就这样打包；a = 登记一个文件；d = 删除一项；r = 重新扫描；q = 退出")
        try:
            choice = input("  选择：").strip().lower()
        except EOFError:
            return features
        if choice == "":
            return features
        if choice == "q":
            return None
        if choice == "r":
            features, candidates, problems = scan(program_dir, main_path)
            for problem in problems:
                print("  ✗ %s" % problem)
            continue
        if choice == "a":
            if not candidates:
                print("  没有可登记的文件了。")
                continue
            print("  可登记的文件：" + "、".join(candidates))
            text = input("  文件（文件名或左边的序号）：").strip().strip('"').strip("'")
            filename = text
            if text.isdigit() and 1 <= int(text) <= len(candidates):
                filename = candidates[int(text) - 1]
            if filename not in candidates:
                print("  这不是上面列出的文件：%s" % filename)
                continue
            default = code_from_filename(filename)
            code = input("  功能代号 [%s]：" % default).strip() or default
            problem = check_code(code) or check_entry(program_dir, filename)
            if problem:
                print("  ✗ %s" % problem)
                continue
            if any(existing == code for existing, _file in features):
                print("  ✗ 代号 %r 已经用过了。" % code)
                continue
            features.append((code, filename))
            candidates.remove(filename)
            continue
        if choice == "d":
            if not features:
                print("  没有可删的。")
                continue
            text = input("  删掉第几项（1~%d）：" % len(features)).strip()
            if text.isdigit() and 1 <= int(text) <= len(features):
                _code, filename = features.pop(int(text) - 1)
                candidates.append(filename)
                candidates.sort()
            else:
                print("  序号不对。")
            continue
        print("  没有这个选项。")


# --------------------------------------------------------------------------- #
# 问用户
# --------------------------------------------------------------------------- #
def ask_main(path=None):
    if path:
        if not os.path.exists(path):
            raise SystemExit("找不到主程序文件：%s" % path)
        return os.path.abspath(path)

    print()
    print("【1/3】要加壳的主程序")
    print("      例如：我的程序/<程序名>/主程序.py")
    print("      同一个文件夹里要有 context.py。")
    while True:
        text = input("主程序路径（可以把文件拖进窗口）：").strip().strip('"').strip("'")
        if text and os.path.exists(text):
            return os.path.abspath(text)
        print("  找不到这个文件，请重新输入。")


def check_program(main_path):
    program_dir = os.path.dirname(os.path.abspath(main_path))
    if source_file(program_dir, CONTEXT_FILE) is None:
        raise SystemExit("程序文件夹（或 src/）里缺少 %s：%s"
                         % (CONTEXT_FILE, program_dir))
    if "main" not in top_level_names(main_path):
        raise SystemExit("%s 里没有 def main()：启动器要调用它" % main_path)
    return program_dir


def ask_product_name(value=None):
    if value:
        return value.strip()
    print()
    print("【2/3】产品名称（中文也行）")
    print("      会显示在客户的激活窗口里，比如：我的软件")
    print("      产品标识由它自动算出来，不用你填。")
    while True:
        text = input("产品名称：").strip()
        if text:
            return text
        print("  名称不能为空。")


# --------------------------------------------------------------------------- #
# 加壳
# --------------------------------------------------------------------------- #
def copy_dependencies(program_dir, build_dir, main_path, features):
    """把主程序依赖的非收费文件复制到构建目录。

    收费功能只以加密后的 mod/*.bin 形式发布；其余辅助模块、免费功能、
    图片、数据文件、requirements.txt 等按相对路径原样复制。
    """
    program_abs = os.path.abspath(program_dir)
    build_abs = os.path.abspath(build_dir)
    main_abs = os.path.abspath(main_path)
    selected = {os.path.abspath(os.path.join(program_dir, filename))
                for _code, filename in features}
    reserved_root = {
        CONTEXT_FILE, "启动器.py", "授权核心.py", "授权查看.pyw",
        "配置.json", "程序密钥.bin", "main.bin", "mod", "licensing",
    }
    skipped_dirs = {"__pycache__", ".git", ".idea", ".venv", "venv",
                    "node_modules", "bin", "obj", "dist", "build"}
    copied = 0
    plain_features = []
    for root, dirs, files in os.walk(program_abs):
        dirs[:] = [name for name in dirs
                   if name not in skipped_dirs
                   and os.path.abspath(os.path.join(root, name)) != build_abs]
        for filename in sorted(files):
            full = os.path.abspath(os.path.join(root, filename))
            if full == main_abs or full in selected:
                continue
            relative = os.path.relpath(full, program_abs)
            basename = os.path.basename(relative)
            if basename == CONTEXT_FILE:
                continue
            if filename.endswith((".pyc", ".pyo")):
                continue
            if filename.endswith(("_private.pem", ".p12", ".pfx")):
                continue
            if relative in reserved_root:
                continue
            if full == build_abs or full.startswith(build_abs + os.sep):
                continue
            target = os.path.join(build_dir, relative)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(full, target)
            copied += 1
            if basename.startswith(FEATURE_PREFIX) and basename.endswith(".py"):
                plain_features.append(relative)
    return copied, plain_features


def build(main_path, features, name, build_dir, issuer, private_path,
          aliases=None, contact=None):
    program_dir = check_program(main_path)
    product = product_id(name)
    print()
    print("开始加壳……")
    os.makedirs(os.path.join(build_dir, "mod"), exist_ok=True)

    # 1) 主程序：随机程序密钥加密（免费代码都在里面）
    program_key = os.urandom(32)
    with open(os.path.join(build_dir, "程序密钥.bin"), "wb") as handle:
        handle.write(program_key)
    main_bin = os.path.join(build_dir, "main.bin")
    featurekit.build_module(main_path, "main", program_key, main_bin)
    print("  主程序    %-18s -> main.bin        %6d 字节" % (
        os.path.basename(main_path), size(main_bin)))

    # 2) 收费功能：每个文件一个功能，用各自的功能密钥加密
    codes = []
    for code, filename in features:
        codes.append(code)
        target = os.path.join(build_dir, "mod", code + ".bin")
        featurekit.build_module(os.path.join(program_dir, filename), code,
                                issuer.feature_key(code), target)
        print("  收费功能  %-18s -> mod/%-11s %6d 字节" % (
            filename, code + ".bin", size(target)))

    # 3) context.py：原样发出去（壳要注入运行器）
    shutil.copyfile(source_file(program_dir, CONTEXT_FILE),
                    os.path.join(build_dir, CONTEXT_FILE))
    print("  上下文    %-18s -> %s（明文，只有运行器）" % (CONTEXT_FILE, CONTEXT_FILE))

    copied, plain_features = copy_dependencies(
        program_dir, build_dir, main_path, features)
    print("  依赖文件  %d 个（辅助模块、免费功能、数据文件等）" % copied)
    if plain_features:
        print("  注意：以下未选中的 func_*.py 会作为明文依赖复制：")
        for item in plain_features:
            print("    - %s" % item)

    # 4) 功能清单：源码元数据优先，旧别名只给老功能兜底
    metadata = {}
    for code, filename in features:
        path = source_file(program_dir, filename)
        if path:
            item = 功能元数据.python_metadata(path)
            if item:
                metadata[code] = item
    catalog = 功能元数据.build_catalog(codes, metadata, aliases)
    catalog_path = 功能元数据.write_catalog(build_dir, catalog)
    print("  功能清单  %-18s -> %s" % (
        "功能清单.json", os.path.basename(catalog_path)))

    # 5) 配置：启动器只要这些
    certificate = issuer.product_statement(name)
    config = {
        "product": product,
        "title": name,
        "certificate": certificate,
        "main": os.path.basename(main_path),
        "context": CONTEXT_FILE,
        "features": codes,
        "feature_info": catalog["features"],
        "contact": str(contact or "").strip(),
        "source": program_dir,
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(os.path.join(build_dir, "配置.json"), "w", encoding="utf-8") as handle:
        json.dump(config, handle, ensure_ascii=False, indent=2)

    # 6) 授权核心：把公钥写死进去（不发布单独的 公钥.pem，否则谁都能换掉它）
    stale_public = os.path.join(build_dir, "公钥.pem")
    if os.path.exists(stale_public):
        os.remove(stale_public)          # 清掉旧版本遗留的公钥文件
    with open(os.path.join(MODULE_DIR, "授权核心模板.py"), "r",
              encoding="utf-8") as handle:
        core_source = handle.read()
    if "PUBLIC_KEY_PEM = None" not in core_source:
        raise SystemExit("授权核心模板里没有 PUBLIC_KEY_PEM 占位符，无法写入公钥。")
    public_pem = issuer.public_key_pem().decode("ascii")
    core_source = core_source.replace(
        "PUBLIC_KEY_PEM = None",
        'PUBLIC_KEY_PEM = b"""%s"""' % public_pem)
    with open(os.path.join(build_dir, "授权核心.py"), "w", encoding="utf-8") as handle:
        handle.write(core_source)

    # 6) 启动器 + 授权查看器（都不含密钥，公钥在 授权核心.py 里）
    shutil.copyfile(os.path.join(MODULE_DIR, "启动器模板.py"),
                    os.path.join(build_dir, "启动器.py"))
    shutil.copyfile(os.path.join(MODULE_DIR, "授权查看模板.pyw"),
                    os.path.join(build_dir, "授权查看.pyw"))
    icon_src = os.path.join(MODULE_DIR, "授权工具.ico")
    if os.path.isfile(icon_src):
        shutil.copyfile(icon_src, os.path.join(build_dir, "图标.ico"))

    library_src = os.path.join(MODULE_DIR, "licensing")
    library_dst = os.path.join(build_dir, "licensing")
    if os.path.isdir(library_src):
        if os.path.isdir(library_dst):
            shutil.rmtree(library_dst)
        shutil.copytree(library_src, library_dst,
                        ignore=shutil.ignore_patterns("__pycache__"))
    else:
        print("  警告：找不到 模块/licensing，构建目录将无法独立运行。")

    print()
    print("产品名称：%s" % name)
    print("产品标识：%s（名称的哈希，自动生成）" % product)
    print("收费功能：%s" % ("、".join(codes) or "（没有收费功能）"))
    print("本次使用的私钥文件：%s" % private_path)
    print("构建目录：%s" % rel(build_dir))
    # 8) 登记产品：别名取最终功能清单里的显示名
    resolved_aliases = {
        code: item["name"] for code, item in catalog["features"].items()
        if item.get("name")
    }
    产品登记.register(product, name, codes, aliases=resolved_aliases,
                     contact=contact)
    print("已登记产品 %r：发证时按名称显示。" % name)
    print()
    print("发给客户的是整个构建目录；源码目录不要发出去。")
    print()
    print("下一步：")
    print("  python %s            # 正常运行（加密后的）"
          % rel(os.path.join(build_dir, "启动器.py")))
    print("  python %s --dev      # 开发模式（直接跑源码，全部功能放行）"
          % rel(os.path.join(build_dir, "启动器.py")))
    print("  回到 一机一码授权工具 的「② 发证」")
    return 0


def clean(build_dir):
    if os.path.isdir(build_dir):
        shutil.rmtree(build_dir)
        print("已删除 %s（源码和密钥都没动）" % rel(build_dir))
    else:
        print("没有需要清理的构建产物：%s" % rel(build_dir))
    return 0


def run(build_dir=None):
    print()
    print("=" * 58)
    print("① 加壳：主程序加密 + 收费功能逐个加密")
    print("=" * 58)
    main_path = ask_main()
    program_dir = os.path.dirname(main_path)
    features, candidates, problems = scan(program_dir, main_path)
    for problem in problems:
        print()
        print("  ✗ %s" % problem)
    features = review(features, candidates, program_dir, main_path)
    if features is None:
        print("已取消。")
        return 1
    if not features:
        print()
        print("  提醒：没有收费功能，加壳后整个程序都是免费代码。")
    name = ask_product_name()
    product = product_id(name)
    print("  产品标识：%s（名称的哈希）" % product)
    issuer, private_path = 密钥.choose_secret(product, name, action="构建")
    target = build_dir or os.environ.get("LC_BUILD_DIR") or default_build(main_path, name)
    return build(main_path, features, name, os.path.abspath(target), issuer, private_path)


if __name__ == "__main__":
    sys.exit(run())
