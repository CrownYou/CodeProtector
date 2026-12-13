# -*- coding: utf-8 -*-
"""功能元数据：从功能源码里读出"人看的名字"，并生成共用的功能清单。

加壳工具和客户端的菜单读同一份 ``功能清单.json``，客户看到的不再是
``export`` / ``mergepdf`` 这种代号::

    {
      "version": 1,
      "features": {
        "export": {
          "name": "PDF 导出",
          "description": "把报表导出为 PDF 文件",
          "group": "文档",
          "source": "code"
        }
      }
    }

``name`` 的来源顺序：

1. 人工别名 ``aliases``，``source`` 为 ``alias``；
2. 功能源码元数据里的名字，``source`` 为 ``code``；
3. ``COMMON_NAMES`` 常见代号表，``source`` 为 ``preset``；
4. 代号美化后的结果，``source`` 为 ``fallback``。

手动别名优先，方便已经发出去的产品改客户看到的名称；源码名字是
默认值，没有人工别名时才使用。

``description`` / ``group`` 只从源码元数据里取，不编造；没有就写空字符串。
源码元数据只做 AST / 文本解析，不 import、不 exec、不编译，所以读带
副作用的收费功能源码也安全。
"""
import ast
import json
import os
import re
import tempfile
from typing import Optional

CATALOG_FILE = "功能清单.json"

COMMON_NAMES = {
    "export": "导出",
    "import": "导入",
    "report": "报表",
    "backup": "备份",
    "chart": "图表",
    "multi": "批量处理",
    "qrcode": "二维码",
    "compress": "压缩",
    "mergepdf": "合并 PDF",
    "splitpdf": "拆分 PDF",
    "rename": "重命名",
    "watermark": "水印",
    "search": "搜索",
    "cloud": "云端同步",
    "encrypt": "加密",
    "decrypt": "解密",
    "exportpdf": "导出 PDF",
    "preview": "预览",
    "print": "打印",
    "ocr": "文字识别",
}

_SKIP_DIRS = {
    "bin", "obj", ".git", ".vs", ".idea", ".vscode", "node_modules",
    "packages", "testresults", "__pycache__", "venv", ".venv",
}
_CS_SECTION = re.compile(r"\[([^\[\]]*)\]", re.S)
_CS_METADATA = re.compile(
    r'(?:[A-Za-z_]\w*\s*\.\s*)*'
    r'(DisplayName|Description)(?:Attribute)?\s*'
    r'\(\s*(?:"((?:[^"\\]|\\.)*)"|@"((?:[^"]|"")*)")\s*\)',
    re.S)


def _text(value) -> str:
    """转成去掉首尾空白的字符串；None 和空白都算空。"""
    if value is None:
        return ""
    return str(value).strip()


def pretty_name(code) -> str:
    """把功能代号变成人看的名字：``merge_pdf`` -> ``Merge Pdf``。"""
    text = _text(code)
    if not text:
        return ""
    text = re.sub(r"[_\-\s]+", " ", text)
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
    words = []
    for word in text.split():
        if word.isupper() and len(word) > 1:
            words.append(word)
        else:
            words.append(word[:1].upper() + word[1:])
    return " ".join(words)


# --------------------------------------------------------------------------- #
# Python 源码元数据（只解析，不执行）
# --------------------------------------------------------------------------- #
def _constant_text(node) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.strip()
    return ""


def _literal_map(node) -> dict:
    if not isinstance(node, ast.Dict):
        return {}
    result = {}
    for key, value in zip(node.keys, node.values):
        if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
            continue
        text = _constant_text(value)
        if text:
            result[key.value.strip().lower()] = text
    return result


def python_metadata(path: str) -> dict:
    """读取 Python 功能源码顶层的 FEATURE_* 常量；读不了就返回 ``{}``。

    支持 ``FEATURE_TITLE`` / ``FEATURE_NAME`` / ``FEATURE_DESCRIPTION`` /
    ``FEATURE_GROUP``，也支持::

        FEATURE_INFO = {"name": "...", "description": "...", "group": "..."}

    两者都有时，单独的常量优先；``FEATURE_TITLE`` 优先于 ``FEATURE_NAME``。
    只认模块顶层的字面量赋值，不做任何求值。
    """
    try:
        with open(path, "rb") as handle:
            source = handle.read()
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError, ValueError, TypeError):
        return {}

    direct = {}
    info = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        text = _constant_text(value)
        for target in targets:
            if not isinstance(target, ast.Name):
                continue
            name = target.id
            if name in ("FEATURE_TITLE", "FEATURE_NAME",
                        "FEATURE_DESCRIPTION", "FEATURE_GROUP"):
                if text:
                    direct[name] = text
            elif name == "FEATURE_INFO":
                info = _literal_map(value)

    result = {}
    name = (direct.get("FEATURE_TITLE") or direct.get("FEATURE_NAME")
            or info.get("name"))
    if name:
        result["name"] = name
    for key, constant in (("description", "FEATURE_DESCRIPTION"),
                          ("group", "FEATURE_GROUP")):
        value = direct.get(constant) or info.get(key)
        if value:
            result[key] = value
    return result


