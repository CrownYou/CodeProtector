using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace LicenseCore;

public sealed class StoreState
{
    public string token { get; set; } = "";
    public string serial { get; set; } = "";
    public string dkey { get; set; } = "";
    public long last_seen { get; set; }
    public string activated_at { get; set; } = "";
}

/// <summary>
/// license.dat: DPAPI sealed state (token + device private key + last seen).
/// The preferred location is &lt;app&gt;\授权; if that folder is not writable
/// we fall back to %ProgramData%\YimaLicense\&lt;product&gt;.
/// </summary>
public sealed class LicenseStore
{
    private static readonly byte[] Entropy = Encoding.UTF8.GetBytes("cs-license");
    private const int ClockSlack = 86400;

    public LicenseStore(string product, string appDirectory)
    {
        Product = product;
        AppDirectory = appDirectory;
        Root = ResolveRoot(product, appDirectory);
        Path = System.IO.Path.Combine(Root, "license.dat");
    }

    public string Product { get; }
    public string AppDirectory { get; }
    public string Root { get; private set; }
    public string Path { get; private set; }

    public StoreState Read()
    {
        try
        {
            if (!File.Exists(Path)) return new StoreState();
            var raw = File.ReadAllBytes(Path);
            var plain = ProtectedData.Unprotect(raw, Entropy, DataProtectionScope.LocalMachine);
            return JsonSerializer.Deserialize<StoreState>(plain) ?? new StoreState();
        }
        catch
        {
            // Corrupt, copied from another machine, or the OS was reinstalled:
            // treat as "not activated" and let the activation dialog handle it.
            return new StoreState();
        }
    }

    public void Write(StoreState state)
    {
        var raw = JsonSerializer.SerializeToUtf8Bytes(state);
        var sealedBytes = ProtectedData.Protect(raw, Entropy, DataProtectionScope.LocalMachine);
        try
        {
            WriteTo(Root, sealedBytes);
        }
        catch (UnauthorizedAccessException)
        {
            UseFallbackRoot();
            WriteTo(Root, sealedBytes);
        }
        catch (IOException)
        {
            UseFallbackRoot();
            WriteTo(Root, sealedBytes);
        }
    }

    public void CheckClock(StoreState state, DateTimeOffset? now = null)
    {
        var moment = (now ?? DateTimeOffset.UtcNow).ToUnixTimeSeconds();
        if (state.last_seen > 0 && moment < state.last_seen - ClockSlack)
            throw new ClockRollback(
                $"检测到系统时间回拨（{moment} < {state.last_seen}）");
        state.last_seen = Math.Max(state.last_seen, moment);
    }

    private void UseFallbackRoot()
    {
        var fallback = FallbackRoot(Product);
        Directory.CreateDirectory(fallback);
        Root = fallback;
        Path = System.IO.Path.Combine(fallback, "license.dat");
    }

    private static void WriteTo(string root, byte[] payload)
    {
        Directory.CreateDirectory(root);
        var path = System.IO.Path.Combine(root, "license.dat");
        var temp = path + ".tmp";
        File.WriteAllBytes(temp, payload);
        File.Move(temp, path, overwrite: true);
    }

    private static string ResolveRoot(string product, string appDirectory)
    {
        var local = System.IO.Path.Combine(appDirectory, "授权");
        var fallback = FallbackRoot(product);
        var localLicense = System.IO.Path.Combine(local, "license.dat");
        var fallbackLicense = System.IO.Path.Combine(fallback, "license.dat");

        // 程序目录可写时，授权只认程序目录里的 授权/license.dat。
        // 这样客户删除整个绿色包后，不会又从 ProgramData 继承旧授权。
        if (File.Exists(localLicense)) return local;
        if (CanWriteDirectory(local)) return local;

        // 程序装在 Program Files 等只读位置时，才用 ProgramData 兜底。
        if (File.Exists(fallbackLicense)) return fallback;
        try
        {
            Directory.CreateDirectory(fallback);
            return fallback;
        }
        catch
        {
            return local;
        }
    }

    private static bool CanWriteDirectory(string path)
    {
        try
        {
            Directory.CreateDirectory(path);
            var probe = System.IO.Path.Combine(path, ".write-test");
            File.WriteAllText(probe, "ok");
            File.Delete(probe);
            return true;
        }
        catch
        {
            return false;
        }
    }

    private static string FallbackRoot(string product)
        => System.IO.Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
            "YimaLicense", product);
}

public sealed record LicenseStatus(
    bool Valid,
    string Message,
    Entitlement? Entitlement,
    string Serial,
    int DaysLeft,
    bool IsTrial);

public sealed class LicenseClient
{
    private readonly string _product;
    private readonly string _publicPem;
    private readonly LicenseStore _store;
    private DeviceKey? _deviceKey;
    private Entitlement? _entitlement;

    public LicenseClient(string product, string issuerPublicPem, string appDirectory)
    {
        _product = product;
        _publicPem = issuerPublicPem;
        AppDirectory = appDirectory;
        _store = new LicenseStore(product, appDirectory);
    }

    public string AppDirectory { get; }
    public string LicenseDirectory => _store.Root;
    public FingerprintIdentity Machine { get; private set; } = null!;
    public LicenseStatus Status { get; private set; } =
        new(false, "尚未初始化", null, "", 0, false);

