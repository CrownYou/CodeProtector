using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace LicenseCore;

public sealed class RollbackEvent
{
    public long at { get; set; }
    public long seconds { get; set; }
}

public sealed class StoreState
{
    public string token { get; set; } = "";
    public string serial { get; set; } = "";
    public string dkey { get; set; } = "";
    public long last_seen { get; set; }
    public long last_clock { get; set; }
    public string activated_at { get; set; } = "";
    public List<RollbackEvent> rollback_events { get; set; } = new();
    public long rollback_total { get; set; }
    public int rollback_strikes { get; set; }
    public bool rollback_counted { get; set; }
    public bool revoked { get; set; }
    public bool grace_active { get; set; }
    public long grace_anchor { get; set; }
    public string revoked_token_hash { get; set; } = "";
    public string clock_warning { get; set; } = "";
    public List<string> used_token_hashes { get; set; } = new();
    public string state_salt { get; set; } = "";
    public string state_checksum { get; set; } = "";
}

/// <summary>
/// license.dat: DPAPI sealed state (token + device private key + last seen).
/// The preferred location is &lt;app&gt;\授权; if that folder is not writable
/// we fall back to %ProgramData%\YimaLicense\&lt;product&gt;.
/// </summary>
public sealed class LicenseStore
{
    private static readonly byte[] Entropy = Encoding.UTF8.GetBytes("cs-license");
    public const int ClockWindowSeconds = 3600;
    public const int ClockMaxBackwardSeconds = 1200;
    public const int ClockMaxStrikes = 3;
    public const int ClockRestoreSlackSeconds = 5;
    public string ClockWarning { get; private set; } = "";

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
            var state = JsonSerializer.Deserialize<StoreState>(plain) ?? new StoreState();
            if (!string.IsNullOrWhiteSpace(state.state_checksum))
            {
                var expected = state.state_checksum;
                state.state_checksum = "";
                var actual = Convert.ToHexString(
                    SHA256.HashData(JsonSerializer.SerializeToUtf8Bytes(state)));
                state.state_checksum = expected;
                if (!string.Equals(expected, actual, StringComparison.Ordinal))
                    return new StoreState();
            }
            return state;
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
        state.state_salt = string.IsNullOrWhiteSpace(state.state_salt)
            ? Convert.ToHexString(RandomNumberGenerator.GetBytes(16))
            : state.state_salt;
        state.state_checksum = "";
        state.state_checksum = Convert.ToHexString(
            SHA256.HashData(JsonSerializer.SerializeToUtf8Bytes(state)));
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
        ClockWarning = state.clock_warning ?? "";
        var moment = (now ?? DateTimeOffset.UtcNow).ToUnixTimeSeconds();
        var lastSeen = state.last_seen;
        var lastClock = state.last_clock > 0 ? state.last_clock : lastSeen;
        state.rollback_events ??= new List<RollbackEvent>();

        long delta = 0;
        if (lastClock > 0 && moment < lastClock)
            delta = lastClock - moment;
        if (delta > 0)
        {
            state.rollback_events.Add(new RollbackEvent
            {
                at = Math.Max(moment, lastSeen),
                seconds = delta
            });
        }
        state.last_clock = moment;
        var timeline = Math.Max(moment, lastSeen);
        state.rollback_events = state.rollback_events
            .Where(item => item is not null &&
                           timeline - item.at <= ClockWindowSeconds)
            .ToList();
        state.rollback_total = state.rollback_events.Sum(item => item.seconds);
        state.last_seen = Math.Max(state.last_seen, moment);

