# @@NAME@@ 开发文档（C# WinForms / 一机一码加壳）

> 本文档由「一机一码授权工具」的「生成 C# 测试代码」自动生成。
>
> 目标读者有两个：
>
> 1. **人**：照着文档就能继续开发、调试、加壳、发证；
> 2. **AI Agent**：能快速找到文件、契约、命令和禁止事项，不需要猜。
>
> 建议先读第 0、3、4、6、12 节，再动手改代码。

---

## 0. AI Agent 快速契约

这一节是机器可校验的硬约束。修改代码前先确认这些值。

| 项目 | 规则（C# 格式化字符串，不是固定文件名） | 本示例程序中的实际值 |
|---|---|---|
| 主工程 | `$"{项目名}/{项目名}.csproj"` | `@@NAME@@/@@NAME@@.csproj` |
| 主程序集名 | `$"{产品名}"` | `@@NAME@@` |
| 主工程输出类型 | `WinExe`（固定值，WinForms 程序） | `WinExe` |
| 主工程目标框架 | `net10.0-windows`（固定值） | `net10.0-windows` |
| 功能工程 | `$"Feature.{功能类前缀}/Feature.{功能类前缀}.csproj"` | @@FEATURE_PROJECTS@@ |
| 功能程序集名 | `$"Feature.{功能类前缀}"` | @@FEATURE_ASSEMBLIES@@ |
| 功能代号 | `$"{程序集名[8..].ToLowerInvariant()}"` | @@FEATURE_CODES@@ |
| 功能类声明 | `$"public sealed class {功能类前缀}Feature"` | @@FEATURE_CLASSES@@ |
| 功能入口（本示例） | `public string Run()`（固定接口） | 每个功能类都有 |
| 功能类构造函数 | `$"public {功能类前缀}Feature()"`（可省略，默认公共无参） | 默认公共无参 |
| 功能工程引用 | `$"..\{功能工程目录}\{功能工程目录}.csproj"` | 见主 `.csproj` |
| 主工程是否引用 `License.Core` | **禁止** | 不引用 |
| 是否直接读 `license.dat` | **禁止** | 启动器负责 |
| 是否把私钥写进程序 | **禁止** | 私钥只在厂家工具 |

> 表中的 `$"{...}"` 是 **C# 插值字符串形式的规则模板**，不是要原样抄写的固定文件名。
>
> `功能类前缀` = 功能代号的首字母大写形式。例如功能代号 `report` 对应的功能类前缀是 `Report`；
> 功能类名是 `功能类前缀 + Feature`，即 `ReportFeature`。
>
> 换一个项目时，把 `{项目名}`、`{产品名}`、`{功能类前缀}` 换成自己的值即可。
>
> 例如本示例的项目名是 `@@NAME@@`，所以第一行的规则展开为：
> `@@NAME@@/@@NAME@@.csproj`；
> 功能 `report` 的功能类前缀是 `Report`，功能工程规则展开为：
> `Feature.Report/Feature.Report.csproj`。

### 0.1 机器可直接执行的检查

```powershell
# 1. 主程序集名是否等于产品名
Select-String -Path "@@NAME@@/@@NAME@@.csproj" -Pattern "<AssemblyName>"

# 2. 功能程序集名是否都是 Feature.*
Get-ChildItem "Feature.*\Feature.*.csproj" |
  Select-String -Pattern "<AssemblyName>"

# 3. 主工程是否错误引用了 License.Core
Select-String -Path "@@NAME@@/@@NAME@@.csproj" -Pattern "License.Core"

# 4. 未加壳时能否构建和运行
dotnet build "@@NAME@@/@@NAME@@.csproj" -c Debug
dotnet run --project "@@NAME@@/@@NAME@@.csproj"
```

### 0.2 本示例固定事实

- 免费功能：@@FREE_LIST@@
- 收费功能：@@PAID_LIST@@
- 收费功能数量：@@FEATURE_COUNT@@ 个
- 功能代号发布后不能改名、不能复用；老授权里记录的是代号。
- 产品名、主程序集名、授权产品名三者必须一致；发布后不要改。

---

## 1. 目录结构

### 1.1 源码目录（开发时）

```text
@@NAME@@/
  @@NAME@@/
    @@NAME@@.csproj      主工程；WinExe；AssemblyName = @@NAME@@
    Program.cs           进程入口；启动 MainForm
    MainForm.cs          业务主窗体；免费按钮 + 收费按钮 + 日志
Free<名称>.cs        单个免费功能，单独文件，编译进主程序
lib/UI.cs            免费/收费功能共用的界面渲染
@@FEATURE_TREE@@
  说明.txt               生成时给开发者看的简短步骤
  开发文档.md            本文档
```

### 1.2 加壳后的交付目录

```text
@@NAME@@_dist/
  启动器.exe              单文件启动器，内含授权校验/解密运行时
  授权查看.cmd            打开授权状态查看器（调用 启动器.exe --view）
  @@NAME@@.dll            主程序集（LCA1 加密，不能直接运行）
  @@NAME@@.deps.json      主程序依赖清单（运行时需要）
  @@NAME@@.runtimeconfig.json
  配置.json               产品标识、产品声明、主程序名、功能 DLL 映射、功能清单
  功能清单.json           客户看到的显示名和说明（加壳时从源码生成）
  dll/
    Feature.<功能类前缀>.dll.bin  每个收费功能的加密 DLL
  授权/
    license.dat          DPAPI 机器绑定授权文件（客户机器上生成）
```

### 1.3 每个文件的职责

| 文件 | 作用 | 谁生成/谁维护 |
|---|---|---|
| `@@NAME@@/@@NAME@@.csproj` | 定义主程序集、目标框架、WinForms、功能工程引用 | 开发者维护 |
| `@@NAME@@/Program.cs` | 进程入口；初始化 WinForms；创建主窗体 | 开发者维护 |
| `@@NAME@@/MainForm.cs` | 所有免费/收费按钮和业务界面 | 开发者主要改这里 |
| `@@NAME@@/Free<名称>.cs` | 单个免费功能，单独文件，编译进主程序 | 开发者 |
| `@@NAME@@/lib/UI.cs` | 免费/收费功能共用的界面渲染 | 开发者 |
| `@@NAME@@/ShellApi.cs` | 通过反射访问启动器的授权状态接口 | 生成器生成，可参考/复制 |
| `Feature.<功能类前缀>/Feature.<功能类前缀>.csproj` | 定义一个功能程序集，`AssemblyName = Feature.<功能类前缀>` | 开发者维护 |
| `<功能类前缀>Feature.cs` | 功能实现类；示例只有一个 `Run()` | 开发者维护 |
| `说明.txt` | 生成器写的上手说明 | 生成器生成，可改 |
| `开发文档.md` | 本文档 | 生成器生成；新增功能后建议重新生成 |
| `配置.json` | 运行时加密文件映射 | 加壳工具生成，**不要手改** |
| `功能清单.json` | 客户看到的显示名、说明、分组 | 加壳工具从源码生成 |
| `启动器.exe` | 验授权、解密主程序、按需解密功能 DLL | 加壳工具生成 |
| `授权查看.cmd` | 查看授权、复制身份码、粘贴新授权码 | 加壳工具生成 |
| `license.dat` | 客户机器上的授权状态 | 客户激活时生成 |