# --------------------------------------------------------------------------- #
# C# 源码元数据（只读文件，不跑 dotnet）
# --------------------------------------------------------------------------- #
def _read_text(path: str) -> str:
    """按常见编码读文本；读不了就返回空字符串。"""
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except (OSError, TypeError):
        return ""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            return ""
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


_CS_ESCAPES = {
    "n": "\n", "r": "\r", "t": "\t", "0": "\0",
    "\\": "\\", '"': '"', "'": "'",
}


def _decode_cs_string(text: str) -> str:
    """还原 C# 普通字符串里的常见转义。"""
    out = []
    index = 0
    while index < len(text):
        char = text[index]
        if char != "\\" or index + 1 >= len(text):
            out.append(char)
            index += 1
            continue
        nxt = text[index + 1]
        if nxt == "u" and index + 6 <= len(text):
            digits = text[index + 2:index + 6]
            if re.fullmatch(r"[0-9A-Fa-f]{4}", digits):
                out.append(chr(int(digits, 16)))
                index += 6
                continue
        if nxt == "x":
            match = re.match(r"[0-9A-Fa-f]{1,4}", text[index + 2:])
            if match:
                out.append(chr(int(match.group(0), 16)))
                index += 2 + len(match.group(0))
                continue
        out.append(_CS_ESCAPES.get(nxt, "\\" + nxt))
        index += 2
    return "".join(out)


def csharp_metadata(path: str) -> dict:
    """读取 .cs 里的 ``[DisplayName("...")]`` / ``[Description("...")]``。

    也认 ``DisplayNameAttribute`` / ``DescriptionAttribute`` 和带命名空间
    的写法；同一个名字出现多次时，取源码里第一处。读不了返回 ``{}``。
    """
    text = _read_text(path)
    if not text:
        return {}
    found = {}
    for section in _CS_SECTION.finditer(text):
        for match in _CS_METADATA.finditer(section.group(1)):
            key = match.group(1).lower()
            if key in found:
                continue
            if match.group(2) is not None:
                value = _decode_cs_string(match.group(2))
            else:
                value = match.group(3).replace('""', '"')
            value = value.strip()
            if value:
                found[key] = value
        if "displayname" in found and "description" in found:
            break
    result = {}
    if "displayname" in found:
        result["name"] = found["displayname"]
    if "description" in found:
        result["description"] = found["description"]
    return result


# --------------------------------------------------------------------------- #
# C# 源码定位
# --------------------------------------------------------------------------- #
def _project_dir(project) -> str:
    text = _text(project).strip('"').strip("'")
    if not text:
        return ""
    path = os.path.abspath(text)
    if os.path.isdir(path):
        return path
    if path.lower().endswith(".csproj"):
        return os.path.dirname(path)
    return ""


def _pascal_from_code(code) -> str:
    words = re.split(r"[^0-9A-Za-z]+", _text(code))
    return "".join(word[:1].upper() + word[1:] for word in words if word)


def _pascal_class(assembly, code) -> str:
    name = os.path.basename(_text(assembly))
    lower = name.lower()
    if lower.endswith(".dll") or lower.endswith(".exe"):
        name = name[:-4]
    if name.lower().startswith("feature.") and len(name) > len("Feature."):
        return name[len("Feature."):]
    return _pascal_from_code(code)


