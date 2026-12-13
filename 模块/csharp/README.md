# C# 授权核心（M2）

这是 Python 一机一码工具的 C# 授权核心，当前完成 M2：

- `License.Core`：身份码 `LCR1`、授权码 `LC1`、产品声明 `PCS1`；
- Ed25519 验签、X25519 + HKDF-SHA256 + AES-GCM 解功能密钥；
- 机器指纹与 Python 完全一致（全局 `machine_id`，不带产品盐）；
- `license.dat` 用 DPAPI（机器范围）保存 token、设备私钥、最后运行时间；
- 授权目录优先 `<程序目录>\授权`，不可写回退 `%ProgramData%\YimaLicense\<产品>`；
- `License.WinForms`：WinForms 激活窗口、授权状态窗口；
- `License.Launcher`：通用 WinForms 启动器，加载主程序、按授权解密 `Feature.*.dll.bin`；
- `CSharp示例/`：被加壳的 DemoApp（完全独立，不引用工具核心）。

## 目录

```
License.Core/       协议、指纹、授权存储、LCA1 模块解密
License.WinForms/   WinForms 激活窗口
License.Launcher/   通用启动器（加壳工具会编译它）
OneCode.CSharp.sln  核心库解决方案

../CSharp示例/      被加壳示例程序（完全独立，不引用工具核心）
  DemoApp/          主程序 + Feature.Report/Export
```

## 环境

- Windows 10/11
- .NET 10 SDK（`dotnet --info` 能显示 10.x）

## 构建

```powershell
# 工具运行时（Core / WinForms / Launcher）
dotnet build 模块/csharp/OneCode.CSharp.sln

# 被加壳示例程序（独立，不需要工具源码也能编译）
dotnet build CSharp示例/DemoApp/DemoApp.csproj
```

## 通用壳：怎么加壳

1. 打开 `一机一码授权工具.py`，切到「⑥ 设置」→「给 C# 加壳」；
2. 选 C# 项目 `.csproj` 或已经 publish 的目录；
3. 产品名称 = 主程序集名称（例如 `DemoApp`）；
4. 私钥：`<产品名称>_private.pem`，没有就点「生成新密钥」；
5. 选输出目录，点「扫描收费功能」；
6. 列表里会显示 `Feature.*.dll`，按 Ctrl 多选要加密的模块；
7. 点「开始加壳」，生成绿色包：
   - `启动器.exe`（单文件，自带运行时）
   - `授权查看.cmd`（打开授权状态/续期窗口）
   - 主程序 DLL（LCA1 加密，启动器内解密）
   - `配置.json`
   - `dll/Feature.*.dll.bin`（加密）
8. 运行 `启动器.exe` 复制身份码，回「② 发证」选这个 C# 产品签发；
9. 把授权码粘回启动器激活。
10. 以后可以直接在主程序里调用 `LicenseShellApi.ShowLicenseStatus(Handle)` 打开授权状态/续期窗口；
    也可以保留 `授权查看.cmd` 作为独立入口。

功能 DLL 约定：

- 文件名必须是 `Feature.<代号>.dll`，例如 `Feature.Report.dll`；
- 代号自动取小写 `report`，发证页显示的就是这个代号；
- 主程序不能叫 `Feature.*`，且它的 `.dll` 名字要等于产品名称；
- 没有选中任何功能 DLL 时，只做整机授权（启动器只做授权门禁，不加密模块）。

产物里没有原始的 `Feature.*.dll`；功能模块放在 `dll/`，只有 `.bin`；主程序 DLL 也是 LCA1 加密，
直接 `dotnet 主程序.dll` 会报 BadImageFormat。

## 业务程序内打开授权窗口

启动器启动主程序前会 `ShellApi.Attach(client, title, features, contact)`。
主程序里的 `ShellApi.cs` 通过反射桥调用：

```csharp
if (LicenseShellApi.IsViewerAvailable())
{
    var changed = LicenseShellApi.ShowLicenseStatus(Handle);
    if (changed) RefreshLicenseUi();
}
```

`ShowLicenseStatus` 在业务主窗口内用 `ShowDialog(owner)` 打开
`LicenseStatusForm`，不会启动第二个查看器进程。

## 功能名称

C# 功能类上加：

```csharp
using System.ComponentModel;

[DisplayName("导出 Excel")]
[Description("把当前账本导出为 .xlsx")]
public sealed class ExportFeature { ... }
```

加壳扫描会读取 `.cs` 源码，生成 `功能清单.json`，并写入 `配置.json` 的
`feature_info`。客户端查看器显示中文名和说明；授权代号和签名不变。
手动别名优先；源码名是默认值，没有手动别名时使用，没有源码元数据才用常见代号预设或代号美化兜底。

## 协议要点

- 身份码：`LCR1.<base64url(canonical_json)>`；
- 授权码：`LC1.<zlib(claims)>.<zlib(keys)>.<ed25519_sig>`；
- 签名原文：`b"LC1\0" + canonical(claims) + b"\0" + canonical(keys)`；
- 功能密钥：X25519 ECDH + HKDF-SHA256（info `LC1-wrap` + 临时公钥 + 设备公钥）+ AES-GCM（AAD = claims）；
- 产品声明：`PCS1.<body>.<sig>`，签名对象是 body 字符串；
- 机器匹配：`cmp` 至少命中 1 个主标识，且命中总数 ≥ 3；
- 功能模块：`LCA1 | 名称长度 | 名称 | nonce | AES-GCM`，
  AES key = `SHA256("LC1-feature" + 功能密钥)`，AAD = 功能名。

## 已知限制

- 只支持 Windows + WinForms 通用壳；
- 主程序和功能 DLL 都加密；程序密钥写在启动器里，只能防直接运行/拷贝文件，
  不是强反破解；
- WPF 暂不支持；
- single-file / NativeAOT / 裁剪不支持；
- 未授权模块被点击时，应用可能收到 `FileNotFoundException`，建议在源码里配合 SDK 做友好提示；
- 代码签名、混淆暂未做。