---

## 1.1 目录规范

### 1.1.1 推荐结构

```text
我的软件/
  MyApp.sln
  MyApp/
    MyApp.csproj
    Program.cs
    MainForm.cs
    Free<名称>.cs        免费功能，单独文件
    UI/
      UI.cs              自己写的共享界面代码
    Services/
      ...
    assets/              图片、图标
    data/                JSON、配置等
  Feature.Report/        收费功能项目
    Feature.Report.csproj
    ReportFeature.cs
```

### 1.1.2 不推荐放源码的目录

| 目录 | 常规用途 | 是否放业务源码 |
|---|---|---|
| `bin/` | 编译输出、DLL、可执行文件 | 不推荐 |
| `obj/` | 编译中间文件 | 不推荐 |
| `build/` | 构建产物 | 不推荐 |
| `dist/` | 打包产物 | 不推荐 |

### 1.1.3 `src/`、`lib/`、`UI/` 的区别

- `src/`：整个解决方案的源码根目录，常见于多项目仓库；
- `lib/`：在 .NET 中更常用于第三方 DLL 或外部依赖，不是放自己 `.cs` 源码的首选；
- `UI/`：项目内部的界面代码目录，适合放 `UI.cs`、`MainForm.cs` 等；
- 自己写的共享 UI 更推荐 `MyApp/UI/UI.cs`。

> 本示例生成器把共享 UI 放在 `lib/UI.cs`，**仅用于演示“依赖文件是否会随项目编译并打包”**，不是必须遵循的目录规范。正式项目建议放到 `UI/UI.cs` 或 `Services/` 等项目内目录。

---

## 2. 四个角色和边界

| 角色 | 位置 | 职责 | 不负责什么 |
|---|---|---|---|
| 主业务程序 | `@@NAME@@/` | 窗口、按钮、业务逻辑 | 不验签、不读授权文件、不拿私钥 |
| 收费功能 DLL | `Feature.<功能类前缀>/` | 真正的收费业务；一个程序集一个功能 | 不检查授权；不读 `license.dat` |
| 启动器 | 绿色包里的 `启动器.exe` | 验授权、机器绑定、解密主程序、按需解密功能 DLL | 不画业务界面 |
| 加壳工具 | 厂家的 Python 工具 | 扫描项目、加密 DLL、生成启动器/配置 | 不参与客户业务 |

### 2.1 为什么 C# 没有 Python 的 `context.py`

Python 示例使用：

```python
context.configure(feature_runner)
run_feature("export")
```

因为 Python 的功能模块是运行时按代号解密的，需要壳注入一个运行器。

C# 示例不需要 `context`，因为：

1. 主工程在编译时通过 `ProjectReference` 直接引用 `Feature.Report` 等程序集；
2. 选中的 `Feature.*.dll` 被移除，只保留 `dll/Feature.*.dll.bin`；未选中的 `Feature.*.dll` 会作为明文依赖保留在 dist 中，构建日志会提示；
3. 启动器用 `AssemblyLoadContext.Default.Resolving` 拦截 CLR 的加载请求；
4. CLR 第一次真正需要 `Feature.Report` 时，启动器才解密对应 `.bin` 并加载。

所以业务代码仍然可以写：

```csharp
new Feature.Report.ReportFeature().Run()
```

但运行时是否成功，由启动器和授权决定。**不要在业务代码里自己解密 DLL 或检查授权。**

---

## 3. 启动与功能加载流程

### 3.1 未加壳开发时

```text
dotnet run --project @@NAME@@/@@NAME@@.csproj
  → Program.Main()
  → ApplicationConfiguration.Initialize()
  → Application.Run(new MainForm())
  → 所有 Feature.*.dll 都在输出目录，按钮全部可用
```

这个阶段没有任何授权检查，适合开发界面和功能。

### 3.2 加壳后运行时

```text
客户双击 启动器.exe
  → 读 配置.json
  → 用内置公钥验 PCS1 产品声明
  → 用 DPAPI 读 授权/license.dat
  → 校验产品、机器绑定、到期时间
  → 未激活：激活窗口 / 免费体验
  → 解密主程序 @@NAME@@.dll
  → 从内存加载主程序集
  → 调用主程序入口，显示 MainForm
  → 客户点收费按钮
  → CLR 请求 Feature.Report
  → 启动器 Resolving 拦截
  → 解密 dll/Feature.Report.dll.bin
  → 加载 Feature.Report 程序集
  → new ReportFeature().Run()
```

### 3.3 未授权时会发生什么

- 免费按钮：直接调用 `Free<名称>.Run(this)`，由共享 `UI.ShowFree` 显示，不加载功能 DLL，不需要授权；
- 收费按钮：CLR 请求 `Feature.Report`；
- 启动器发现这个功能没有授权；
- 解析返回 `null`，CLR 抛 `FileNotFoundException` / `FileLoadException`；
- `RunPaid` 捕获异常，把原因写进日志；
- 程序不崩溃，客户看到“模块加载失败”。

因此，`RunPaid` 的 `try/catch` 不是为了掩盖错误，而是**授权失败时的业务兜底**。

### 3.4 主程序不能直接运行

加壳后的 `@@NAME@@.dll` 是 LCA1 加密文件，执行：

```powershell
dotnet @@NAME@@.dll
```

会报 `BadImageFormatException`，这是预期的。必须通过 `启动器.exe` 启动。

---

## 4. 文件逐个说明

