# -*- coding: utf-8 -*-
"""C# 加壳后端：publish -> 加密功能 DLL -> 生成启动器和 配置.json。"""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from runtime_paths import resource_dir

from licensing import Issuer
import 产品登记
import 密钥
import 功能元数据

CSHARP_DIR = os.path.join(resource_dir(), "模块", "csharp")
DEFAULT_ICON = os.path.join(CSHARP_DIR, "Default.ico")
LAUNCHER_DIR = os.path.join(CSHARP_DIR, "License.Launcher")
CORE_PROJECT = os.path.join(CSHARP_DIR, "License.Core", "License.Core.csproj")
WINFORMS_PROJECT = os.path.join(CSHARP_DIR, "License.WinForms", "License.WinForms.csproj")
LAUNCHER_PROJECT = os.path.join(LAUNCHER_DIR, "License.Launcher.csproj")

MAGIC = b"LCA1"
KEY_SALT = b"LC1-feature"


def product_id(name):
    import 打包
    return 打包.product_id(name)


def run(command, cwd=None):
    result = subprocess.run(command, cwd=cwd, text=True,
                            encoding="utf-8", capture_output=True)
    if result.returncode != 0:
        raise RuntimeError("命令失败：%s\n%s\n%s"
                           % (" ".join(command), result.stdout, result.stderr))
    return result


def publish_app(project, output):
    """发布成框架依赖的文件夹（运行时由启动器自带）。"""
    run(["dotnet", "publish", project, "-c", "Release", "-r", "win-x64",
         "--self-contained", "false", "-o", output])


def encrypt_module(source, target, feature, feature_key):
    with open(source, "rb") as handle:
        plain = handle.read()
    name = feature.encode("utf-8")
    nonce = os.urandom(12)
    aes_key = hashlib.sha256(KEY_SALT + feature_key).digest()
    cipher = AESGCM(aes_key).encrypt(nonce, plain, name)
    with open(target, "wb") as handle:
        handle.write(MAGIC)
        handle.write(len(name).to_bytes(2, "little"))
        handle.write(name)
        handle.write(nonce)
        handle.write(cipher)