        if (state.rollback_total > ClockMaxBackwardSeconds)
        {
            state.rollback_strikes += 1;
            state.rollback_counted = false;
            // 本次异常已记过一次，清空累计量；下一次继续回拨才再记一次。
            state.rollback_events.Clear();
            state.rollback_total = 0;
            if (!state.grace_active)
            {
                state.grace_active = true;
                state.grace_anchor = moment;
            }
            if (state.rollback_strikes >= ClockMaxStrikes)
            {
                state.revoked = true;
                state.revoked_token_hash = string.IsNullOrWhiteSpace(state.token)
                    ? "" : Convert.ToHexString(
                        SHA256.HashData(Encoding.UTF8.GetBytes(state.token)));
                if (!string.IsNullOrWhiteSpace(state.revoked_token_hash))
                {
                    state.used_token_hashes ??= new List<string>();
                    if (!state.used_token_hashes.Contains(state.revoked_token_hash))
                        state.used_token_hashes.Add(state.revoked_token_hash);
                    if (state.used_token_hashes.Count > 20)
                        state.used_token_hashes = state.used_token_hashes.TakeLast(20).ToList();
                }
                ClockWarning = $"检测到第 {state.rollback_strikes} 次异常回拨，收费授权已停止。";
                state.clock_warning = ClockWarning;
            }
            else
            {
                ClockWarning = $"检测到第 {state.rollback_strikes} 次异常回拨；请在 5 分钟内把时间调回，否则将按异常触发时间继续倒计时。第三次将停止收费授权。";
                state.clock_warning = ClockWarning;
            }
        }

        if (lastSeen > 0 && moment + ClockRestoreSlackSeconds >= lastSeen)
        {
            state.rollback_counted = false;
            state.rollback_events.Clear();
            state.rollback_total = 0;
            ClockWarning = "";
            state.clock_warning = "";
            state.grace_active = false;
            state.grace_anchor = 0;
        }
        if (string.IsNullOrWhiteSpace(state.state_salt))
            state.state_salt = Convert.ToHexString(RandomNumberGenerator.GetBytes(16));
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
    private readonly long _monoStart = Stopwatch.GetTimestamp();
    private long _monoBase;
    private long _graceStart;
    private bool _graceTiming;
    private DeviceKey? _deviceKey;
    private Entitlement? _entitlement;

    public string ClockWarning { get; private set; } = "";
    public int RollbackStrikes { get; private set; }
    public bool Revoked { get; private set; }
    public DateTimeOffset EffectiveNow { get; private set; } = DateTimeOffset.UtcNow;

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

    public void Initialize(DateTimeOffset? now = null, bool persist = true)
    {
        Machine = MachineFingerprint.Identity(_product);
        var state = _store.Read();
        _deviceKey = string.IsNullOrEmpty(state.dkey)
            ? new DeviceKey()
            : DeviceKey.FromRaw(Base64Url.Decode(state.dkey));
        if (string.IsNullOrEmpty(state.dkey) && persist)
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

        var raw = (now ?? DateTimeOffset.UtcNow).ToUnixTimeSeconds();
        try
        {
            _store.CheckClock(state, now);
            ApplyGrace(state, raw);
            SyncClockState(state);
            if (state.revoked)
            {
                _entitlement = null;
                Status = new LicenseStatus(false,
                    "已封禁：检测到异常回拨，收费授权已停止，请联系厂家重新发授权码。",
                    null, state.serial, 0, false);
                if (persist) _store.Write(state);
                return;
            }

            var effective = EffectiveTime(state, raw);
            var effectiveAt = DateTimeOffset.FromUnixTimeSeconds(effective);
            var entitlement = LicenseToken.Verify(state.token, _publicPem, _product,
                Machine, effectiveAt);
            foreach (var feature in entitlement.Features)
            {
                if (entitlement.Has(feature, effectiveAt))
                    entitlement.FeatureKey(feature, _deviceKey, effectiveAt);
            }
            state.last_seen = Math.Max(state.last_seen, effective);
            EffectiveNow = effectiveAt;
            if (persist) _store.Write(state);
            _entitlement = entitlement;
            Status = MakeStatus(entitlement, effectiveAt);
        }
        catch (LicenseException error)
        {
            _entitlement = null;
            Status = new LicenseStatus(false, error.Message, null, state.serial, 0, false);
        }
    }