## 4.1 `@@NAME@@/@@NAME@@.csproj`

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>WinExe</OutputType>
    <TargetFramework>net10.0-windows</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <UseWindowsForms>true</UseWindowsForms>
    <AssemblyName>@@NAME@@</AssemblyName>
    <RootNamespace>@@NAMESPACE@@</RootNamespace>
  </PropertyGroup>
  <ItemGroup>
@@FEATURE_REFS@@
  </ItemGroup>
</Project>
```

属性解释：

| 属性 | 值 | 为什么 |
|---|---|---|
| `Sdk` | `Microsoft.NET.Sdk` | 使用 .NET SDK 构建 |
| `OutputType` | `WinExe` | Windows 程序，不弹控制台 |
| `TargetFramework` | `net10.0-windows` | WinForms 需要 Windows 目标；与启动器一致 |
| `ImplicitUsings` | `enable` | 自动引入 `System`、`System.Windows.Forms` 等常用命名空间 |
| `Nullable` | `enable` | 可空引用检查，减少空引用错误 |
| `UseWindowsForms` | `true` | 启用 WinForms 设计器和运行时 |
| `AssemblyName` | `@@NAME@@` | **必须等于产品名称**；启动器按这个找主 DLL |
| `RootNamespace` | `@@NAMESPACE@@` | 主工程默认命名空间；`Program`/`MainForm` 在该命名空间 |
| `ProjectReference` | 每个 `Feature.*` | 让主工程编译时引用功能类；加壳后由启动器按需加载 |

> `AssemblyName` 不能随便改。产品名、主程序集名、发证产品名三者不一致，启动器会找不到主程序或校验产品失败。

## 4.2 `@@NAME@@/Program.cs`

```csharp
namespace @@NAMESPACE@@;

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        ApplicationConfiguration.Initialize();
        Application.Run(new MainForm());
    }
}
```

| 成员 | 类型/签名 | 作用 | 注意 |
|---|---|---|---|
| `Program` | `internal static class` | 进程入口容器 | 不需要实例化 |
| `Main` | `private static void Main()` | 程序入口 | `[STAThread]` 必须有 |
| `[STAThread]` | Attribute | 单线程单元 | WinForms、剪贴板、拖放需要 |
| `ApplicationConfiguration.Initialize()` | SDK 生成方法 | 设置高 DPI、视觉样式、文本渲染 | 只能在创建第一个窗口前调用 |
| `Application.Run(new MainForm())` | Form | 启动消息循环并显示主窗体 | 主窗体关闭后进程退出 |

> 这是普通 WinForms 入口。加壳后启动器不会直接执行这个 `Main`，而是先解密主程序集，再从内存调用入口；但主程序集内部的启动方式仍然是 WinForms 标准流程。

## 4.3 `@@NAME@@/MainForm.cs`

### 4.3.1 类与字段

```csharp
internal sealed class MainForm : Form
{
    private readonly TextBox _log;
    ...
}
```

| 成员 | 类型 | 作用 | 为什么 |
|---|---|---|---|
| `MainForm` | `sealed class` | 主窗体 | 示例不允许继承，边界清晰 |
| `: Form` | 基类 | WinForms 窗口 | 提供 `Text/Controls/ClientSize` 等 |
| `_log` | `TextBox` | 运行日志 | 付费模块加载失败时给客户可见反馈 |
| `readonly` | 修饰符 | 构造后不换引用 | 避免控件被替换 |

### 4.3.2 构造函数

```csharp
public MainForm()
{
    Text = "@@NAME@@（C# 加壳示例）";
    StartPosition = FormStartPosition.CenterScreen;
    ClientSize = new Size(720, 440);
    Font = new Font("Microsoft YaHei UI", 9F);

    var root = new TableLayoutPanel
    {
        Dock = DockStyle.Fill,
        Padding = new Padding(24),
        ColumnCount = 1,
        RowCount = 6
    };
    ...
}
```

| 属性/对象 | 作用 | 说明 |
|---|---|---|
| `Text` | 窗口标题 | 显示在标题栏 |
| `StartPosition` | 启动位置 | `CenterScreen` 居中 |
| `ClientSize` | 客户区大小 | 不含标题栏 |
| `Font` | 默认字体 | 子控件通常继承 |
| `TableLayoutPanel` | 表格布局 | 统一管理行高 |
| `Dock = Fill` | 填满父容器 | 随窗口缩放 |
| `Padding` | 内边距 | 四周留白 |
| `ColumnCount = 1` | 一列 | 所有控件垂直排列 |
| `RowCount = 6` | 六行 | 标题、副标题、免费按钮、收费按钮、日志、页脚 |
| `RowStyles` | 行样式 | 前 4 行 AutoSize，日志行 Percent 100，页脚 AutoSize |

> `RowCount` 必须与实际 `Controls` 数量匹配。少一行会导致最后一个控件被挤掉或日志框被压扁；这是 WinForms 常见问题。

### 4.3.3 控件树

```text
MainForm
  └─ TableLayoutPanel root
       ├─ Label 标题
       ├─ Label 副标题
       ├─ FlowLayoutPanel freeBox
       │    └─ 免费 Button ...
       ├─ FlowLayoutPanel paidBox
       │    └─ 收费 Button ...
       ├─ TextBox _log
       └─ Label 页脚
```

| 控件/属性 | 作用 |
|---|---|
| `Label.Text` | 标题/副标题/页脚文字 |
| `Label.AutoSize` | 按内容自动宽高 |
| `Label.ForeColor` | 文字颜色 |
| `Label.Margin` | 外边距 |
| `FlowLayoutPanel` | 按钮从左到右排列 |
| `FlowDirection.LeftToRight` | 水平排列 |
| `Button.Text` | 按钮文字 |
| `Button.AutoSize` | 按文字调整大小 |
| `Button.Click` | 点击事件 |
| `TextBox.Multiline` | 多行日志 |
| `TextBox.ReadOnly` | 客户不能编辑日志 |
| `TextBox.ScrollBars.Vertical` | 日志过长时纵向滚动 |
| `TextBox.AppendText` | 追加一行日志并自动滚动 |

### 4.3.4 免费按钮

生成器生成类似：

```csharp
var free主界面 = new Button { Text = "主界面", AutoSize = true };
free主界面.Click += (_, _) => Free主界面.Run(this);
freeBox.Controls.Add(free主界面);
```

- `var` 变量名来自按钮文字，中文变量名合法，但正式项目建议英文；
- `_` 是 lambda 的未使用参数：`(sender, EventArgs)`；
- `Free<名称>.Run(this)` 调用共享 `UI.ShowFree` 显示免费功能；不加载任何功能 DLL，所以**免费功能不需要授权**。

### 4.3.5 收费按钮

生成器生成类似：

```csharp
var reportButton = new Button { Text = "报表", AutoSize = true };
reportButton.Click += (_, _) =>
    RunPaid("报表", "report", () => new Feature.Report.ReportFeature().Run());