def _sibling_feature_dirs(directory: str) -> list:
    """同级目录里的 ``Feature.*``（常见布局：``MyApp/`` 和 ``Feature.Export/``）。"""
    directory = os.path.abspath(directory)
    try:
        own = os.listdir(directory)
    except OSError:
        return []
    # 项目根自己就有 Feature.* 时，目录递归已经覆盖，别去翻隔壁产品。
    if any(name.lower().startswith("feature.")
           and os.path.isdir(os.path.join(directory, name)) for name in own):
        return []
    # 只有看起来像项目/源码目录时，才把父目录的同级 Feature.* 算进来。
    if not any(name.lower().endswith((".cs", ".csproj")) for name in own):
        return []
    parent = os.path.dirname(directory)
    if not parent or parent == directory:
        return []
    try:
        names = sorted(os.listdir(parent))
    except OSError:
        return []
    result = []
    for name in names:
        if not name.lower().startswith("feature."):
            continue
        path = os.path.join(parent, name)
        if os.path.isdir(path):
            result.append(path)
    return result


def _cs_files(roots) -> list:
    result = []
    for root in roots:
        for current, dirs, files in os.walk(root):
            dirs[:] = sorted(name for name in dirs
                             if name.lower() not in _SKIP_DIRS)
            for name in sorted(files):
                if name.lower().endswith(".cs"):
                    result.append(os.path.join(current, name))
    return result


def csharp_source_for(project, assembly, code) -> Optional[str]:
    """按功能找 C# 源码文件；找不到返回 ``None``，不抛异常。

    ``project`` 可以是 .csproj，也可以是目录。优先找
    ``Feature.{Pascal}/{Pascal}Feature.cs``，再按文件名、类声明兜底。
    """
    directory = _project_dir(project)
    if not directory or not os.path.isdir(directory):
        return None
    pascal = _pascal_class(assembly, code)
    if not pascal:
        return None
    preferred = pascal + "Feature.cs"
    siblings = _sibling_feature_dirs(directory)

    direct = [
        os.path.join(directory, "Feature." + pascal, preferred),
        os.path.join(directory, preferred),
    ]
    for feature_dir in siblings:
        direct.append(os.path.join(feature_dir, preferred))
    for path in direct:
        if os.path.isfile(path):
            return os.path.abspath(path)

    files = _cs_files([directory] + siblings)
    for path in files:
        if os.path.basename(path).lower() == preferred.lower():
            return os.path.abspath(path)
    pattern = re.compile(
        r"(?<![\w])class\s+" + re.escape(pascal + "Feature") + r"\b")
    for path in files:
        if pattern.search(_read_text(path)):
            return os.path.abspath(path)
    return None


# --------------------------------------------------------------------------- #
# 功能清单
# --------------------------------------------------------------------------- #
def build_catalog(codes, metadata=None, aliases=None) -> dict:
    """把功能代号、源码元数据和人工别名汇总成功能清单。

    ``metadata`` 形如 ``{code: {"name", "description", "group"}}``；
    ``aliases`` 形如 ``{code: "别名"}``，只在源码没写名字时兜底。
    """
    if isinstance(codes, str):
        codes = [codes]
    elif codes is None:
        codes = []
    if not isinstance(metadata, dict):
        metadata = {}
    if not isinstance(aliases, dict):
        aliases = {}

    features = {}
    for raw in codes:
        code = _text(raw)
        if not code or code in features:
            continue
        item = metadata.get(code)
        if not isinstance(item, dict):
            item = {}
        meta_name = _text(item.get("name"))
        description = _text(item.get("description"))
        group = _text(item.get("group"))
        alias = _text(aliases.get(code))
        preset = COMMON_NAMES.get(code) or COMMON_NAMES.get(code.lower())

        if alias:
            name, source = alias, "alias"
        elif meta_name:
            name, source = meta_name, "code"
        elif preset:
            name, source = preset, "preset"
        else:
            name, source = (pretty_name(code) or code), "fallback"

        features[code] = {
            "name": name,
            "description": description,
            "group": group,
            "source": source,
        }
    return {"version": 1, "features": features}


def write_catalog(build_dir, catalog) -> str:
    """原子写 ``<build_dir>/功能清单.json``，返回绝对路径。"""
    if not isinstance(catalog, dict):
        raise TypeError("catalog 必须是 dict")
    directory = os.path.abspath(str(build_dir))
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, CATALOG_FILE)
    fd, temp = tempfile.mkstemp(prefix=CATALOG_FILE + ".", suffix=".tmp",
                                dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(catalog, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
    return path


def read_catalog(build_dir) -> dict:
    """读回完整的功能清单：``{"version": 1, "features": {...}}``。

    文件缺失、JSON 坏掉、或 ``features`` 不是对象时返回 ``{}``。
    这里返回整个清单而不是只返回 ``features``，方便以后加版本字段。
    """
    path = os.path.join(os.path.abspath(str(build_dir)), CATALOG_FILE)
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("features"), dict):
        return {}
    return data
