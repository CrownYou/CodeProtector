using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using Microsoft.Win32;

namespace LicenseCore;

public sealed record FingerprintIdentity(string Id, IReadOnlyDictionary<string, string> Components);

public sealed record FingerprintMatch(
    bool Ok,
    IReadOnlyList<string> Matched,
    IReadOnlyList<string> Missing,
    int Need,
    bool PrimaryOk);

/// <summary>
/// Windows machine fingerprint. This mirrors the Python implementation in
/// 工具/模块/licensing/fingerprint.py byte for byte, including the raw SMBIOS
/// parsing, component cleaning, sorting and hashing.
/// </summary>
public static class MachineFingerprint
{
    private static readonly string[] Primary = { "smbios_uuid", "machine_guid" };
    private const int MinMatch = 3;

    private static readonly HashSet<string> InvalidValues = new(StringComparer.OrdinalIgnoreCase)
    {
        "", "0", "none", "to be filled by o.e.m.", "default string",
        "system serial number", "not specified", "0123456789"
    };

    public static FingerprintIdentity Identity(string product = "", string? salt = null)
    {
        var saltBytes = Encoding.UTF8.GetBytes(salt ?? "");
        var result = new SortedDictionary<string, string>(StringComparer.Ordinal);
        var seen = new HashSet<string>(StringComparer.Ordinal);
        foreach (var entry in Components().OrderBy(item => item.Key, StringComparer.Ordinal))
        {
            if (!seen.Add(entry.Value)) continue;
            result[entry.Key] = Sha256Hex(Concat(saltBytes,
                Encoding.UTF8.GetBytes("|" + entry.Key + "|" + entry.Value)))[..16];
        }

        var joined = string.Join("\0", result.Select(item => item.Key + "=" + item.Value));
        var id = Sha256Hex(Concat(saltBytes, Encoding.UTF8.GetBytes("|" + joined)));
        return new FingerprintIdentity(id, result);
    }

    public static FingerprintMatch Match(IReadOnlyDictionary<string, string> enrolled,
                                         IReadOnlyDictionary<string, string> current)
    {
        var matched = current
            .Where(item => enrolled.TryGetValue(item.Key, out var value)
                           && !string.IsNullOrEmpty(value)
                           && value == item.Value)
            .Select(item => item.Key)
            .ToList();
        var missing = enrolled
            .Where(item => !string.IsNullOrEmpty(item.Value) && !current.ContainsKey(item.Key))
            .Select(item => item.Key)
            .ToList();
        var primaryPresent = Primary.Where(name =>
            enrolled.TryGetValue(name, out var value) && !string.IsNullOrEmpty(value)).ToList();
        var total = enrolled.Count(item => !string.IsNullOrEmpty(item.Value));
        var primaryOk = primaryPresent.Count > 0 && primaryPresent.Any(matched.Contains);
        var need = Math.Min(MinMatch, total);
        return new FingerprintMatch(primaryOk && matched.Count >= need,
            matched, missing, need, primaryOk);
    }

    public static Dictionary<string, string> Components()
    {
        var result = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["smbios_uuid"] = "",
            ["system_serial"] = "",
            ["baseboard_serial"] = "",
            ["bios_version"] = ""
        };
        foreach (var (type, formatted, strings) in SmbiosStructures(SmbiosTable()))
        {
            if (type == 0 && formatted.Length >= 6)
            {
                if (string.IsNullOrEmpty(result["bios_version"]))
                    result["bios_version"] = SmbiosString(strings, formatted[5]);
            }
            else if (type == 1 && formatted.Length >= 24)
            {
                if (string.IsNullOrEmpty(result["smbios_uuid"]))
                    result["smbios_uuid"] = FormatUuid(formatted.AsSpan(8, 16));
                if (string.IsNullOrEmpty(result["system_serial"]))
                    result["system_serial"] = SmbiosString(strings, formatted[7]);
            }
            else if (type == 2 && formatted.Length >= 8)
            {
                if (string.IsNullOrEmpty(result["baseboard_serial"]))
                    result["baseboard_serial"] = SmbiosString(strings, formatted[7]);
            }
        }

