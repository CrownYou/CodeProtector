# -*- coding: utf-8 -*-
"""生成一个可给 C# 加壳页使用的 WinForms 示例工程。"""
import os

from runtime_paths import resource_dir

DEFAULT_NAME = "CSharpDemo"
PRESETS = [
    {
        "name": "CSharpDemo",
        "free": ["主界面", "运行日志"],
        "paid": [
            ("report", "报表"),
            ("export", "导出"),
            ("backup", "备份"),
            ("chart", "图表"),
            ("multi", "多账本"),
        ],
    },
    {
        "name": "WinFormDemo",
        "free": ["登录", "主窗口"],
        "paid": [
            ("users", "用户管理"),
            ("permissions", "权限设置"),
            ("oplog", "操作日志"),
            ("import", "数据导入"),
            ("settings", "系统设置"),
        ],
    },
    {
        "name": "上位机Demo",
        "free": ["设备连接", "实时监视"],
        "paid": [
            ("trend", "实时曲线"),
            ("alarm", "报警记录"),
            ("recipe", "配方管理"),
            ("history", "历史数据"),
            ("export", "报表导出"),
        ],
    },
]
# 兼容旧代码：这两个名字只代表第一个样板。
FREE_LIBRARY = PRESETS[0]["free"]
PAID_LIBRARY = PRESETS[0]["paid"]

FEATURE_CSPROJ = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0-windows</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <AssemblyName>Feature.%(pascal)s</AssemblyName>
    <RootNamespace>Feature.%(pascal)s</RootNamespace>
  </PropertyGroup>
</Project>
"""

FEATURE_SOURCE = """using System.ComponentModel;

namespace Feature.%(pascal)s;

[DisplayName("%(label)s")]
[Description("运行「%(label)s」示例功能")]
public sealed class %(pascal)sFeature
{
    public string Name => "%(label)s";
    public string Code => "%(code)s";
    public string Run() => "运行成功";
}
"""

SHELL_API_SOURCE = """using System.Reflection;

namespace %(namespace)s;

/// <summary>
/// 业务程序访问启动器授权状态的桥接层。
/// 启动器在主程序启动前注册 LicenseLauncher.ShellApi；
/// 这里用反射调用，主程序不需要额外引用启动器程序集。
/// </summary>
internal static class LicenseShellApi
{
    private static Type? FindType()
    {
        var type = Type.GetType("LicenseLauncher.ShellApi, License.Launcher");
        if (type is not null) return type;
        foreach (var assembly in AppDomain.CurrentDomain.GetAssemblies())
        {
            type = assembly.GetType("LicenseLauncher.ShellApi");
            if (type is not null) return type;
        }
        return null;
    }

    private static object? Invoke(string name, params object?[] args)
    {
        var type = FindType();
        var method = type?.GetMethod(name, BindingFlags.Public | BindingFlags.Static);
        return method?.Invoke(null, args);
    }

    public static bool IsActivated(string? feature = null)
        => Invoke("IsActivated", feature) is true;

    public static int RemainingSeconds(string? feature = null)
        => Invoke("RemainingSeconds", feature) is int seconds ? seconds : 0;

    public static string RemainingText(string? feature = null)
        => Invoke("RemainingText", feature) as string ?? "未通过启动器运行";

    public static string StatusMessage()
        => Invoke("StatusMessage") as string ?? "未通过启动器运行";

    public static string ClockWarning()
        => Invoke("ClockWarning") as string ?? "";

    public static int RollbackStrikes()
        => Invoke("RollbackStrikes") is int strikes ? strikes : 0;

    public static bool IsRevoked()
        => Invoke("IsRevoked") is true;

    public static bool IsViewerAvailable()
        => Invoke("IsViewerAvailable") is true;

    /// <summary>在业务主窗口里打开授权查看/续期窗口。</summary>
    public static bool ShowLicenseStatus(IntPtr owner)
        => Invoke("ShowLicenseStatus", owner) is true;
}
"""

PROGRAM = """namespace %(namespace)s;

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        ApplicationConfiguration.Initialize();
        Application.Run(new MainForm());
    }
}
"""

MAIN_CSPROJ = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>WinExe</OutputType>
    <TargetFramework>net10.0-windows</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <UseWindowsForms>true</UseWindowsForms>
    <AssemblyName>%(name)s</AssemblyName>
    <RootNamespace>%(namespace)s</RootNamespace>
  </PropertyGroup>
  <ItemGroup>
%(references)s
  </ItemGroup>
</Project>
"""

