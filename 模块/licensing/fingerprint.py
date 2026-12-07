# -*- coding: utf-8 -*-
"""多源机器指纹。

为什么不用 Win32_Processor.ProcessorId
------------------------------------
原方案（CodeProtector.py 里的 ``cpu.ProcessorId``）取的是 CPUID.01h 返回的
EDX:ECX，也就是"特性位 + 型号/步进"。它的后果是：

* 同型号、同步进的 CPU 返回值完全一致 —— 在一台 i5-8250U 上签发的激活码，
  可以激活全网所有 i5-8250U 的机器；
* 虚拟机更糟，同一宿主批量开出来的机器很可能全部相同。

所以这里改成"多源 + 投票"：

* 主标识（PRIMARY）：SMBIOS 的 System UUID、Windows 的 MachineGuid。
  这两个才是真正跟着这一台机器/这一份系统安装走的；
* 次标识（SECONDARY）：主板序列号、整机序列号、系统盘卷序列号、
  BIOS 版本、CPU 型号 —— 用来在客户换硬盘、重装系统后仍能对上人。

校验规则（见 ``match``）：至少命中一个主标识，且命中总数不低于 3 个。
判定"是否同一台机器"必须容忍一定变化，否则客户换个硬盘就要人工重发授权。

所有组件的值都会先做 SHA-256（默认不带产品盐，同一台机器跨产品一致）再放进 token，
避免把客户的主板序列号、卷序列号明文写进授权文件。
"""
import ctypes
import hashlib
import os
import winreg
from ctypes import wintypes

PRIMARY = ("smbios_uuid", "machine_guid")
SECONDARY = ("baseboard_serial", "system_serial", "volume_serial", "bios_version", "cpu_name")