paidBox.Controls.Add(reportButton);
```

| 部分 | 作用 |
|---|---|
| `new Feature.Report.ReportFeature()` | 创建功能类实例；触发 CLR 加载程序集 |
| `.Run()` | 调用功能入口；示例返回字符串 |
| `() => ...` | `Func<string>` 延迟执行；按钮点击时才加载 DLL |
| `RunPaid(label, code, action)` | 授权检查、功能窗口、剩余时间和异常兜底 |

> 不要在构造函数里提前 `new Feature.Report.ReportFeature()`。那会在主窗体显示前就触发 DLL 加载，未授权时可能直接导致程序启动失败。**必须延迟到按钮点击。**

### 4.3.6 免费功能与共享 UI

免费功能单独放在 `Free<名称>.cs`，通过共享 `UI` 显示：

```csharp
internal static class Free主界面
{
    public static void Run(IWin32Window owner)
    {
        UI.ShowFree(owner, "@@NAME@@", "主界面：免费功能执行成功");
    }
}
```

主窗体按钮调用：

```csharp
free主界面.Click += (_, _) => Free主界面.Run(this);
```

- 免费功能不涉及功能 DLL、不涉及授权和加密；
- 免费功能和收费功能共用 `@@NAME@@/lib/UI.cs` 的界面渲染；
- 加壳时 `lib/UI.cs` 会随主程序一起编译和加密。

### 4.3.7 `RunPaid(string label, string code, Func<string> action)`

点击收费按钮时调用。主窗体只做转发，实际授权检查、功能窗口、剩余时间和回拨警告都在共享 UI 里：

```csharp
private void RunPaid(string label, string code, Func<string> action)
{
    UI.ShowPaid(this, label, code, action,
        text => _log.AppendText(text));
}
```

`UI.ShowPaid` 位于 `@@NAME@@/lib/UI.cs`，会：

- 调用 `LicenseShellApi.IsActivated(code)`；
- 延迟执行功能 DLL；
- 打开可调整大小的功能窗口；
- 每秒刷新剩余时间；
- 显示 `ClockWarning()` 回拨警告；
- 到期或回拨封禁后自动关闭窗口。

| 参数 | 类型 | 作用 |
|---|---|---|
| `label` | `string` | 中文功能名，用于窗口标题和日志 |
| `code` | `string` | 功能代号，用于查询该功能的授权剩余时间 |
| `action` | `Func<string>` | 延迟调用功能 DLL，返回运行结果 |

### 4.3.8 授权状态 / 剩余时间接口

启动器提供 `LicenseLauncher.ShellApi`；生成器会在主工程里放一份 `ShellApi.cs`，业务代码直接调用。

#### 函数签名

| 接口 | 返回类型 | 返回值示例 | 中文含义 |
|---|---|---|---|
| `LicenseShellApi.IsActivated(feature = null)` | `bool` | `true` / `false` | 整份授权当前有效，或指定功能当前仍可用 |
| `LicenseShellApi.RemainingSeconds(feature = null)` | `int` | `604800`、`0` | 剩余秒数；`0` 表示到期/未激活/功能未开通 |
| `LicenseShellApi.RemainingText(feature = null)` | `string` | `"剩余 7 天"`、`"授权已到期"` | 可直接显示在界面上的中文剩余时间 |
| `LicenseShellApi.StatusMessage()` | `string` | `"尚未激活"`、`"正式授权，剩余 7 天"` | 普通授权状态说明，不含回拨警告 |
| `LicenseShellApi.ClockWarning()` | `string` | `""`、`"检测到第 1 次异常回拨；..."` | 只返回异常回拨警告；正常时为空字符串 |
| `LicenseShellApi.RollbackStrikes()` | `int` | `0`、`1`、`2`、`3` | 累计异常回拨次数；第三次会触发封禁 |
| `LicenseShellApi.IsRevoked()` | `bool` | `true` / `false` | 是否已因第三次异常回拨被封禁 |
| `LicenseShellApi.IsViewerAvailable()` | `bool` | `true` / `false` | 当前是否通过启动器运行，能否打开授权窗口 |
| `LicenseShellApi.ShowLicenseStatus(IntPtr owner)` | `bool` | `true` / `false` | 在 owner 窗口内打开授权查看/续期窗口；返回本次是否激活成功 |

`feature` 不传时表示**整份授权**；传入功能代号时表示**该功能**。

#### 在业务程序里打开授权窗口

不用再单独双击 `授权查看.cmd`。主窗体里加一个按钮：

```csharp
private void OpenLicense()
{
    if (!LicenseShellApi.IsViewerAvailable())
    {
        _log.AppendText("请通过启动器运行后再打开授权窗口。\n");
        return;
    }

    var changed = LicenseShellApi.ShowLicenseStatus(Handle);
    _log.AppendText(changed ? "授权已更新。\n" : "授权状态未变更。\n");
    if (changed)
        RefreshLicenseUi();
}
```

生成的 C# 示例程序已经在主窗体放了「授权状态 / 续期」按钮，调用方式就是上面这段。

说明：

- `owner` 传主窗体句柄 `Handle`；
- 窗口以模态方式打开，客户关闭后主程序继续；
- 返回 `true` 表示本次激活/续期成功，业务层应刷新自己的状态标签/按钮；
- 窗口内部仍然使用同一套验签、设备绑定和激活逻辑；
- 不支持在没有通过启动器运行的情况下打开。

#### 返回值说明

```csharp
// true：整份授权有效且 report 仍可用
// false：未激活、授权到期、功能未开通，或没有通过启动器运行
bool ok = LicenseShellApi.IsActivated("report");

// 604800 = 还剩 7 天
// 0 = 已到期、未激活或功能未开通
int seconds = LicenseShellApi.RemainingSeconds("report");

// 适合直接放到 Label 上
string text = LicenseShellApi.RemainingText("report");
// "剩余 7 天" / "授权已到期" / "未通过启动器运行"