FREE_CLASS = """using System.Windows.Forms;

namespace %(namespace)s;

internal static class Free%(pascal)s
{
    public static void Run(IWin32Window owner)
    {
        UI.ShowFree(owner, "%(title)s", "%(label)s：免费功能执行成功");
    }
}
"""

MAIN_FORM_HEAD = """using System.Drawing;
using System.Windows.Forms;

namespace %(namespace)s;

internal sealed class MainForm : Form
{
    private readonly TextBox _log;

    public MainForm()
    {
        Text = "%(name)s（C# 加壳示例）";
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(720, 440);
        Font = new Font("Microsoft YaHei UI", 9F);

        var root = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            Padding = new Padding(24),
            ColumnCount = 1,
            RowCount = 7
        };
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 100F));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        Controls.Add(root);

        root.Controls.Add(new Label
        {
            Text = "%(name)s",
            AutoSize = true,
            Font = new Font("Microsoft YaHei UI", 16F, FontStyle.Bold),
            Margin = new Padding(0, 0, 0, 4)
        });
        root.Controls.Add(new Label
        {
            Text = "主程序 + 功能 DLL；用「C# 加壳」加密后交付。",
            AutoSize = true,
            ForeColor = Color.DimGray,
            Margin = new Padding(0, 0, 0, 16)
        });

        var freeBox = new FlowLayoutPanel
        {
            AutoSize = true,
            Dock = DockStyle.Fill,
            FlowDirection = FlowDirection.LeftToRight
        };
%(free_buttons)s
        root.Controls.Add(freeBox);

        var paidBox = new FlowLayoutPanel
        {
            AutoSize = true,
            Dock = DockStyle.Fill,
            FlowDirection = FlowDirection.LeftToRight
        };
%(paid_buttons)s
        root.Controls.Add(paidBox);

        _log = new TextBox
        {
            Dock = DockStyle.Fill,
            Multiline = true,
            ReadOnly = true,
            ScrollBars = ScrollBars.Vertical,
            Font = new Font("Consolas", 9F),
            Text = "提示：未授权模块在启动器里不会被解密。"
        };

        var licenseBox = new FlowLayoutPanel
        {
            AutoSize = true,
            Dock = DockStyle.Fill,
            FlowDirection = FlowDirection.RightToLeft
        };
        var licenseButton = new Button
        {
            Text = "授权状态 / 续期",
            Width = 130,
            Height = 30
        };
        licenseButton.Click += (_, _) =>
        {
            if (!LicenseShellApi.IsViewerAvailable())
            {
                _log.AppendText("请通过启动器运行后再打开授权窗口。\\n");
                return;
            }
            var changed = LicenseShellApi.ShowLicenseStatus(Handle);
            _log.AppendText(changed ? "授权已更新。\\n" : "授权状态未变更。\\n");
        };
        licenseBox.Controls.Add(licenseButton);
        root.Controls.Add(licenseBox);

        root.Controls.Add(_log);

        root.Controls.Add(new Label
        {
            Text = "%(name)s / 示例程序",
            AutoSize = true,
            ForeColor = Color.Gray
        });
    }
"""

