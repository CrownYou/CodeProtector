using System.Diagnostics;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.Loader;
using System.Text;
using LicenseCore;
using LicenseCore.WinForms;

namespace LicenseLauncher;

internal static class Program
{
    [STAThread]
    private static int Main(string[] args)
    {
        // 与业务程序保持同一 DPI 模式（不感知），由系统统一缩放，避免布局错位
        Application.SetHighDpiMode(HighDpiMode.DpiUnaware);
        if (args.Any(arg => string.Equals(arg, "--view",
                StringComparison.OrdinalIgnoreCase)))
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try
            {
                return RunViewer();
            }
            catch (Exception error)
            {
                Log("授权查看器失败：" + error);
                MessageBox.Show(error.Message, "授权查看器",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
        }

        if (args.Any(arg => string.Equals(arg, "--expiry",
                StringComparison.OrdinalIgnoreCase)))
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try
            {
                return RunExpiryReminder();
            }
            catch (Exception error)
            {
                Log("到期提醒失败：" + error);
                return 1;
            }
        }

        if (args.Any(arg => string.Equals(arg, "--activate",
                StringComparison.OrdinalIgnoreCase)))
        {
            // Activation runs in a child process, so the main program is still
            // the first code in this process to call ApplicationConfiguration.Initialize().
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try
            {
                return RunActivation();
            }
            catch (Exception error)
            {
                Log("激活窗口失败：" + error);
                MessageBox.Show(error.Message, "激活失败",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
        }

        try
        {
            return Run();
        }
        catch (Exception error)
        {
            Log("启动失败：" + error);
            MessageBox.Show(error.Message, "启动失败",
                MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    private static (LauncherConfig Config, LicenseClient Client, string Title, string Contact) Prepare()
    {
        if (string.IsNullOrWhiteSpace(ProductKey.Pem) ||
            string.IsNullOrWhiteSpace(ProductKey.ProgramKey))
            throw new LicenseException("启动器没有写入产品公钥/程序密钥，请重新加壳。");

        var baseDir = AppContext.BaseDirectory;
        var configPath = Path.Combine(baseDir, "配置.json");
        if (!File.Exists(configPath))
            throw new FileNotFoundException("找不到 配置.json", configPath);
        var config = LauncherConfig.Load(configPath);
        if (string.IsNullOrWhiteSpace(config.product) ||
            string.IsNullOrWhiteSpace(config.certificate) ||
            string.IsNullOrWhiteSpace(config.main))
            throw new InvalidDataException("配置.json 缺少 product / certificate / main");

        var statement = ProductStatement.Verify(config.certificate, ProductKey.Pem);
        var statementProduct = statement.TryGetProperty("prod", out var prod)
            ? prod.GetString() ?? "" : "";
        if (statementProduct != config.product)
            throw new LicenseException("配置.json 的产品和产品声明不一致");
        var title = statement.TryGetProperty("title", out var titleElement)
            ? titleElement.GetString() ?? config.product : config.product;

        var client = new LicenseClient(config.product, ProductKey.Pem, baseDir);
        client.Initialize();
        return (config, client, title, config.contact ?? "");
    }
    private static int RunViewer()
    {
        var (config, client, title, contact) = Prepare();
        Application.Run(new LicenseStatusForm(client, title, config.modules.Keys,
            contact, config.feature_info));
        return 0;
    }

    private static int RunExpiryReminder()
    {
        var (config, client, title, contact) = Prepare();
        if (!client.Status.Valid || client.Current is null) return 0;
        var items = LicenseFacts.Upcoming(client.Current, 7, client.EffectiveNow);
        if (items.Count == 0) return 0;
        MessageBox.Show(LicenseFacts.DescribeUpcoming(items),
            "授权即将到期", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        return 0;
    }

    private static int RunActivation()
    {
        var (config, client, title, contact) = Prepare();
        if (client.Status.Valid) return 0;
        using var activation = new ActivationForm(client, title, contact);
        var result = activation.ShowDialog();
        if (result == DialogResult.OK) return 0;
        if (result == DialogResult.No) return 10;   // free mode
        return 2;
    }

    private static int ActivateInChildProcess()
    {
        var executable = Environment.ProcessPath;
        if (string.IsNullOrEmpty(executable)) return -1;
        var start = new ProcessStartInfo(executable)
        {
            UseShellExecute = false,
            WorkingDirectory = AppContext.BaseDirectory
        };
        start.ArgumentList.Add("--activate");
        using var process = Process.Start(start);
        if (process is null) return -1;
        process.WaitForExit();
        return process.ExitCode;
    }

    private static void ShowExpiryInChildProcess()
    {
        var executable = Environment.ProcessPath;
        if (string.IsNullOrEmpty(executable)) return;
        var start = new ProcessStartInfo(executable)
        {
            UseShellExecute = false,
            WorkingDirectory = AppContext.BaseDirectory
        };
        start.ArgumentList.Add("--expiry");
        using var process = Process.Start(start);
        process?.WaitForExit();
    }

    private static int Run()
    {
        var baseDir = AppContext.BaseDirectory;
        var (config, client, title, contact) = Prepare();
        ShellApi.Attach(client, title, config.modules.Keys, contact,
            config.feature_info);
        var justActivated = false;
        if (!client.Status.Valid)
        {
            // 激活窗口必须运行在子进程里，否则主程序稍后调用
            // ApplicationConfiguration.Initialize() 会报“已经创建过窗口”。
            var activation = ActivateInChildProcess();
            if (activation == 2) return 2;
            if (activation != 0 && activation != 10) return 3;
            if (activation == 0)
            {
                justActivated = true;
                client.Initialize();
                if (!client.Status.Valid)
                {
                    MessageBox.Show(client.Status.Message, "授权仍然无效",
                        MessageBoxButtons.OK, MessageBoxIcon.Error);
                    return 3;
                }
            }
            // activation == 10：免费体验，继续加载主程序，功能 DLL 会被 Resolving 拒绝。
        }

        if (!justActivated &&
            client.Status.Valid && client.Current is not null &&
            LicenseFacts.Upcoming(client.Current, 7, client.EffectiveNow).Count > 0)
        {
            // 提醒窗口也放在子进程里，保证主程序仍是本进程第一个 WinForms 初始化。
            ShowExpiryInChildProcess();
        }

        var mainPath = Path.GetFullPath(Path.Combine(baseDir, config.main));
        if (!File.Exists(mainPath))
            throw new FileNotFoundException("找不到主程序：" + mainPath, mainPath);

        Directory.SetCurrentDirectory(baseDir);
        SetDllDirectory(baseDir);
        var oldPath = Environment.GetEnvironmentVariable("PATH") ?? "";
        Environment.SetEnvironmentVariable("PATH", baseDir + ";" + oldPath);

        AssemblyDependencyResolver? resolver = null;
        try
        {
            resolver = new AssemblyDependencyResolver(mainPath);
        }
        catch (Exception error)
        {
            Log("解析 deps 失败，改用同目录探测：" + error.Message);
        }
        var modulesByAssembly = config.modules.Values
            .Where(item => !string.IsNullOrWhiteSpace(item.assembly))
            .ToDictionary(item => item.assembly, item => item,
                StringComparer.OrdinalIgnoreCase);

        AssemblyLoadContext.Default.Resolving += (context, name) =>
        {
            if (name.Name is not null &&
                modulesByAssembly.TryGetValue(name.Name, out var module))
            {
                try
                {
                    if (!client.IsFeatureEnabled(module.code))
                    {
                        Log($"模块 {module.code} 未授权，拒绝加载 {name.Name}");
                        return null;
                    }
                    var path = Path.Combine(baseDir, module.file);
                    if (!File.Exists(path))
                    {
                        Log($"模块文件不存在：{path}");
                        return null;
                    }
                    var plain = FeatureModule.Decrypt(File.ReadAllBytes(path),
                        module.code, client.FeatureKey(module.code));
                    return context.LoadFromStream(new MemoryStream(plain));
                }
                catch (Exception error)
                {
                    Log($"加载模块 {module.code} 失败：{error}");
                    return null;
                }
            }
            var resolved = resolver?.ResolveAssemblyToPath(name);
            if (resolved is not null) return context.LoadFromAssemblyPath(resolved);
            var local = Path.Combine(baseDir, name.Name + ".dll");
            return File.Exists(local) ? context.LoadFromAssemblyPath(local) : null;
        };

        var mainBytes = FeatureModule.Decrypt(File.ReadAllBytes(mainPath), "main",
            Convert.FromBase64String(ProductKey.ProgramKey));
        using var mainStream = new MemoryStream(mainBytes);
        var mainAssembly = AssemblyLoadContext.Default.LoadFromStream(mainStream);
        NativeLibrary.SetDllImportResolver(mainAssembly, (name, assembly, searchPath) =>
        {
            var candidate = Path.Combine(baseDir, name + ".dll");
            return File.Exists(candidate) ? NativeLibrary.Load(candidate) : IntPtr.Zero;
        });

        var entry = mainAssembly.EntryPoint
            ?? throw new LicenseException("主程序没有入口点：" + mainPath);
        var args = Environment.GetCommandLineArgs().Skip(1).ToArray();
        object? result;
        try
        {
            result = entry.GetParameters().Length == 0
                ? entry.Invoke(null, null)
                : entry.Invoke(null, new object[] { args });
        }
        catch (TargetInvocationException error) when (error.InnerException is not null)
        {
            throw error.InnerException;
        }
        if (result is int exitCode) return exitCode;
        return 0;
    }

    private static void Log(string message)
    {
        try
        {
            File.AppendAllText(Path.Combine(AppContext.BaseDirectory, "启动器错误.log"),
                DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "  " + message +
                Environment.NewLine, new UTF8Encoding(false));
        }
        catch
        {
            // logging must never break startup
        }
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool SetDllDirectory(string pathName);
}
