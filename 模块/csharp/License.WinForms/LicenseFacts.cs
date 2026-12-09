using System.Globalization;

namespace LicenseCore.WinForms;

public sealed record FeatureRow(string Feature, string Status, string Remaining, string Expiry);

public sealed record ExpiryItem(string Feature, long Expiry, int Days);

/// <summary>Shared status text for the activation dialog and the viewer.</summary>
public static class LicenseFacts
{
    public static string StatusLine(LicenseClient client)
    {
        if (!client.Status.Valid || client.Current is null)
        {
            var message = client.Status.Message;
            return message.StartsWith("未激活", StringComparison.Ordinal)
                ? message : "未激活：" + message;
        }
        var entitlement = client.Current;
        var kind = entitlement.IsTrial ? "试用" : "正式";
        var now = client.EffectiveNow.ToUnixTimeSeconds();
        var warning = string.IsNullOrWhiteSpace(client.ClockWarning)
            ? "" : "⚠ " + client.ClockWarning + "\n";
        if (entitlement.ExpiresAt - now > 20L * 365 * 86400)
            return warning + $"已激活（{kind}授权，长期有效）";
        return warning + $"已激活（{kind}授权）｜整份授权 {Date(entitlement.ExpiresAt)} 到期";
    }

    public static IReadOnlyList<FeatureRow> Rows(
        Entitlement entitlement, IEnumerable<string>? allFeatures = null,
        DateTimeOffset? nowAt = null)
    {
        var rows = new List<FeatureRow>();
        var nowAtValue = nowAt ?? DateTimeOffset.UtcNow;
        var now = nowAtValue.ToUnixTimeSeconds();
        var features = (allFeatures ?? entitlement.Features)
            .Concat(entitlement.Features)
            .Where(name => !string.Equals(name, "core", StringComparison.OrdinalIgnoreCase))
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .OrderBy(name => name, StringComparer.OrdinalIgnoreCase);
        foreach (var feature in features)
        {
            var expiry = entitlement.FeatureExpiry(feature) ?? entitlement.ExpiresAt;
            var remaining = Math.Max(0, (int)((expiry - now + 86399) / 86400));
            string status;
            string left;
            if (!entitlement.Has(feature, nowAtValue))
            {
                status = entitlement.FeatureExpiry(feature) is null ? "未开通" : "已过期";
                left = "-";
            }
            else if (expiry - now > 20L * 365 * 86400)
            {
                status = "已开通";
                left = "永久";
            }
            else
            {
                status = "已开通";
                left = remaining + " 天";
            }
            rows.Add(new FeatureRow(feature, status, left, Date(expiry)));
        }
        return rows;
    }

    public static string Describe(Entitlement entitlement)
    {
        var names = entitlement.Features
            .Where(name => !string.Equals(name, "core", StringComparison.OrdinalIgnoreCase))
            .ToList();
        var lines = new List<string>
        {
            "功能：" + (names.Count == 0 ? "（无收费功能）" : string.Join("、", names)),
            "",
            entitlement.IsTrial ? "授权类型：试用" : "授权类型：正式"
        };
        foreach (var row in Rows(entitlement))
            lines.Add($"  {row.Feature}：{row.Remaining}");
        lines.Add("");
        lines.Add("序列号：" + entitlement.Serial);
        return string.Join(Environment.NewLine, lines);
    }

    public static IReadOnlyList<ExpiryItem> Upcoming(
        Entitlement entitlement, int days = 7, DateTimeOffset? nowAt = null)
    {
        var nowAtValue = nowAt ?? DateTimeOffset.UtcNow;
        var now = nowAtValue.ToUnixTimeSeconds();
        var limit = days * 86400L;
        var items = new List<ExpiryItem>();
        foreach (var feature in entitlement.Features)
        {
            if (string.Equals(feature, "core", StringComparison.OrdinalIgnoreCase))
                continue;
            if (!entitlement.Has(feature, nowAtValue)) continue;
            var expiry = entitlement.FeatureExpiry(feature) ?? entitlement.ExpiresAt;
            var remaining = expiry - now;
            if (remaining <= 0 || remaining > limit) continue;
            var left = Math.Max(1, (int)((remaining + 86399) / 86400));
            items.Add(new ExpiryItem(feature, expiry, left));
        }
        return items.OrderBy(item => item.Expiry).ToList();
    }

    public static string DescribeUpcoming(IReadOnlyList<ExpiryItem> items)
    {
        var lines = items.Select(item =>
            $"{item.Feature} 还剩 {item.Days} 天（到期 {Date(item.Expiry)}）").ToList();
        if (lines.Count == 1)
            return lines[0] + "。\n到期后这个功能会停用，免费功能不受影响。";
        return "这些功能快到期：\n" +
               string.Join("\n", lines.Select(line => "  " + line)) +
               "\n\n到期后这些功能会停用，免费功能不受影响。";
    }

    public static string Date(long unixSeconds)
        => DateTimeOffset.FromUnixTimeSeconds(unixSeconds).ToLocalTime()
            .ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);
}