// 完整状态说明，适合日志或工具提示
string status = LicenseShellApi.StatusMessage();
// "尚未激活"
// "正式授权，剩余 7 天"
// "试用授权，剩余 7 天"
// "授权已过期"
// "授权与当前机器不匹配"
```

#### 回拨状态专用接口

回拨警告与普通授权状态分开，不再把“正式授权，剩余 N 天”混进警告文字：

```csharp
string warning = LicenseShellApi.ClockWarning();
// 只返回异常回拨警告；正常时为空字符串
if (!string.IsNullOrEmpty(warning))
{
    warningLabel.Text = warning;
    warningLabel.Visible = true;
}

// 累计异常回拨次数：0 / 1 / 2 / 3
int strikes = LicenseShellApi.RollbackStrikes();

// 第三次异常回拨后为 true，收费功能停用，免费功能保留
if (LicenseShellApi.IsRevoked())
{
    paidButton.Enabled = false;
}
```

| 接口 | 说明 |
|---|---|
| `ClockWarning()` | 只返回回拨警告；正常时为空字符串 |
| `RollbackStrikes()` | 累计异常回拨次数 |
| `IsRevoked()` | 第三次异常回拨后为 `true` |

#### 典型用法

```csharp
// 指定收费功能当前是否可用
if (!LicenseShellApi.IsActivated("report"))
{
    MessageBox.Show("该功能未授权或已到期。");
    return;
}

// 剩余时间文字和颜色
statusLabel.Text = LicenseShellApi.RemainingText("report");
statusLabel.ForeColor = LicenseShellApi.RemainingSeconds("report") <= 0
    ? Color.Red
    : Color.Green;
```

每次调用都会重新校验授权，不使用启动时的缓存。示例功能窗口用 `System.Windows.Forms.Timer` 每秒刷新；`IsActivated` 返回 `false` 或剩余秒数为 0 时立即关闭窗口。

> `ShellApi.cs` 通过反射调用启动器中的 `LicenseLauncher.ShellApi`，所以主程序不需要额外引用启动器程序集。
> 如果主程序没有通过启动器运行，所有接口会安全返回 `false`、`0` 或 `"未通过启动器运行"`。
> `ShowLicenseStatus` 在业务进程内以模态窗口打开，不再启动第二个查看器进程。

### 4.3.9 功能名称写在功能源码里

功能类上写：

```csharp
using System.ComponentModel;

[DisplayName("导出 Excel")]
[Description("把当前账本导出为 .xlsx")]
public sealed class ExportFeature
{
    ...
}
```

加壳扫描时从 `.cs` 源码读取：

```text
DisplayName / DisplayNameAttribute
Description / DescriptionAttribute
```

然后自动生成 `功能清单.json`，客户端查看器显示：

```text
导出 Excel
把当前账本导出为 .xlsx
```

- 不用再维护单独的别名 JSON；
- 源码里没有写名称的老功能，按旧别名、常见代号预设、代号美化兜底；
- 源码元数据优先于旧别名，改了代码里的名字，下次加壳就会更新；
- 只有编译后的 DLL、没有 `.cs` 源码时，读取不到源码元数据，会走兜底；
- 显示名只影响界面，不影响授权代号、签名和授权匹配。

## 4.4 `Feature.<功能类前缀>/Feature.<功能类前缀>.csproj`

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0-windows</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <AssemblyName>Feature.<功能类前缀></AssemblyName>
    <RootNamespace>Feature.<功能类前缀></RootNamespace>
  </PropertyGroup>
</Project>
```

| 属性 | 值 | 为什么 |
|---|---|---|
| `TargetFramework` | `net10.0-windows` | 与主程序一致；功能可引用 WinForms |
| `AssemblyName` | `Feature.<功能类前缀>` | 加壳工具按 `Feature.*.dll` 识别功能 |
| `RootNamespace` | `Feature.<功能类前缀>` | 类命名空间；主程序用 `Feature.Report.ReportFeature` 调用 |
| 不含 `OutputType` | 默认 Library | 功能是 DLL，不是独立 exe |

> 功能工程不要设置 `OutputType=WinExe`，也不要把 `AssemblyName` 改成业务名。`Feature.` 前缀是加壳工具的识别契约。

## 4.5 `Feature.<功能类前缀>/<功能类前缀>Feature.cs`

```csharp
namespace Feature.Report;

public sealed class ReportFeature
{
    public string Run() => "报表示例模块已运行";
}
```

| 成员 | 签名 | 作用 |
|---|---|---|
| `namespace` | `Feature.<功能类前缀>` | 与 `RootNamespace` 一致 |
| `<功能类前缀>Feature` | `public sealed class` | 功能类；主程序直接引用 |
| 构造函数 | 公共无参（可省略） | 主程序 `new ...()` 需要 |
| `Run()` | `public string Run()` | 示例入口；返回给 `RunPaid` 显示的字符串 |

### 真实功能可以怎样写

示例的 `Run()` 只返回字符串。真实功能可以：

```csharp
public string Run()
{
    // 打开报表窗口、导出文件、访问数据库...
    return "报表已生成";
}
```

也可以增加多个公开方法，但主程序必须显式调用它们：

```csharp
public sealed class ReportFeature
{
    public string BuildMonthlyReport(int year, int month) { ... }
}
```

加壳工具不关心方法名，只加密程序集；**主程序和功能之间的 API 由你自己约定**。

### 功能类的约束

1. `public`：主程序在另一个程序集，`internal` 不可见；
2. 公共无参构造函数：示例用 `new ReportFeature()`；
3. 不要把功能类写成 `static`，除非主程序按静态方式调用；
4. 不要在功能类里读授权文件、调启动器；
5. 功能类不应依赖当前工作目录，使用 `AppContext.BaseDirectory` 或明确路径；
6. 功能 DLL 的第三方依赖要随主程序发布；加壳工具只加密 `Feature.*.dll` 本身。

---

## 5. 对象、属性和方法参考

本节只列本示例实际使用的成员；WinForms 继承来的其他公共属性未全部展开。

### 5.1 `Program`

| 成员 | 类型 | 说明 |
|---|---|---|
| `Main` | `static void` | 入口 |
| `[STAThread]` | Attribute | COM 单线程单元，WinForms 必需 |
| `ApplicationConfiguration.Initialize` | static method | SDK 生成的初始化 |
| `Application.Run` | static method | 启动消息循环 |

### 5.2 `MainForm`

