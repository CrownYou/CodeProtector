# -*- coding: utf-8 -*-
"""产品登记表：产品标识 → 名称 + 收费功能。

产品标识是"产品名称的哈希"（打包时自动算），人不用记；这里存下它和名称的对应关系，
发证时就能按名称显示、按标识查功能。

登记表放在 产品登记.json，长这样：

    {
      "p3f9a1c2b4d5": {
        "name": "我的软件",
        "features": ["export", "report"],
        "updated_at": "2026-12-05 11:20:00"
      }
    }

它只是"方便选择"的索引，不参与签名，也不影响授权；删掉也能重新加壳生成。
"""
import json
import os
import time

from runtime_paths import app_dir

MODULE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)))  # 模块
TOOL_DIR = app_dir()                                                   # 用户数据目录
REGISTRY = os.path.join(TOOL_DIR, "产品登记.json")


def load():
    if not os.path.exists(REGISTRY):
        return {}
    try:
        with open(REGISTRY, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _save(data):
    with open(REGISTRY, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)


def register(product, name, features, aliases=None, app_info=None,
             contact=None):
    """加壳成功后调用：记下 标识 → 名称 + 收费功能 + 别名 + 软件信息。"""
    data = load()
    old = data.get(product) or {}
    old_aliases = old.get("aliases") if isinstance(old.get("aliases"), dict) else {}
    merged = dict(old_aliases)
    if aliases is not None:
        merged = {str(code): str(alias).strip()
                  for code, alias in aliases.items() if str(alias).strip()}
    old_info = old.get("app_info") if isinstance(old.get("app_info"), dict) else {}
    info = dict(old_info)
    if app_info is not None:
        info = dict(app_info)
    old_contact = str(old.get("contact") or "")
    data[product] = {
        "name": str(name),
        "features": sorted(features),
        "aliases": merged,
        "app_info": info,
        "contact": old_contact if contact is None else str(contact).strip(),
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _save(data)


def contact_of(product):
    """返回产品绑定的客户联系方式；没有就返回空字符串。"""
    record = load().get(product) or {}
    return str(record.get("contact") or "").strip()


def app_info_of(product):
    """返回软件图标/作者/版本等信息；没有就返回空 dict。"""
    record = load().get(product) or {}
    info = record.get("app_info")
    return dict(info) if isinstance(info, dict) else {}


def set_app_info(product, name, info, features=None, aliases=None):
    """保存软件信息；产品还没登记时一并建一条。"""
    data = load()
    record = data.get(product)
    if not record:
        record = {"name": str(name), "features": sorted(features or []),
                  "aliases": dict(aliases or {})}
        data[product] = record
    record["app_info"] = dict(info)
    record["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _save(data)
    return True


def aliases_of(product):
    """返回这个产品登记的 {功能代号: 别名}。"""
    record = load().get(product) or {}
    aliases = record.get("aliases")
    return dict(aliases) if isinstance(aliases, dict) else {}


def set_aliases(product, aliases):
    """只更新别名；产品还没登记时返回 False。"""
    data = load()
    record = data.get(product)
    if not record:
        return False
    record["aliases"] = {str(code): str(alias).strip()
                         for code, alias in aliases.items() if str(alias).strip()}
    record["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _save(data)
    return True


def products():
    """按名称排好序的 [(标识, 记录)]。"""
    return sorted(load().items(),
                  key=lambda pair: (pair[1].get("name") or pair[0]).lower())


def name_of(product):
    record = load().get(product)
    return str(record.get("name", "")) if record else ""


def find_by_name(name):
    """按名称找标识；找不到返回 None。"""
    for product, record in load().items():
        if record.get("name") == name:
            return product
    return None


def features_of(product):
    record = load().get(product)
    return list(record.get("features", [])) if record else []


def forget(product):
    data = load()
    if product in data:
        data.pop(product)
        _save(data)
        return True
    return False
