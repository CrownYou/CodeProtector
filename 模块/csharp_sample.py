# -*- coding: utf-8 -*-
"""生成一个可给 C# 加壳页使用的 WinForms 示例工程。"""
import os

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

FEATURE_SOURCE = """namespace Feature.%(pascal)s;

public sealed class %(pascal)sFeature
{
    public string Name => "%(label)s";
    public string Code => "%(code)s";
    public string Run() => $"{Name}模块已运行（%(name)s）";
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
            RowCount = 6
        };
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
        root.Controls.Add(_log);

        root.Controls.Add(new Label
        {
            Text = "%(name)s / 示例程序",
            AutoSize = true,
            ForeColor = Color.Gray
        });
    }
"""

MAIN_FORM_TAIL = """
    private void RunFree(string label)
    {
        _log.AppendText("免费功能：" + label + Environment.NewLine);
    }

    private void RunPaid(string label, Func<string> action)
    {
        try
        {
            _log.AppendText("调用" + label + "模块..." + Environment.NewLine);
            _log.AppendText(action() + Environment.NewLine);
        }
        catch (Exception error)
        {
            _log.AppendText(label + "模块加载失败：" + error.Message + Environment.NewLine);
        }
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
"""

DOC_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "csharp_sample_doc.md")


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
    free_rows = ["| %s | `MainForm.freeBox` / `RunFree` | 否 | 否 |" % label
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
             name + "/MainForm.cs"]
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

    free_buttons = []
    for _code, label in data["free"]:
        free_buttons.append(
            '        var free%s = new Button { Text = "%s", AutoSize = true };\n'
            '        free%s.Click += (_, _) => RunFree("%s");\n'
            '        freeBox.Controls.Add(free%s);\n'
            % (_pascal(label), label, _pascal(label), label, _pascal(label)))
    paid_buttons = []
    for code, label in data["paid"]:
        pascal = _pascal(code)
        paid_buttons.append(
            '        var %sButton = new Button { Text = "%s", AutoSize = true };\n'
            '        %sButton.Click += (_, _) => RunPaid("%s", () => new Feature.%s.%sFeature().Run());\n'
            '        paidBox.Controls.Add(%sButton);\n'
            % (code, label, code, label, pascal, pascal, code))
    main_form = (MAIN_FORM_HEAD % {
        "name": name, "namespace": namespace,
        "free_buttons": "".join(free_buttons),
        "paid_buttons": "".join(paid_buttons),
    }) + MAIN_FORM_TAIL
    with open(os.path.join(main_dir, "MainForm.cs"), "w", encoding="utf-8") as handle:
        handle.write(main_form)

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
