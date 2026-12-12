using System.Text.Json;
using System.Text.Json.Serialization;
using LicenseCore;

namespace LicenseLauncher;

internal sealed class LauncherConfig
{
    public string product { get; set; } = "";
    public string certificate { get; set; } = "";
    public string main { get; set; } = "";
    public string contact { get; set; } = "";
    public Dictionary<string, ModuleEntry> modules { get; set; } = new();
    public Dictionary<string, FeatureInfo> feature_info { get; set; } = new();

    public static LauncherConfig Load(string path)
    {
        var text = File.ReadAllText(path, System.Text.Encoding.UTF8);
        var config = JsonSerializer.Deserialize<LauncherConfig>(text,
            new JsonSerializerOptions
            {
                PropertyNameCaseInsensitive = true,
                ReadCommentHandling = JsonCommentHandling.Skip,
                AllowTrailingCommas = true
            });
        if (config is null) throw new InvalidDataException("配置.json 内容为空");
        return config;
    }
}

internal sealed class ModuleEntry
{
    public string code { get; set; } = "";
    public string file { get; set; } = "";
    public string assembly { get; set; } = "";
    public string name { get; set; } = "";
}