        result["machine_guid"] = MachineGuid();
        result["volume_serial"] = VolumeSerial();
        result["cpu_name"] = CpuName();
        return result
            .Where(item => !string.IsNullOrEmpty(item.Value))
            .ToDictionary(item => item.Key, item => item.Value, StringComparer.Ordinal);
    }

    private static IEnumerable<(byte Type, byte[] Formatted, List<string> Strings)>
        SmbiosStructures(byte[] raw)
    {
        if (raw.Length < 8) yield break;
        var total = BitConverter.ToInt32(raw, 4);
        var end = Math.Min(8 + total, raw.Length);
        var position = 8;
        while (position + 4 <= end)
        {
            var type = raw[position];
            var length = raw[position + 1];
            if (length < 4 || position + length > end) break;
            var formatted = raw[position..(position + length)];
            var stringsStart = position + length;
            var terminator = FindDoubleNull(raw, stringsStart, end);
            if (terminator < 0) terminator = end;
            var text = Encoding.Latin1.GetString(raw, stringsStart, terminator - stringsStart);
            var strings = text.Split('\0').Where(item => item.Length > 0).ToList();
            yield return (type, formatted, strings);
            position = terminator + 2;
        }
    }

    private static int FindDoubleNull(byte[] raw, int start, int end)
    {
        for (var index = start; index + 1 < end; index++)
        {
            if (raw[index] == 0 && raw[index + 1] == 0) return index;
        }
        return -1;
    }

    private static string SmbiosString(List<string> strings, int index)
    {
        if (index >= 1 && index <= strings.Count) return Clean(strings[index - 1]);
        return "";
    }

    private static string FormatUuid(ReadOnlySpan<byte> raw)
    {
        if (raw.Length != 16) return "";
        var allZero = true;
        var allFf = true;
        foreach (var value in raw)
        {
            if (value != 0) allZero = false;
            if (value != 0xFF) allFf = false;
        }
        if (allZero || allFf) return "";
        var head = ReverseHex(raw[..4]);
        var mid = ReverseHex(raw[4..6]);
        var tail = ReverseHex(raw[6..8]);
        return $"{head}-{mid}-{tail}-{Hex(raw[8..10])}-{Hex(raw[10..16])}";
    }

    private static string ReverseHex(ReadOnlySpan<byte> bytes)
    {
        var copy = bytes.ToArray();
        Array.Reverse(copy);
        return Hex(copy);
    }

    private static string Hex(ReadOnlySpan<byte> bytes)
        => Convert.ToHexString(bytes).ToLowerInvariant();

    private static string MachineGuid()
    {
        try
        {
            using var baseKey = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64);
            using var key = baseKey.OpenSubKey(@"SOFTWARE\Microsoft\Cryptography");
            return Clean(key?.GetValue("MachineGuid")?.ToString() ?? "").ToLowerInvariant();
        }
        catch
        {
            return "";
        }
    }

    private static string CpuName()
    {
        foreach (var view in new[] { RegistryView.Registry64, RegistryView.Registry32 })
        {
            try
            {
                using var baseKey = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, view);
                using var key = baseKey.OpenSubKey(@"HARDWARE\DESCRIPTION\System\CentralProcessor\0");
                var value = Clean(key?.GetValue("ProcessorNameString")?.ToString() ?? "");
                if (value.Length > 0) return value;
            }
            catch
            {
                // try the next registry view
            }
        }
        return "";
    }

    private static string VolumeSerial()
    {
        var root = (Environment.GetEnvironmentVariable("SystemDrive") ?? "C:") + "\\";
        if (GetVolumeInformationW(root, null, 0, out var serial, out _, out _, null, 0))
            return serial.ToString("X8");
        return "";
    }

    private static string Clean(string? value)
    {
        if (value is null) return "";
        var text = value.Trim().Trim('\0');
        return InvalidValues.Contains(text) ? "" : text;
    }

    private static byte[] Concat(byte[] left, byte[] right)
    {
        var result = new byte[left.Length + right.Length];
        Buffer.BlockCopy(left, 0, result, 0, left.Length);
        Buffer.BlockCopy(right, 0, result, left.Length, right.Length);
        return result;
    }

    private static string Sha256Hex(byte[] data)
        => Convert.ToHexString(SHA256.HashData(data)).ToLowerInvariant();

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern uint GetSystemFirmwareTable(uint provider, uint tableId,
                                                      byte[]? buffer, uint size);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool GetVolumeInformationW(
        string rootPathName, StringBuilder? volumeNameBuffer, uint volumeNameSize,
        out uint volumeSerialNumber, out uint maximumComponentLength,
        out uint fileSystemFlags, StringBuilder? fileSystemNameBuffer,
        uint fileSystemNameSize);

    private static byte[] SmbiosTable()
    {
        const uint provider = 0x52534D42; // 'RSMB' as a big-endian multi-char constant
        var size = GetSystemFirmwareTable(provider, 0, null, 0);
        if (size == 0) return Array.Empty<byte>();
        var buffer = new byte[size];
        var written = GetSystemFirmwareTable(provider, 0, buffer, size);
        return written == 0 ? Array.Empty<byte>() : buffer[..(int)written];
    }
}