| 成员 | 类型 | 说明 |
|---|---|---|
| `_log` | `TextBox` | 日志输出控件 |
| `MainForm()` | 构造函数 | 创建控件树 |
| `UI.ShowPaid(...)` | `void` | 授权检查、功能窗口、剩余时间和回拨警告 |
| `UI.ShowFree(...)` | `void` | 免费功能提示窗口 |
| `RunPaid(string, string, Func<string>)` | `void` | 收费功能窗口/到期自动关闭 |
| `Text` | `string` | 窗口标题（继承 `Form`） |
| `StartPosition` | `FormStartPosition` | 启动位置 |
| `ClientSize` | `Size` | 客户区尺寸 |
| `Font` | `Font` | 默认字体 |
| `Controls` | `ControlCollection` | 子控件集合 |

### 5.3 布局/控件对象

| 对象/属性 | 值/类型 | 作用 |
|---|---|---|
| `TableLayoutPanel` | 控件 | 行列布局 |
| `RowStyles` | 集合 | 每行高度策略 |
| `RowStyle(SizeType.AutoSize)` | 行样式 | 按内容高度 |
| `RowStyle(SizeType.Percent, 100F)` | 行样式 | 占满剩余高度（日志行） |
| `ColumnCount` | `int` | 列数 |
| `RowCount` | `int` | 行数 |
| `DockStyle.Fill` | 枚举 | 填满父容器 |
| `Padding` | `Padding` | 内边距 |
| `FlowLayoutPanel` | 控件 | 按钮流式布局 |
| `FlowDirection.LeftToRight` | 枚举 | 从左到右 |
| `Button` | 控件 | 可点击按钮 |
| `Button.Text` | `string` | 按钮文字 |
| `Button.AutoSize` | `bool` | 自动大小 |
| `Button.Click` | `event` | 点击事件 |
| `Label` | 控件 | 只读文字 |
| `Label.AutoSize` | `bool` | 自动大小 |
| `Label.ForeColor` | `Color` | 文字颜色 |
| `Label.Margin` | `Padding` | 外边距 |
| `TextBox` | 控件 | 文本/日志 |
| `TextBox.Multiline` | `bool` | 多行 |
| `TextBox.ReadOnly` | `bool` | 只读 |
| `TextBox.ScrollBars` | 枚举 | 滚动条 |
| `TextBox.Text` | `string` | 文本 |
| `TextBox.AppendText(string)` | 方法 | 追加文本 |
| `Control.Controls.Add` | 方法 | 添加子控件 |

### 5.4 功能类

| 成员 | 说明 |
|---|---|
| `public sealed class <功能类前缀>Feature` | 功能实现类 |
| `public string Run()` | 示例入口，返回显示文本 |
| 公共无参构造函数 | 主程序 `new` 所需 |

---

## 6. 功能清单

### 6.1 免费功能

| 按钮 | 实现位置 | 是否加载 DLL | 是否需要授权 |
|---|---|---|---|
@@FREE_TABLE@@

免费功能分别放在 `Free<名称>.cs`，由 `MainForm` 调用；不涉及功能 DLL、不涉及授权。

### 6.2 收费功能

| 按钮 | 代号 | 程序集 | 源文件 | 类 |
|---|---|---|---|---|
@@FEATURE_TABLE@@

> `core` 是启动器的免费基础功能，不是 C# 功能工程，不要创建 `Feature.Core`，也不要把它当成收费功能。

### 6.3 功能加载路径

| 代号 | 加壳后路径 | 运行时类型 |
|---|---|---|
@@FEATURE_PATHS@@

---

## 7. 新增一个收费功能

以新增代号 `invoice`（发票）为例。

### 7.1 新建功能工程

目录：

```text
Feature.Invoice/
  Feature.Invoice.csproj
  InvoiceFeature.cs
```

`Feature.Invoice.csproj`：

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0-windows</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <AssemblyName>Feature.Invoice</AssemblyName>
    <RootNamespace>Feature.Invoice</RootNamespace>
  </PropertyGroup>
</Project>
```

`InvoiceFeature.cs`：

```csharp
namespace Feature.Invoice;

public sealed class InvoiceFeature
{
    public string Run() => "发票模块已运行";
}
```

### 7.2 主工程添加引用

在 `@@NAME@@/@@NAME@@.csproj` 的 `ItemGroup` 加：

```xml
<ProjectReference Include="..\Feature.Invoice\Feature.Invoice.csproj" />
```

### 7.3 主窗体加按钮

```csharp
var invoiceButton = new Button { Text = "发票", AutoSize = true };
invoiceButton.Click += (_, _) =>
    RunPaid("发票", "invoice", () => new Feature.Invoice.InvoiceFeature().Run());
