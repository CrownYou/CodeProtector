namespace LicenseCore;

/// <summary>One feature's customer-facing name and optional description.</summary>
public sealed class FeatureInfo
{
    public string name { get; set; } = "";
    public string description { get; set; } = "";
    public string group { get; set; } = "";
    public string source { get; set; } = "";
}