UI_SOURCE = """using System.Drawing;
using System.Windows.Forms;

namespace %(namespace)s;

internal static class UI
{
    public static void ShowFree(IWin32Window owner, string title, string message)
    {
        MessageBox.Show(owner, message, title,
            MessageBoxButtons.OK, MessageBoxIcon.Information);
    }

    public static void ShowPaid(IWin32Window owner, string label, string code,
                                Func<string> action, Action<string> log)
    {
        if (!LicenseShellApi.IsActivated(code))
        {
            log(label + "：未授权或授权已到期" + Environment.NewLine);
            MessageBox.Show(owner, "该功能未授权，或授权已经到期。", label,
                MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }

        string output;
        try
        {
            output = action();
        }
        catch (Exception error)
        {
            log(label + "模块加载失败：" + error.Message + Environment.NewLine);
            return;
        }

        var form = new Form
        {
            Text = label + " - 已激活",
            StartPosition = FormStartPosition.CenterParent,
            ClientSize = new Size(620, 320),
            MinimumSize = new Size(480, 240),
            FormBorderStyle = FormBorderStyle.Sizable,
            MaximizeBox = true,
            MinimizeBox = true,
            Font = new Font("Microsoft YaHei UI", 9F)
        };
        var layout = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            Padding = new Padding(18),
            ColumnCount = 1,
            RowCount = 4
        };
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100F));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        var title = new Label
        {
            Text = label,
            AutoSize = true,
            Font = new Font("Microsoft YaHei UI", 14F, FontStyle.Bold)
        };
        var body = new Label
        {
            Text = output,
            AutoSize = true,
            ForeColor = Color.DimGray,
            Margin = new Padding(0, 10, 0, 10)
        };
        var status = new Label
        {
            Text = LicenseShellApi.RemainingText(code),
            AutoSize = true,
            ForeColor = Color.Green,
            Font = new Font("Microsoft YaHei UI", 10F, FontStyle.Bold)
        };
        var warning = new Label
        {
            Text = "",
            AutoSize = true,
            ForeColor = Color.DarkRed,
            MaximumSize = new Size(560, 0),
            Margin = new Padding(0, 4, 0, 0)
        };
        layout.Controls.Add(title, 0, 0);
        layout.Controls.Add(body, 0, 1);
        layout.Controls.Add(status, 0, 2);
        layout.Controls.Add(warning, 0, 3);
        form.Controls.Add(layout);

        var timer = new System.Windows.Forms.Timer { Interval = 1000 };
        timer.Tick += (_, _) =>
        {
            if (form.IsDisposed || !form.Visible) return;
            if (!LicenseShellApi.IsActivated(code))
            {
                timer.Stop();
                form.Close();
                return;
            }
            var seconds = LicenseShellApi.RemainingSeconds(code);
            if (seconds <= 0)
            {
                timer.Stop();
                form.Close();
                return;
            }
            status.Text = LicenseShellApi.RemainingText(code);
            warning.Text = LicenseShellApi.ClockWarning();
        };
        form.Shown += (_, _) => { timer.Start(); };
        form.FormClosed += (_, _) => { timer.Stop(); timer.Dispose(); };
        log("打开功能：" + label + "，剩余：" +
            LicenseShellApi.RemainingText(code) + Environment.NewLine);
        form.Show(owner);
    }
}
"""

MAIN_FORM_TAIL = """
    private void RunPaid(string label, string code, Func<string> action)
    {
        UI.ShowPaid(this, label, code, action,
            text => _log.AppendText(text));
    }
}
"""

README = """%(name)s 是 C# 加壳示例。

免费功能：%(free)s
收费功能：%(paid)s

加壳步骤：
1. 打开一机一码授权工具，切到「设置」→「给 C# 加壳」；
2. 第一个页签「C# 加壳」，选本目录的 %(name)s/%(name)s.csproj；
3. 产品名称填 %(name)s，生成/选择私钥；
4. 扫描 C# 项目，选中 Feature.* 功能 DLL；
5. 开始加壳，输出绿色包；
6. 运行 启动器.exe 复制身份码，回「发证」签发，粘回激活。

功能类上写 [DisplayName("中文名")] 和 [Description("一句话说明")]，
加壳时会自动生成 功能清单.json，客户查看器就显示中文名和说明，
不用再维护额外的别名表。

业务程序接口（由启动器提供，生成到 ShellApi.cs）：
  LicenseShellApi.IsActivated("report")
  LicenseShellApi.RemainingSeconds("report")
  LicenseShellApi.RemainingText("report")
  LicenseShellApi.StatusMessage()
  LicenseShellApi.ClockWarning()       // 只返回回拨警告
  LicenseShellApi.RollbackStrikes()    // 累计异常回拨次数
  LicenseShellApi.IsRevoked()          // 第三次异常后为 true
  LicenseShellApi.IsViewerAvailable()  // 是否通过启动器运行
  LicenseShellApi.ShowLicenseStatus(Handle) // 在业务主窗口里打开授权状态/续期窗口

主窗体里的「授权状态 / 续期」按钮已经演示了怎么调用；不需要再单独打开授权查看器。
"""