paidBox.Controls.Add(invoiceButton);
```

放到 `paidBox`，不要放 `freeBox`。

### 7.4 本地测试

```powershell
dotnet build "@@NAME@@/@@NAME@@.csproj"
dotnet run --project "@@NAME@@/@@NAME@@.csproj"
```

未加壳时按钮应直接显示功能结果。

### 7.5 加壳扫描

1. 「设置」→「给 C# 加壳」；
2. 选 `@@NAME@@/@@NAME@@.csproj`；
3. 「扫描 C# 项目」；
4. 列表应出现 `invoice -> Feature.Invoice.dll`；
5. 选中它；
6. 开始加壳。

### 7.6 发证

- 产品选择 `@@NAME@@`；
- 勾选 `invoice`；
- 签发；
- 客户激活后按钮才会加载成功。

### 7.7 改名规则

发布后不要：

- 把 `Feature.Invoice` 改名成 `Feature.Billing`；
- 把代号 `invoice` 改成别的；
- 把 `InvoiceFeature` 改名后忘了改主程序引用。

老授权记录的是 `invoice` 和程序集契约；改名会导致老授权失效或串功能。

---

## 8. 测试方法

### 8.1 测试矩阵

| 场景 | 操作 | 预期 |
|---|---|---|
| 未加壳构建 | `dotnet build` | 0 错误 |
| 未加壳运行 | `dotnet run` | 主窗体出现，所有按钮可用 |
| 加壳后免费模式 | 启动器 → 不激活，只体验免费功能 | 免费按钮写日志；收费按钮显示加载失败 |
| 只授权部分功能 | 发证只勾部分代号 | 对应按钮可用，其他按钮失败 |
| 全部授权 | 勾全部功能 | 所有收费按钮可用 |
| 功能到期 | 授权 1 天，隔天启动 | 临期/到期提示；收费按钮失败 |
| 授权查看器 | 双击 `授权查看.cmd` | 看到功能、剩余天数、到期日 |
| 业务内授权窗口 | 主窗体点「授权状态 / 续期」 | 当前 WinForms 程序内弹出，不另开查看器 |
| 功能名称 | 加壳扫描 | 自动读取 `[DisplayName]`，查看器显示中文名和说明 |
| 新增功能 | 建工程、加引用、加按钮、扫描、发证 | 新按钮按预期工作 |

### 8.2 手动测试免费/收费

1. 未激活启动，选择“不激活，只体验免费功能”；
2. 点免费按钮 → 日志出现“免费功能：...”；
3. 点收费按钮 → 日志出现“模块加载失败...”，程序不崩溃；
4. 用授权码激活；
5. 再点收费按钮 → 日志出现功能返回文本。

### 8.3 测试新增功能

1. 未加壳运行，确认按钮出现且功能正常；
2. 扫描，确认 `Feature.<功能类前缀>.dll` 被识别；
3. 加壳；
4. 未授权启动，确认按钮失败；
5. 发证勾选该代号，激活，确认成功；
6. 再点未勾选的其他功能，确认仍失败。

### 8.4 测试启动/解密

- 直接 `dotnet @@NAME@@.dll` 应报 `BadImageFormatException`，说明主程序已加密；
- 启动器正常启动，说明解密/加载成功；
- 删除 `dll/Feature.Report.dll.bin` 后点报表按钮，应显示加载失败，而不是整个程序崩溃；
- 未授权时不要期待 DLL 被解密到磁盘；启动器只在内存中解密。

---

## 9. 加壳、发证和交付

### 9.1 加壳

1. 打开「一机一码授权工具」；
2. 「⑥ 设置」→「给 C# 加壳」；
3. 「① C# 加壳」；
4. 主程序选 `@@NAME@@/@@NAME@@.csproj`；
5. 产品名称自动识别为主程序集名（只读，不用手填）；
6. 私钥：第一次点「生成新密钥」，之后选择已有私钥；
7. 输出目录默认在项目上一级：`@@NAME@@_dist`；
8. 「扫描 C# 项目」；
9. 选中要收费的 `Feature.*.dll`；
10. 「开始加壳」。

### 9.2 发证

1. 运行 `启动器.exe`；
2. 复制身份码；
3. 工具「② 发证」选产品 `@@NAME@@`；
4. 勾选功能并填天数（0 = 永久）；
5. 签发；
6. 客户粘贴授权码激活。

### 9.3 交付内容

只交付整个 `@@NAME@@_dist` 目录，不要交付：

- 私钥；
- Python 工具；
- 产品登记数据库；
- 原始 `Feature.*.dll` 中未选中的收费代码（当前会作为明文依赖保留，构建日志会提示；不想发布就移出项目）；
- 源码。

### 9.3.1 会打包和不会打包的目录/文件

C# 的 dist 来自 `dotnet publish`，不是直接复制项目目录。

#### 会进入 dist

| 路径/文件 | 说明 |
|---|---|
| 主程序 DLL | 加密成同名文件，由启动器解密 |
| 主工程引用的所有项目 DLL | 包括未选中的 `Feature.*.dll` |
| NuGet 依赖、运行时依赖、原生库 | `dotnet publish` 的输出 |
| `CopyToOutputDirectory` / `Content` 标记的文件 | 图片、JSON、配置、资源等 |
| 未选中的 `Feature.*.dll` / `.pdb` | 作为明文依赖保留，构建日志会提示 |
| `Free<名称>.cs` 和 `lib/UI.cs` | 编译进主程序 DLL，随主程序加密 |
| 选中的 `Feature.*.dll` | 加密成 `dll/*.dll.bin`，原 DLL/PDB 删除 |
| 启动器、授权查看、配置 | 加壳工具生成 |

#### 不会进入 dist

| 路径/文件 | 原因 |
|---|---|
| `.cs` 源代码 | 编译后才发布 |
| `.csproj`、`.sln` | 项目/解决方案文件，不发布 |
| `bin/`、`obj/` 项目源码目录 | 不直接复制；只使用 publish 输出 |
| 没有 `CopyToOutputDirectory` / `Content` 的文件 | 默认不进入 publish 输出 |
| 私钥、厂家工具、发证数据库 | 禁止交付 |
| 选中的 `Feature.*.dll` 原文件和 PDB | 已加密成 `dll/*.bin` |
| 未选中的 `Feature.*.dll` 中的收费代码 | **会作为明文依赖保留**；不应发布就移出项目 |

> 如果某个文件要进入 C# dist，必须在 `.csproj` 中设置 `CopyToOutputDirectory`（例如 `PreserveNewest`）或作为 `Content`；放到 `bin/` 里不会自动打包。

### 9.4 客户续期/加买

1. 客户在主程序里点「授权状态 / 续期」，或双击 `授权查看.cmd`；
2. 复制身份码；
3. 厂家重新签发；
4. 客户粘贴新授权码并激活；
5. 返回主程序后按 `ShowLicenseStatus` 返回值刷新，无需重启。

---

## 10. 常见错误与排查

| 现象 | 原因 | 解决 |
|---|---|---|
| 扫描不到 `Feature.*.dll` | 功能工程 `AssemblyName` 不以 `Feature.` 开头，或主工程没引用 | 改 AssemblyName；确认 `ProjectReference` |
| 主程序找不到 `@@NAME@@.dll` | 主工程 `AssemblyName` 与产品名不一致 | 三个名字统一 |
| 按钮点击没反应 | 日志行被布局压扁；或异常被吞 | 检查 `RowCount`/`RowStyles`；看日志 |
| 收费按钮报“模块加载失败” | 未授权、功能没勾选、DLL 未加密进包 | 发证勾选；重新扫描加壳 |
| `FileNotFoundException: Feature.X` | 未授权或 `dll/Feature.X.dll.bin` 不存在 | 检查配置和授权 |
| `BadImageFormatException` | 直接运行了加密的主 DLL | 用 `启动器.exe` |
| 启动报产品不一致 | 配置/产品声明/产品名不一致 | 重新加壳，不要手改 `配置.json` |
| 功能类 `internal` 编译不过 | 主程序跨程序集访问不到 | 改 `public` |
| 功能类没有无参构造 | 主程序 `new` 失败 | 加公共无参构造或去掉有参构造 |
| 加壳后整个程序起不来 | 主程序引用了未选中的 Feature | 扫描时选中所有需要的功能 DLL |
| 授权即将到期提示不出现 | 功能不在 7 天内到期，或已过期 | 正常；过期功能不提醒 |
| 未授权功能在开发时能点 | 未加壳时所有 DLL 都在 | 这是开发态，正常 |

### 10.1 日志在哪

- 主窗体底部 `_log`：运行时错误的第一现场；
- 启动器同目录 `启动器错误.log`：启动器自身异常；
- 加壳工具日志：扫描/加密/构建错误。

### 10.2 排查顺序

1. 未加壳 `dotnet build` 是否通过；
2. 未加壳按钮是否工作；
3. 扫描是否识别 `Feature.*`；
4. 输出 `dll/` 是否有对应 `.bin`；
5. 发证是否勾选该代号；
6. 授权查看器是否显示该功能已开通；
7. 看 `_log` / `启动器错误.log`。

---

## 11. 设计原因与安全边界

### 11.1 为什么主程序和功能 DLL 分开

- 功能可以单独授权、单独续期、单独定价；
- 收费逻辑不在主程序里，逆向主程序看不到收费实现；
- 加壳工具只加密 `Feature.*.dll`，不改变业务 API；
- 主程序可以延迟加载功能，未授权时不影响免费功能。

### 11.2 为什么功能 DLL 要按需加载

如果主窗体构造时就把所有功能 `new` 一遍，未授权时某个 DLL 加载失败会导致整个窗口创建失败。示例用 `Func<string>` 把创建推迟到点击事件，保证免费功能永远可用。

### 11.3 安全边界

- 加密是**静态保护**：磁盘上的 DLL 是 LCA1 加密；
- 运行后程序集在内存中是明文的，专业逆向仍可 dump；
- 不是不可破解的强保护；
- 真正的强保护需要服务器授权、代码混淆、反调试等，成本更高；
- 不要向客户承诺“绝对安全”。

---

## 12. AI Agent 操作手册

### 12.1 修改前必须读

1. 主工程 `AssemblyName` 必须等于产品名；
2. 功能工程 `AssemblyName` 必须是 `Feature.<功能类前缀>`；
3. 主工程必须引用功能工程；
4. 功能类必须 `public`、公共无参构造；
5. 不要在业务代码引用 `License.Core`；
6. 不要改加壳后的 `配置.json`、`启动器.exe`、`dll/*.bin`。

### 12.2 新增功能的标准操作

```text
1. 创建 Feature.<功能类前缀>/ 目录
2. 创建 Feature.<功能类前缀>.csproj
   AssemblyName = Feature.<功能类前缀>
   RootNamespace = Feature.<功能类前缀>
3. 创建 <功能类前缀>Feature.cs
   namespace Feature.<功能类前缀>;
   public sealed class <功能类前缀>Feature { public string Run() => "..."; }
4. 主工程 csproj 加 ProjectReference
5. MainForm 的 paidBox 加按钮，RunPaid("名称", "代号", () => new <功能类前缀>Feature().Run())
6. dotnet build 主工程
7. 未加壳运行，确认按钮工作
8. 加壳工具扫描，确认 Feature.<功能类前缀>.dll 出现
9. 选中并加壳
10. 发证时勾选代号（程序集后缀小写）
11. 激活测试
```

### 12.3 不应修改的文件

| 文件 | 原因 |
|---|---|
| `启动器.exe` | 已编译的通用壳 |
| `配置.json` | 由加壳工具生成，手改会校验失败 |
| `dll/*.dll.bin` | 加密数据，改了无法解密 |
| `授权/license.dat` | 客户机器授权状态 |
| `模块/csharp/License.*` | 工具运行时；业务程序不应改 |

### 12.4 验收命令

```powershell
dotnet build "@@NAME@@/@@NAME@@.csproj" -c Release
dotnet run --project "@@NAME@@/@@NAME@@.csproj"
```

加壳后手动验收：

- 启动器能打开；
- 免费按钮有日志；
- 未授权收费按钮只写错误日志，不崩溃；
- 授权后对应按钮成功；
- `授权查看.cmd` 能看到功能；
- `授权查看.cmd` 和主程序内的授权窗口显示 `[DisplayName]` 中文名和说明；
- `dll/` 有对应 `.bin`；
- 直接 `dotnet @@NAME@@.dll` 报 BadImageFormat。

### 12.5 机器可读契约摘要

```text
MAIN_PROJECT=@@NAME@@/@@NAME@@.csproj
MAIN_ASSEMBLY=@@NAME@@
MAIN_OUTPUT=WinExe
TARGET=net10.0-windows
FEATURE_PROJECT_PATTERN=Feature.<功能类前缀>/Feature.<功能类前缀>.csproj
FEATURE_ASSEMBLY_PATTERN=Feature.<功能类前缀>
FEATURE_CODE=lowercase(<功能类前缀>)
FEATURE_CLASS=<功能类前缀>Feature
FEATURE_ENTRY=public string Run()
FEATURE_CTOR=public parameterless
MAIN_FEATURE_REFS=required
LICENSE_CORE_REF=forbidden
PACKED_MAIN=@@NAME@@.dll (encrypted)
PACKED_FEATURES=dll/Feature.<功能类前缀>.dll.bin
LAUNCHER=启动器.exe
VIEWER=授权查看.cmd
VIEWER_IN_APP=LicenseShellApi.ShowLicenseStatus(owner)
FEATURE_META=[DisplayName] / [Description]
FEATURE_CATALOG=功能清单.json
```

---

## 13. 验收清单

- [ ] `dotnet build "@@NAME@@/@@NAME@@.csproj"` 通过；
- [ ] 未加壳运行，所有按钮可用；
- [ ] 扫描能看到所有 `Feature.*.dll`；
- [ ] 加壳输出目录结构正确；
- [ ] 加壳后主 DLL 不能直接 `dotnet` 运行；
- [ ] 免费模式免费按钮可用；
- [ ] 未授权收费按钮只写日志、不闪退；
- [ ] 发证勾选后对应按钮可用；
- [ ] 未勾选功能仍然失败；
- [ ] 授权查看器显示功能和天数；
- [ ] 主程序「授权状态 / 续期」能打开内置窗口；
- [ ] 续期后主程序内的授权状态能刷新；
- [ ] `dll/` 里没有明文 `Feature.*.dll`；
- [ ] 没有把私钥/授权码写进源码或交付目录。
