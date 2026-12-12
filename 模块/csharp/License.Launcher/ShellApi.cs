using LicenseCore;
using LicenseCore.WinForms;

namespace LicenseLauncher;

/// <summary>
/// 业务程序可调用的授权状态接口。启动器启动主程序前 Attach 当前 LicenseClient。
/// 每次查询都会重新校验授权，适合界面定时刷新/到期自动关闭。
/// </summary>
public static class ShellApi
{
    private static LicenseClient? _client;
    private static string _title = "";
    private static string _contact = "";
    private static IReadOnlyList<string> _features = Array.Empty<string>();
    private static IReadOnlyDictionary<string, FeatureInfo> _featureInfo =
        new Dictionary<string, FeatureInfo>();

    public static void Attach(LicenseClient client)
        => Attach(client, "授权状态", Array.Empty<string>(), "");

    public static void Attach(LicenseClient client, string title,
        IEnumerable<string>? features = null, string contact = "",
        IReadOnlyDictionary<string, FeatureInfo>? featureInfo = null)
    {
        _client = client;
        _title = string.IsNullOrWhiteSpace(title) ? "授权状态" : title;
        _contact = contact ?? "";
        _features = (features ?? Array.Empty<string>()).Distinct(
            StringComparer.OrdinalIgnoreCase).ToList();
        _featureInfo = featureInfo ?? new Dictionary<string, FeatureInfo>();
    }

    public static bool IsViewerAvailable() => _client is not null;

    /// <summary>
    /// 在业务主窗口里打开授权查看/续期窗口。
    /// owner 传主窗口句柄；返回 true 表示本次激活成功，业务层应刷新状态。
    /// </summary>
    public static bool ShowLicenseStatus(IntPtr owner)
    {
        var client = _client;
        if (client is null) return false;
        using var form = new LicenseStatusForm(client, _title, _features, _contact,
            _featureInfo)
        {
            StartPosition = FormStartPosition.CenterParent,
            ShowInTaskbar = false
        };
        if (owner == IntPtr.Zero)
            form.ShowDialog();
        else
            form.ShowDialog(new WindowWrapper(owner));
        return form.LicenseChanged;
    }

    private sealed class WindowWrapper : IWin32Window
    {
        public WindowWrapper(IntPtr handle) => Handle = handle;
        public IntPtr Handle { get; }
    }

    public static bool IsActivated(string? feature = null)
    {
        var client = _client;
        if (client is null) return false;
        var status = client.Refresh();
        if (!status.Valid) return false;
        return string.IsNullOrEmpty(feature) || client.IsFeatureEnabled(feature);
    }

    public static int RemainingSeconds(string? feature = null)
    {
        var client = _client;
        if (client is null) return 0;
        var status = client.Refresh();
        if (!status.Valid) return 0;
        return client.RemainingSeconds(feature);
    }

    public static string RemainingText(string? feature = null)
    {
        if (_client is null) return "未通过启动器运行";
        var status = _client.Refresh();
        if (!status.Valid) return "授权已到期";
        var seconds = _client.RemainingSeconds(feature);
        if (seconds <= 0) return "授权已到期";
        var days = seconds / 86400;
        if (days > 0) return $"剩余 {days} 天";
        var hours = seconds / 3600;
        if (hours > 0) return $"剩余 {hours} 小时";
        var minutes = Math.Max(1, seconds / 60);
        return $"剩余 {minutes} 分钟";
    }

    public static string StatusMessage()
    {
        var client = _client;
        if (client is null) return "未通过启动器运行";
        return client.Refresh().Message;
    }

    /// <summary>只返回异常回拨警告；正常时为空字符串。</summary>
    public static string ClockWarning()
    {
        var client = _client;
        if (client is null) return "";
        client.Refresh();
        return client.ClockWarning;
    }

    /// <summary>累计异常回拨次数。</summary>
    public static int RollbackStrikes()
    {
        var client = _client;
        if (client is null) return 0;
        client.Refresh();
        return client.RollbackStrikes;
    }

    /// <summary>是否已经因第三次异常回拨被封禁。</summary>
    public static bool IsRevoked()
    {
        var client = _client;
        if (client is null) return false;
        client.Refresh();
        return client.Revoked;
    }
}