DOC_FILE = os.path.join(resource_dir(), "模块", "csharp_sample_doc.md")


def document(name=DEFAULT_NAME, free_count=2, paid_count=3):
    """生成完整的 C# 开发文档，供人和 AI Agent 阅读。"""
    data = plan(name, free_count, paid_count)
    name = data["name"]
    namespace = _safe_namespace(name)
    paid = data["paid"]
    free = data["free"]
    pascal = [(code, label, _pascal(code)) for code, label in paid]
    tree = []
    rows = []
    paths = []
    refs = []
    for code, label, cls in pascal:
        assembly = "Feature." + cls
        tree.append("  %s/\n    %s.csproj\n    %sFeature.cs"
                    % (assembly, assembly, cls))
        rows.append("| %s | `%s` | `%s` | `%s/%sFeature.cs` | `%s.%sFeature` |"
                    % (label, code, assembly, assembly, cls, assembly, cls))
        paths.append("| `%s` | `dll/%s.dll.bin` | `%s.%sFeature` |"
                     % (code, assembly, assembly, cls))
        refs.append('    <ProjectReference Include="..\\%s\\%s.csproj" />'
                    % (assembly, assembly))
    free_rows = ["| %s | `%s/Free%s.cs` | 否 | 否 |"
                 % (label, name, _pascal(label))
                 for _code, label in free]
    replacements = {
        "NAME": name,
        "NAMESPACE": namespace,
        "FREE_LIST": "、".join(label for _code, label in free),
        "PAID_LIST": "、".join("%s(%s)" % (label, code) for code, label in paid),
        "FEATURE_COUNT": str(len(paid)),
        "FEATURE_PROJECTS": "、".join("Feature." + cls for _c, _l, cls in pascal),
        "FEATURE_ASSEMBLIES": "、".join("Feature." + cls for _c, _l, cls in pascal),
        "FEATURE_CODES": "、".join(code for code, _l, _c in pascal),
        "FEATURE_CLASSES": "、".join(cls + "Feature" for _c, _l, cls in pascal),
        "FEATURE_TREE": "\n".join(tree),
        "FEATURE_REFS": "\n".join(refs),
        "FREE_TABLE": "\n".join(free_rows),
        "FEATURE_TABLE": "\n".join(rows),
        "FEATURE_PATHS": "\n".join(paths),
    }
    with open(DOC_FILE, "r", encoding="utf-8") as handle:
        doc = handle.read()
    for key, value in replacements.items():
        doc = doc.replace("@@%s@@" % key, value)
    return doc


def names():
    return [preset["name"] for preset in PRESETS]


def _pascal(code):
    return "".join(part.capitalize() for part in code.split("_"))


def _safe_namespace(name):
    cleaned = "".join(ch if ch.isalnum() else "_" for ch in name)
    if not cleaned or cleaned[0].isdigit():
        cleaned = "Demo" + cleaned
    return cleaned


def plan(name, free_count=2, paid_count=3):
    name = (name or DEFAULT_NAME).strip()
    preset = next((item for item in PRESETS if item["name"] == name),
                  PRESETS[0])
    free_count = max(1, min(len(preset["free"]), free_count))
    paid_count = max(1, min(len(preset["paid"]), paid_count))
    free = [(None, label) for label in preset["free"][:free_count]]
    paid = preset["paid"][:paid_count]
    files = [name + "/" + name + ".csproj", name + "/Program.cs",
             name + "/MainForm.cs", name + "/ShellApi.cs",
             name + "/lib/UI.cs"]
    for _code, label in free:
        files.append(name + "/Free%s.cs" % _pascal(label))
    for code, label in paid:
        pascal = _pascal(code)
        files.append("Feature.%s/Feature.%s.csproj" % (pascal, pascal))
        files.append("Feature.%s/%sFeature.cs" % (pascal, pascal))
    files.append("说明.txt")
    return {"name": name, "free": free, "paid": paid, "files": files}