MIN_MATCH = 3

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.GetSystemFirmwareTable.argtypes = [wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
_kernel32.GetSystemFirmwareTable.restype = wintypes.UINT

_INVALID = {"", "0", "none", "to be filled by o.e.m.", "default string",
            "system serial number", "not specified", "0123456789"}


def _clean(value) -> str:
    """统一清洗：去空白、转小写、剔掉主板厂商的占位串。"""
    if value is None:
        return ""
    text = str(value).strip().strip("\x00")
    if text.lower() in _INVALID:
        return ""
    return text


def _smbios_table() -> bytes:
    """取原始 SMBIOS 表（RawSMBIOSData）。

    注意 provider 标识的字节序：C 里的 'RSMB' 是 MSVC 多字符常量，
    值为 0x52534D42（大端序）；按小端转成 0x424D5352 会直接返回
    ERROR_INVALID_FUNCTION。
    """
    provider = int.from_bytes(b"RSMB", "big")
    size = _kernel32.GetSystemFirmwareTable(provider, 0, None, 0)
    if not size:
        return b""
    buf = ctypes.create_string_buffer(size)
    written = _kernel32.GetSystemFirmwareTable(provider, 0, buf, size)
    return buf.raw[:written] if written else b""


def _smbios_structs(raw: bytes):
    """逐个产出 (类型, 格式化区字节, 字符串表)。

    每条结构的结束标志是"字符串表结尾的双 NUL"，用 find 定位它比
    手工累加偏移可靠——没有字符串时结束符紧跟在格式化区之后，
    有字符串时紧跟在最后一个字符串之后。
    """
    if len(raw) < 8:
        return
    total = int.from_bytes(raw[4:8], "little")
    end = min(8 + total, len(raw))
    pos = 8
    while pos + 4 <= end:
        stype, slen = raw[pos], raw[pos + 1]
        if slen < 4 or pos + slen > end:
            break
        formatted = raw[pos:pos + slen]
        strings_start = pos + slen
        terminator = raw.find(b"\x00\x00", strings_start, end)
        if terminator < 0:
            terminator = end
        strings = [item.decode("latin-1", "replace")
                   for item in raw[strings_start:terminator].split(b"\x00") if item]
        yield stype, formatted, strings
        pos = terminator + 2


def _smbios_str(strings, index: int) -> str:
    """按 1 基索引取字符串表中的项。"""
    if 1 <= index <= len(strings):
        return _clean(strings[index - 1])
    return ""


def _format_uuid(raw16: bytes) -> str:
    """SMBIOS 的 UUID 前三个字段是小端序，需要翻转后再拼。"""
    if len(raw16) != 16:
        return ""
    if raw16 == b"\x00" * 16 or raw16 == b"\xff" * 16:
        return ""
    head = raw16[0:4][::-1].hex()
    mid = raw16[4:6][::-1].hex()
    tail = raw16[6:8][::-1].hex()
    return "%s-%s-%s-%s-%s" % (head, mid, tail, raw16[8:10].hex(), raw16[10:16].hex())


def _machine_guid() -> str:
    """Windows 安装唯一标识，重装系统会变，克隆系统会重复。"""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            value, _ = winreg.QueryValueEx(key, "MachineGuid")
            return _clean(value).lower()
    except OSError:
        return ""


def _cpu_name() -> str:
    """CPU 型号串。注意这是"型号级"信息，同型号机器相同，只作弱佐证。"""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            return _clean(value)
    except OSError:
        return ""


def _volume_serial(root: str = None) -> str:
    """系统盘卷序列号。格式化会变，换盘会变。"""
    root = root or os.environ.get("SystemDrive", "C:") + "\\"
    serial = wintypes.DWORD()
    ok = _kernel32.GetVolumeInformationW(ctypes.c_wchar_p(root), None, 0,
                                         ctypes.byref(serial), None, None, None, 0)
    return "%08X" % serial.value if ok else ""


def components() -> dict:
    """采集原始组件值（未哈希）。"""
    raw = _smbios_table()
    result = {"smbios_uuid": "", "system_serial": "", "baseboard_serial": "", "bios_version": ""}
    for stype, formatted, strings in _smbios_structs(raw):
        if stype == 0 and len(formatted) >= 6:          # BIOS 信息
            result["bios_version"] = result["bios_version"] or _smbios_str(strings, formatted[5])
        elif stype == 1 and len(formatted) >= 24:        # 整机信息
            result["smbios_uuid"] = result["smbios_uuid"] or _format_uuid(formatted[8:24])
            result["system_serial"] = result["system_serial"] or _smbios_str(strings, formatted[7])
        elif stype == 2 and len(formatted) >= 8:         # 主板信息
            result["baseboard_serial"] = result["baseboard_serial"] or _smbios_str(strings, formatted[7])
    result["machine_guid"] = _machine_guid()
    result["volume_serial"] = _volume_serial()
    result["cpu_name"] = _cpu_name()
    return {k: v for k, v in result.items() if v}


def identity(product: str = "", salt: str = None) -> dict:
    """生成哈希化的机器身份：``{"id": 总哈希, "cmp": {组件: 哈希}}``。

    ``id`` 用于快速全等比较，``cmp`` 用于容忍部分变化的投票比较。

    默认**不带产品盐**：同一台电脑的所有产品共用一个机器标识，
    方便 CRM 按机器归户。产品隔离由授权码里的 ``prod`` 字段和设备密钥保证。
    ``salt`` 参数仅用于特殊场景（例如测试里想构造隔离的机器身份）。
    """
    salt_bytes = (salt if salt is not None else "").encode("utf-8")
    result = {}
    seen_values = set()
    for name, value in sorted(components().items()):
        # 有些机器上 system_serial 与 baseboard_serial 是同一个值，
        # 去重后避免"一个来源被投了三次票"
        if value in seen_values:
            continue
        seen_values.add(value)
        digest = hashlib.sha256(salt_bytes + b"|" + name.encode() + b"|" + value.encode("utf-8"))
        result[name] = digest.hexdigest()[:16]
    joined = b"\x00".join(k.encode() + b"=" + v.encode() for k, v in sorted(result.items()))
    return {"id": hashlib.sha256(salt_bytes + b"|" + joined).hexdigest(), "cmp": result}


def match(enrolled: dict, current: dict) -> dict:
    """比较登记时与当前的身份，返回比较明细。

    - ``ok``：是否判定为同一台机器；
    - ``matched``：命中的组件名；
    - ``missing``：登记了但现在取不到（例如插了 USB 网卡、BIOS 关闭等）。

    规则：至少命中一个"主标识"，并且命中总数 >= MIN_MATCH。
    若登记时压根没有主标识（极少数机器取不到 SMBIOS），退化为只看命中数量。
    """
    enrolled = enrolled or {}
    current = current or {}
    matched = [k for k, v in current.items() if enrolled.get(k) and enrolled.get(k) == v]
    missing = [k for k, v in enrolled.items() if v and k not in current]
    primary_present = [k for k in PRIMARY if enrolled.get(k)]
    total = len([1 for v in enrolled.values() if v])
    # 没有主标识就无法区分"同型号的两台机器"，只能拒绝（宁可不发证，也不能一码多机）
    primary_ok = bool(primary_present) and any(k in matched for k in primary_present)
    need = min(MIN_MATCH, total)
    return {"ok": bool(primary_ok and len(matched) >= need),
            "matched": matched, "missing": missing,
            "need": need, "primary_ok": primary_ok}