def _xml_escape(value):
    return (str(value or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _version4(value, fallback="1.0.0.0"):
    parts = [part for part in str(value or "").strip().split(".") if part != ""]
    if not parts:
        return fallback
    while len(parts) < 4:
        parts.append("0")
    return ".".join(parts[:4])


def build_launcher(public_pem, program_key, output, product, title, main_dll,
                   modules, app_info=None):
    """在临时目录编译一个写死产品公钥/程序密钥的启动器，self-contained。"""
    app_info = app_info or {}
    """在临时目录编译一个写死产品公钥/程序密钥的启动器，self-contained。"""
    temp = tempfile.mkdtemp(prefix="cs-launcher-")
    try:
        for name in ("Program.cs", "LauncherConfig.cs", "ShellApi.cs"):
            shutil.copyfile(os.path.join(LAUNCHER_DIR, name),
                            os.path.join(temp, name))
        with open(os.path.join(temp, "ProductKey.cs"), "w", encoding="utf-8") as handle:
            handle.write("namespace LicenseLauncher;\n"
                         "internal static class ProductKey\n{\n"
                         "    public const string Pem = @\"%s\";\n"
                         "    public const string ProgramKey = \"%s\";\n}\n"
                         % (public_pem.replace('"', '""'),
                            base64.b64encode(program_key).decode("ascii")))
        metadata = []
        version = _version4(app_info.get("version"))
        icon_rel = (app_info.get("icon") or "").strip()
        icon_path = ""
        if icon_rel:
            candidate = icon_rel if os.path.isabs(icon_rel) else \
                os.path.join(密钥.TOOL_DIR, icon_rel)
            if os.path.isfile(candidate):
                icon_path = os.path.join(temp, "app.ico")
                shutil.copyfile(candidate, icon_path)
        if not icon_path and os.path.isfile(DEFAULT_ICON):
            icon_path = os.path.join(temp, "app.ico")
            shutil.copyfile(DEFAULT_ICON, icon_path)
        fields = [
            ("AssemblyTitle", app_info.get("description") or app_info.get("title") or title),
            ("Description", app_info.get("description") or ""),
            ("Company", app_info.get("company") or ""),
            ("Product", app_info.get("title") or title),
            ("Copyright", app_info.get("copyright") or ""),
            ("FileVersion", version),
            ("AssemblyVersion", version),
            ("Version", version),
        ]
        for key, value in fields:
            if value:
                metadata.append("    <%s>%s</%s>" % (
                    key, _xml_escape(value), key))
        if icon_path:
            metadata.append("    <ApplicationIcon>%s</ApplicationIcon>"
                            % _xml_escape(icon_path))
        with open(os.path.join(temp, "License.Launcher.csproj"), "w",
                  encoding="utf-8") as handle:
            handle.write("""<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>WinExe</OutputType>
    <TargetFramework>net10.0-windows</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <UseWindowsForms>true</UseWindowsForms>
    <RootNamespace>LicenseLauncher</RootNamespace>
    <AssemblyName>License.Launcher</AssemblyName>
%s
  </PropertyGroup>
  <ItemGroup>
    <ProjectReference Include="%s" />
    <ProjectReference Include="%s" />
  </ItemGroup>
</Project>
""" % ("\n".join(metadata), CORE_PROJECT, WINFORMS_PROJECT))
        publish = os.path.join(temp, "publish")
        run(["dotnet", "publish", os.path.join(temp, "License.Launcher.csproj"),
             "-c", "Release", "-r", "win-x64", "--self-contained", "true",
             "-p:PublishSingleFile=true",
             "-p:IncludeNativeLibrariesForSelfExtract=true",
             "-p:DebugType=None", "-p:DebugSymbols=false",
             "-o", publish])
        os.makedirs(output, exist_ok=True)
        for name in os.listdir(publish):
            source = os.path.join(publish, name)
            target = os.path.join(output, name)
            if os.path.isdir(source):
                if os.path.isdir(target):
                    shutil.rmtree(target)
                shutil.copytree(source, target, dirs_exist_ok=True)
            else:
                shutil.copyfile(source, target)
        return os.path.join(output, "License.Launcher.exe")
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def write_viewer_launcher(output):
    """生成一个便携的授权查看入口（调用启动器 --view）。"""
    path = os.path.join(output, "授权查看.cmd")
    with open(path, "w", encoding="gbk", newline="\r\n") as handle:
        handle.write("@echo off\r\n")
        handle.write('start "" "%~dp0启动器.exe" --view\r\n')
    return path


def write_config(output, product, title, certificate, main_dll, modules,
                 contact="", feature_info=None):
    config = {
        "v": 1,
        "product": product,
        "title": title,
        "certificate": certificate,
        "main": main_dll,
        "modules": modules,
        "feature_info": feature_info or {},
        "contact": str(contact or "").strip(),
    }
    with open(os.path.join(output, "配置.json"), "w", encoding="utf-8") as handle:
        json.dump(config, handle, ensure_ascii=False, indent=2)


def pack(project, name, private_key, output, module_files, publish=True,
         aliases=None, app_info=None, password=None, contact=None,
         metadata_source=None):
    """module_files: [(code, assembly, path)]；完成绿色包输出。

    metadata_source 指向原始项目目录，用于读取 [DisplayName]/[Description]。
    project 可能是扫描时生成的发布目录，里面没有 .cs 源码。
    """
    issuer, _resolved, status, _detail = 密钥.load_issuer(
        product_id(name), private_key, password=password)
    product = issuer.product
    if status == "missing":
        raise ValueError("公钥绑定内容不可用，请回到加壳页使用换绑功能。")
    if status == "unbound":
        密钥.remember_public(name, issuer)
        密钥.bind_public(product, issuer.public_key_pem())
    work = tempfile.mkdtemp(prefix="cs-pack-")
    try:
        app_publish = os.path.join(work, "app")
        if os.path.isdir(project):
            app_publish = project
        else:
            publish_app(project, app_publish)
        os.makedirs(output, exist_ok=True)
        for item in os.listdir(app_publish):
            source = os.path.join(app_publish, item)
            target = os.path.join(output, item)
            if os.path.isdir(source):
                shutil.copytree(source, target, dirs_exist_ok=True)
            else:
                shutil.copyfile(source, target)

        main_dll = name + ".dll"
        if not os.path.exists(os.path.join(output, main_dll)):
            raise RuntimeError("发布目录里找不到主程序 %s" % main_dll)
        # apphost 会绕过启动器，直接删掉
        for junk in (name + ".exe", name + ".pdb"):
            path = os.path.join(output, junk)
            if os.path.exists(path):
                os.remove(path)

        modules = {}
        module_dir = os.path.join(output, "dll")
        os.makedirs(module_dir, exist_ok=True)
        selected_names = {os.path.basename(path) for _c, _a, path in module_files}
        plain_features = sorted(
            item for item in os.listdir(output)
            if item.startswith("Feature.")
            and item.endswith(".dll")
            and item not in selected_names)
        for code, assembly, path in module_files:
            filename = os.path.basename(path)
            source = os.path.join(output, filename)
            if not os.path.exists(source):
                raise RuntimeError("发布目录里找不到功能 DLL：%s" % filename)
            encrypted = filename + ".bin"
            encrypt_module(source, os.path.join(module_dir, encrypted),
                           code, issuer.feature_key(code))
            os.remove(source)
            pdb = os.path.splitext(source)[0] + ".pdb"
            if os.path.exists(pdb):
                os.remove(pdb)
            modules[code] = {"code": code, "assembly": assembly,
                             "file": "dll/" + encrypted, "name": code}

        # 未选中的 Feature DLL 按依赖保留在 dist 中，构建日志会提示。

        program_key = os.urandom(32)
        encrypt_module(os.path.join(output, main_dll),
                       os.path.join(output, main_dll), "main", program_key)
        main_pdb = os.path.splitext(os.path.join(output, main_dll))[0] + ".pdb"
        if os.path.exists(main_pdb):
            os.remove(main_pdb)
        # 功能清单：源码元数据优先，旧别名只给老功能兜底
        metadata = {}
        source_for_meta = metadata_source or project
        for code, assembly, _path in module_files:
            source_cs = 功能元数据.csharp_source_for(
                source_for_meta, assembly, code)
            if source_cs:
                item = 功能元数据.csharp_metadata(source_cs)
                if item:
                    metadata[code] = item
        catalog = 功能元数据.build_catalog(
            [code for code, _assembly, _path in module_files],
            metadata, aliases)
        功能元数据.write_catalog(output, catalog)
        for code, item in catalog["features"].items():
            if code in modules:
                modules[code]["name"] = item.get("name") or code

        certificate = issuer.product_statement(name)
        write_config(output, product, name, certificate, main_dll, modules,
                     contact=contact, feature_info=catalog["features"])
        launcher = build_launcher(issuer.public_key_pem().decode("ascii"),
                                  program_key, output, product, name, main_dll,
                                  modules, app_info=app_info)
        target_launcher = os.path.join(output, "启动器.exe")
        if os.path.abspath(launcher) != os.path.abspath(target_launcher):
            os.replace(launcher, target_launcher)
        write_viewer_launcher(output)
        resolved_aliases = {
            code: item["name"] for code, item in catalog["features"].items()
            if item.get("name")
        }
        产品登记.register(product, name, sorted(modules),
                         aliases=resolved_aliases, app_info=app_info,
                         contact=contact)
        return {"output": output, "product": product, "launcher": target_launcher,
                "modules": modules, "plain_features": plain_features}
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    # 调试用：python csharp_pack.py <csproj> <名称> <私钥> <输出目录>
    if len(sys.argv) < 5:
        print("用法：python csharp_pack.py <csproj> <名称> <私钥> <输出目录>")
        raise SystemExit(1)
    project, name, key, out = sys.argv[1:5]
    print(pack(project, name, key, out, []))