def generate(parent, name=DEFAULT_NAME, free_count=2, paid_count=3,
             overwrite=False, with_doc=True):
    data = plan(name, free_count, paid_count)
    name = data["name"]
    namespace = _safe_namespace(name)
    root = os.path.join(parent, name)
    if os.path.isdir(root) and os.listdir(root) and not overwrite:
        raise FileExistsError("目录已经有内容：%s" % root)
    main_dir = os.path.join(root, name)
    os.makedirs(main_dir, exist_ok=True)

    references = "\n".join(
        '    <ProjectReference Include="..\\Feature.%s\\Feature.%s.csproj" />'
        % (_pascal(code), _pascal(code)) for code, _label in data["paid"])
    with open(os.path.join(main_dir, name + ".csproj"), "w", encoding="utf-8") as handle:
        handle.write(MAIN_CSPROJ % {"name": name, "namespace": namespace,
                                    "references": references})
    with open(os.path.join(main_dir, "Program.cs"), "w", encoding="utf-8") as handle:
        handle.write(PROGRAM % {"namespace": namespace})
    with open(os.path.join(main_dir, "ShellApi.cs"), "w", encoding="utf-8") as handle:
        handle.write(SHELL_API_SOURCE % {"namespace": namespace})

    free_buttons = []
    for _code, label in data["free"]:
        free_buttons.append(
            '        var free%s = new Button { Text = "%s", AutoSize = true };\n'
            '        free%s.Click += (_, _) => Free%s.Run(this);\n'
            '        freeBox.Controls.Add(free%s);\n'
            % (_pascal(label), label, _pascal(label), _pascal(label),
               _pascal(label)))
    paid_buttons = []
    for code, label in data["paid"]:
        pascal = _pascal(code)
        paid_buttons.append(
            '        var %sButton = new Button { Text = "%s", AutoSize = true };\n'
            '        %sButton.Click += (_, _) => RunPaid("%s", "%s", () => new Feature.%s.%sFeature().Run());\n'
            '        paidBox.Controls.Add(%sButton);\n'
            % (code, label, code, label, code, pascal, pascal, code))
    main_form = (MAIN_FORM_HEAD % {
        "name": name, "namespace": namespace,
        "free_buttons": "".join(free_buttons),
        "paid_buttons": "".join(paid_buttons),
    }) + MAIN_FORM_TAIL
    with open(os.path.join(main_dir, "MainForm.cs"), "w", encoding="utf-8") as handle:
        handle.write(main_form)

    lib_dir = os.path.join(main_dir, "lib")
    os.makedirs(lib_dir, exist_ok=True)
    with open(os.path.join(lib_dir, "UI.cs"), "w", encoding="utf-8") as handle:
        handle.write(UI_SOURCE % {"namespace": namespace})

    for _code, label in data["free"]:
        pascal = _pascal(label)
        with open(os.path.join(main_dir, "Free%s.cs" % pascal), "w",
                  encoding="utf-8") as handle:
            handle.write(FREE_CLASS % {"namespace": namespace,
                                       "pascal": pascal, "title": name,
                                       "label": label})

    for code, label in data["paid"]:
        pascal = _pascal(code)
        folder = os.path.join(root, "Feature." + pascal)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "Feature.%s.csproj" % pascal), "w",
                  encoding="utf-8") as handle:
            handle.write(FEATURE_CSPROJ % {"pascal": pascal})
        with open(os.path.join(folder, "%sFeature.cs" % pascal), "w",
                  encoding="utf-8") as handle:
            handle.write(FEATURE_SOURCE % {"pascal": pascal, "label": label,
                                           "name": name, "code": code})

    with open(os.path.join(root, "说明.txt"), "w", encoding="utf-8") as handle:
        handle.write(README % {
            "name": name,
            "free": "、".join(label for _code, label in data["free"]),
            "paid": "、".join("%s(%s)" % (label, code) for code, label in data["paid"]),
        })
    if with_doc:
        with open(os.path.join(root, "开发文档.md"), "w", encoding="utf-8") as handle:
            handle.write(document(name, free_count, paid_count))
    return root