    public void Initialize(DateTimeOffset? now = null)
    {
        Machine = MachineFingerprint.Identity(_product);
        var state = _store.Read();
        _deviceKey = string.IsNullOrEmpty(state.dkey)
            ? new DeviceKey()
            : DeviceKey.FromRaw(Base64Url.Decode(state.dkey));
        if (string.IsNullOrEmpty(state.dkey))
        {
            state.dkey = Base64Url.Encode(_deviceKey.PrivateRaw);
            _store.Write(state);
        }

        if (string.IsNullOrWhiteSpace(state.token))
        {
            _entitlement = null;
            Status = new LicenseStatus(false, "尚未激活", null, "", 0, false);
            return;
        }

        try
        {
            var entitlement = LicenseToken.Verify(state.token, _publicPem, _product,
                Machine, now);
            foreach (var feature in entitlement.Features)
                entitlement.FeatureKey(feature, _deviceKey, now);
            _store.CheckClock(state, now);
            _store.Write(state);
            _entitlement = entitlement;
            Status = MakeStatus(entitlement, now);
        }
        catch (LicenseException error)
        {
            _entitlement = null;
            Status = new LicenseStatus(false, error.Message, null, state.serial, 0, false);
        }
    }

    public string IdentityCode()
    {
        var machine = Machine ?? MachineFingerprint.Identity(_product);
        var have = new SortedDictionary<string, object?>(StringComparer.Ordinal);
        if (_entitlement is not null)
        {
            foreach (var item in _entitlement.CurrentFeatures())
                have[item.Key] = item.Value;
        }
        var cmp = new SortedDictionary<string, object?>(StringComparer.Ordinal);
        foreach (var item in machine.Components)
            cmp[item.Key] = item.Value;
        var payload = new SortedDictionary<string, object?>(StringComparer.Ordinal)
        {
            ["v"] = 1,
            ["prod"] = _product,
            ["pub"] = Base64Url.Encode(CurrentDeviceKey.PublicRaw),
            ["id"] = machine.Id,
            ["cmp"] = cmp,
            ["n"] = Base64Url.Encode(RandomNumberGenerator.GetBytes(8)),
            ["have"] = have
        };
        return "LCR1." + Base64Url.Encode(CanonicalJson.ToBytes(payload));
    }

    public void Activate(string tokenText, DateTimeOffset? now = null)
    {
        var state = _store.Read();
        var device = _deviceKey ?? (string.IsNullOrEmpty(state.dkey)
            ? new DeviceKey()
            : DeviceKey.FromRaw(Base64Url.Decode(state.dkey)));
        _deviceKey = device;
        var machine = Machine ?? MachineFingerprint.Identity(_product);
        var entitlement = LicenseToken.Verify(tokenText, _publicPem, _product, machine, now);
        foreach (var feature in entitlement.Features)
            entitlement.FeatureKey(feature, device, now);

        if (!string.IsNullOrWhiteSpace(state.token) &&
            state.token.Trim() != tokenText.Trim())
        {
            BackupPrevious(state.token, state.serial);
        }

        state.token = tokenText.Trim();
        state.serial = entitlement.Serial;
        state.dkey = Base64Url.Encode(device.PrivateRaw);
        state.activated_at = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss");
        _store.CheckClock(state, now);
        _store.Write(state);
        _entitlement = entitlement;
        Status = MakeStatus(entitlement, now);
    }

    public bool IsFeatureEnabled(string feature, DateTimeOffset? now = null)
        => _entitlement?.Has(feature, now) == true;

    public byte[] FeatureKey(string feature, DateTimeOffset? now = null)
    {
        if (_entitlement is null || _deviceKey is null)
            throw new NotEntitled("尚未激活，无法取得功能密钥");
        return _entitlement.FeatureKey(feature, _deviceKey, now);
    }

    public int RemainingDays(string? feature = null, DateTimeOffset? now = null)
    {
        if (_entitlement is null) return 0;
        if (feature is null) return _entitlement.DaysLeft(now);
        var expiry = _entitlement.FeatureExpiry(feature);
        if (expiry is null) return 0;
        var moment = (now ?? DateTimeOffset.UtcNow).ToUnixTimeSeconds();
        return Math.Max(0, (int)((expiry.Value - moment + 86399) / 86400));
    }

    public Entitlement? Current => _entitlement;

    private LicenseStatus MakeStatus(Entitlement entitlement, DateTimeOffset? now)
    {
        var trial = entitlement.IsTrial;
        var text = trial ? $"试用授权，剩余 {entitlement.DaysLeft(now)} 天"
                         : $"正式授权，剩余 {entitlement.DaysLeft(now)} 天";
        return new LicenseStatus(true, text, entitlement, entitlement.Serial,
            entitlement.DaysLeft(now), trial);
    }

    private void BackupPrevious(string token, string serial)
    {
        try
        {
            var folder = System.IO.Path.Combine(_store.Root, "历史");
            Directory.CreateDirectory(folder);
            var stamp = DateTime.Now.ToString("yyyyMMdd-HHmmss");
            var path = System.IO.Path.Combine(folder,
                $"{serial}-{stamp}.json");
            File.WriteAllText(path,
                JsonSerializer.Serialize(new { token, serial, note = "激活新授权前的自动备份" },
                    new JsonSerializerOptions { WriteIndented = true }),
                new UTF8Encoding(false));
        }
        catch
        {
            // Backup failure must never block activation.
        }
    }

    private DeviceKey CurrentDeviceKey => _deviceKey ?? new DeviceKey();
}