    /// <summary>重新读取并校验本机授权，供业务程序随时查询。</summary>
    public LicenseStatus Refresh(DateTimeOffset? now = null)
    {
        if (Machine is null || _deviceKey is null)
        {
            Initialize(now, persist: false);
            return Status;
        }

        var state = _store.Read();
        if (string.IsNullOrWhiteSpace(state.token))
        {
            _entitlement = null;
            Status = new LicenseStatus(false, "尚未激活", null, "", 0, false);
            return Status;
        }

        var raw = (now ?? DateTimeOffset.UtcNow).ToUnixTimeSeconds();
        try
        {
            _store.CheckClock(state, now);
            ApplyGrace(state, raw);
            SyncClockState(state);
            if (state.revoked)
            {
                _store.Write(state);
                _entitlement = null;
                Status = new LicenseStatus(false,
                    "已封禁：检测到异常回拨，收费授权已停止，请联系厂家重新发授权码。",
                    null, state.serial, 0, false);
                return Status;
            }

            var effective = EffectiveTime(state, raw);
            var effectiveAt = DateTimeOffset.FromUnixTimeSeconds(effective);
            var entitlement = LicenseToken.Verify(state.token, _publicPem, _product,
                Machine, effectiveAt);
            foreach (var feature in entitlement.Features)
            {
                if (entitlement.Has(feature, effectiveAt))
                    entitlement.FeatureKey(feature, _deviceKey, effectiveAt);
            }
            state.last_seen = Math.Max(state.last_seen, effective);
            _store.Write(state);
            EffectiveNow = effectiveAt;
            _entitlement = entitlement;
            Status = MakeStatus(entitlement, effectiveAt);
        }
        catch (LicenseException error)
        {
            _entitlement = null;
            Status = new LicenseStatus(false, error.Message, null, state.serial, 0, false);
        }
        return Status;
    }

    private void SyncClockState(StoreState state)
    {
        ClockWarning = string.IsNullOrWhiteSpace(state.clock_warning)
            ? _store.ClockWarning : state.clock_warning;
        RollbackStrikes = state.rollback_strikes;
        Revoked = state.revoked;
    }

    private void ApplyGrace(StoreState state, long raw)
    {
        if (!state.grace_active)
        {
            _graceTiming = false;
            return;
        }
        if (state.last_seen > 0 && raw + LicenseStore.ClockRestoreSlackSeconds >= state.last_seen)
        {
            state.grace_active = false;
            state.grace_anchor = 0;
            _graceTiming = false;
            return;
        }
        if (!_graceTiming)
        {
            _graceStart = Stopwatch.GetTimestamp();
            _graceTiming = true;
            return;
        }
        var elapsed = (Stopwatch.GetTimestamp() - _graceStart) /
                      (double)Stopwatch.Frequency;
        if (elapsed < 300) return;
        var anchor = state.grace_anchor > 0 ? state.grace_anchor : raw;
        state.last_seen = anchor;
        state.last_clock = raw;
        state.grace_active = false;
        state.grace_anchor = 0;
        state.clock_warning = "时间未在 5 分钟内恢复，已按异常触发时间继续倒计时。";
        _monoBase = 0;
        _graceTiming = false;
    }

    private long EffectiveTime(StoreState state, long raw)
    {
        if (_monoBase == 0)
            _monoBase = Math.Max(raw, state.last_seen);
        var elapsed = (Stopwatch.GetTimestamp() - _monoStart) /
                      (double)Stopwatch.Frequency;
        return (long)Math.Max(raw, Math.Max(state.last_seen, _monoBase + elapsed));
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
        var trimmed = tokenText.Trim();
        var tokenHash = Convert.ToHexString(
            SHA256.HashData(Encoding.UTF8.GetBytes(trimmed)));
        state.used_token_hashes ??= new List<string>();
        if (state.used_token_hashes.Contains(tokenHash))
            throw new LicenseException("这个授权码已经使用过了，请向厂家申请新授权码。");
        if (state.revoked && state.revoked_token_hash == tokenHash)
            throw new LicenseException("这个授权码已被取消授权，请向厂家申请新授权码。");

        var raw = (now ?? DateTimeOffset.UtcNow).ToUnixTimeSeconds();
        var rawAt = DateTimeOffset.FromUnixTimeSeconds(raw);
        var entitlement = LicenseToken.Verify(trimmed, _publicPem, _product,
            machine, rawAt);
        foreach (var feature in entitlement.Features)
        {
            if (entitlement.Has(feature, rawAt))
                entitlement.FeatureKey(feature, device, rawAt);
        }

        if (!string.IsNullOrWhiteSpace(state.token) &&
            state.token.Trim() != trimmed)
        {
            BackupPrevious(state.token, state.serial);
        }

        // 新授权码可以恢复 revoked；旧授权码哈希继续保留。
        state.revoked = false;
        state.revoked_token_hash = "";
        state.rollback_strikes = 0;
        state.rollback_counted = false;
        state.rollback_events.Clear();
        state.rollback_total = 0;
        state.clock_warning = "";
        if (!string.IsNullOrWhiteSpace(state.token) &&
            state.token.Trim() != trimmed)
        {
            var oldHash = Convert.ToHexString(
                SHA256.HashData(Encoding.UTF8.GetBytes(state.token.Trim())));
            if (!state.used_token_hashes.Contains(oldHash))
                state.used_token_hashes.Add(oldHash);
        }
        if (!state.used_token_hashes.Contains(tokenHash))
            state.used_token_hashes.Add(tokenHash);
        if (state.used_token_hashes.Count > 20)
            state.used_token_hashes = state.used_token_hashes.TakeLast(20).ToList();
        state.token = trimmed;
        state.serial = entitlement.Serial;
        state.dkey = Base64Url.Encode(device.PrivateRaw);
        state.activated_at = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss");
        // 新授权码从当前真实时间重新起算，清掉旧测试留下的未来 last_seen。
        state.last_seen = raw;
        state.last_clock = raw;
        state.rollback_events.Clear();
        state.rollback_total = 0;
        _monoBase = 0;
        _store.CheckClock(state, now);
        SyncClockState(state);
        _store.Write(state);
        _entitlement = entitlement;
        EffectiveNow = rawAt;
        Status = MakeStatus(entitlement, rawAt);
    }

    public bool IsFeatureEnabled(string feature, DateTimeOffset? now = null)
        => _entitlement?.Has(feature, now ?? EffectiveNow) == true;

    public byte[] FeatureKey(string feature, DateTimeOffset? now = null)
    {
        if (_entitlement is null || _deviceKey is null)
            throw new NotEntitled("尚未激活，无法取得功能密钥");
        return _entitlement.FeatureKey(feature, _deviceKey, now ?? EffectiveNow);
    }

    public int RemainingDays(string? feature = null, DateTimeOffset? now = null)
    {
        if (_entitlement is null) return 0;
        if (feature is null) return _entitlement.DaysLeft(now ?? EffectiveNow);
        var expiry = _entitlement.FeatureExpiry(feature);
        if (expiry is null) return 0;
        var moment = (now ?? EffectiveNow).ToUnixTimeSeconds();
        return Math.Max(0, (int)((expiry.Value - moment + 86399) / 86400));
    }

    public int RemainingSeconds(string? feature = null, DateTimeOffset? now = null)
    {
        if (_entitlement is null) return 0;
        var moment = (now ?? EffectiveNow).ToUnixTimeSeconds();
        var expiry = feature is null
            ? _entitlement.ExpiresAt
            : _entitlement.FeatureExpiry(feature);
        if (expiry is null) return 0;
        return Math.Max(0, (int)(expiry.Value - moment));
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
                $"{serial}-{stamp}.bin");
            var plain = Encoding.UTF8.GetBytes(
                JsonSerializer.Serialize(new { token, serial, note = "激活新授权前的自动备份" },
                    new JsonSerializerOptions { WriteIndented = true }));
            var sealedBytes = ProtectedData.Protect(
                plain, Encoding.UTF8.GetBytes("cs-history"),
                DataProtectionScope.LocalMachine);
            File.WriteAllBytes(path, sealedBytes);
        }
        catch
        {
            // Backup failure must never block activation.
        }
    }

    private DeviceKey CurrentDeviceKey => _deviceKey ?? new DeviceKey();
}
