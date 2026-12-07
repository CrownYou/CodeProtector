using System.Text;
using System.Text.Json;

namespace LicenseCore;

/// <summary>
/// Parser and verifier for the LC1 license token issued by the Python tool.
/// </summary>
public static class LicenseToken
{
    public const string Prefix = "LC1";

    public static Entitlement Verify(string tokenText, string issuerPublicPem,
                                     string product, FingerprintIdentity machine,
                                     DateTimeOffset? now = null)
    {
        var parsed = Parse(tokenText);
        var publicKey = Crypto.LoadEd25519PublicKey(issuerPublicPem);
        var signed = Concat(Encoding.ASCII.GetBytes("LC1\0"),
            parsed.ClaimsBytes, new byte[] { 0 }, parsed.KeysBytes);
        if (!Crypto.VerifyEd25519(publicKey, signed, parsed.Signature))
            throw new BadSignature("授权码签名校验失败：内容被改动，或不是本产品的授权");

        var claims = parsed.Claims;
        if ((claims.TryGetProperty("prod", out var prod) ? prod.GetString() : "") != product)
            throw new WrongProduct($"这份授权属于 {prod.GetString()}，不是 {product}");

        var moment = (now ?? DateTimeOffset.UtcNow).ToUnixTimeSeconds();
        var iat = claims.TryGetProperty("iat", out var iatElement) ? iatElement.GetInt64() : 0;
        var exp = claims.TryGetProperty("exp", out var expElement) ? expElement.GetInt64() : 0;
        if (iat > 0 && moment + 3600 < iat)
            throw new NotYetValid("授权签发时间在未来，请检查本机系统时间");
        if (exp == 0 || moment > exp)
            throw new LicenseExpired("授权已过期");

        var enrolled = ReadStringMap(claims.GetProperty("cmp"));
        var current = machine.Components;
        var match = MachineFingerprint.Match(enrolled, current);
        if (!match.Ok)
            throw new WrongMachine($"授权与当前机器不匹配（命中 {match.Matched.Count}/{enrolled.Count} 项，要求 {match.Need} 项）");

        return new Entitlement(parsed, match);
    }

    public static ParsedToken Parse(string tokenText)
    {
        var text = (tokenText ?? "").Trim()
            .Replace("\r", "").Replace("\n", "").Replace(" ", "");
        var parts = text.Split('.');
        if (parts.Length != 4 || parts[0] != Prefix)
            throw new MalformedLicense("授权码格式不正确：应为 4 段以 LC1 开头的文本");
        try
        {
            var claimsBytes = ZlibCodec.Decompress(Base64Url.Decode(parts[1]));
            var keysBytes = ZlibCodec.Decompress(Base64Url.Decode(parts[2]));
            var signature = Base64Url.Decode(parts[3]);
            var claims = CanonicalJson.Parse(claimsBytes);
            var keys = CanonicalJson.Parse(keysBytes);
            return new ParsedToken(claims, keys,
                CanonicalJson.ToBytes(claims), CanonicalJson.ToBytes(keys), signature);
        }
        catch (LicenseException)
        {
            throw;
        }
        catch (Exception error)
        {
            throw new MalformedLicense("授权码内容损坏，可能是复制时截断了：" + error.Message);
        }
    }

    internal static Dictionary<string, string> ReadStringMap(JsonElement element)
    {
        var result = new Dictionary<string, string>(StringComparer.Ordinal);
        if (element.ValueKind != JsonValueKind.Object) return result;
        foreach (var property in element.EnumerateObject())
            result[property.Name] = property.Value.GetString() ?? "";
        return result;
    }

    internal static byte[] Concat(params byte[][] chunks)
    {
        var total = chunks.Sum(chunk => chunk.Length);
        var result = new byte[total];
        var offset = 0;
        foreach (var chunk in chunks)
        {
            Buffer.BlockCopy(chunk, 0, result, offset, chunk.Length);
            offset += chunk.Length;
        }
        return result;
    }
}

public sealed record ParsedToken(JsonElement Claims, JsonElement Keys,
                                 byte[] ClaimsBytes, byte[] KeysBytes, byte[] Signature);

public sealed class Entitlement
{
    private readonly ParsedToken _token;

    public Entitlement(ParsedToken token, FingerprintMatch machineMatch)
    {
        _token = token;
        MachineMatch = machineMatch;
    }

    public JsonElement Claims => _token.Claims;
    public FingerprintMatch MachineMatch { get; }
    public string Product => GetString("prod");
    public string Serial => GetString("serial");
    public string Kind => GetString("kind", "paid");
    public bool IsTrial => Kind == "trial";
    public long IssuedAt => GetLong("iat");
    public long ExpiresAt => GetLong("exp");

    public IReadOnlyList<string> Features
    {
        get
        {
            var result = new List<string>();
            if (!Claims.TryGetProperty("feat", out var features) ||
                features.ValueKind != JsonValueKind.Array) return result;
            foreach (var item in features.EnumerateArray())
            {
                if (item.TryGetProperty("id", out var id))
                {
                    var name = id.GetString();
                    if (!string.IsNullOrEmpty(name)) result.Add(name);
                }
            }
            return result;
        }
    }

    public long? FeatureExpiry(string feature)
    {
        if (!Claims.TryGetProperty("feat", out var features) ||
            features.ValueKind != JsonValueKind.Array) return null;
        foreach (var item in features.EnumerateArray())
        {
            if (item.TryGetProperty("id", out var id) &&
                id.GetString() == feature &&
                item.TryGetProperty("exp", out var expiry))
                return expiry.GetInt64();
        }
        return null;
    }

    public bool Has(string feature, DateTimeOffset? now = null)
    {
        var expiry = FeatureExpiry(feature);
        if (expiry is null) return false;
        var moment = (now ?? DateTimeOffset.UtcNow).ToUnixTimeSeconds();
        if (ExpiresAt > 0 && moment > ExpiresAt) return false;
        return moment <= expiry.Value;
    }

    public void Require(string feature, DateTimeOffset? now = null)
    {
        if (!Has(feature, now))
            throw new NotEntitled($"功能 {feature} 不在授权内或已到期");
    }

    public byte[] FeatureKey(string feature, DeviceKey deviceKey, DateTimeOffset? now = null)
    {
        Require(feature, now);
        if (!_token.Keys.TryGetProperty(feature, out var blob))
            throw new NotEntitled($"功能 {feature} 没有携带密钥");
        var ephemeral = Base64Url.Decode(blob.GetProperty("e").GetString() ?? "");
        var nonce = Base64Url.Decode(blob.GetProperty("n").GetString() ?? "");
        var cipher = Base64Url.Decode(blob.GetProperty("c").GetString() ?? "");
        var shared = deviceKey.DeriveShared(ephemeral);
        var info = LicenseToken.Concat(Encoding.ASCII.GetBytes("LC1-wrap"),
            ephemeral, deviceKey.PublicRaw);
        var key = Crypto.HkdfSha256(shared, info);
        return Crypto.AesGcmDecrypt(key, nonce, cipher, _token.ClaimsBytes);
    }

    public int DaysLeft(DateTimeOffset? now = null)
    {
        var moment = (now ?? DateTimeOffset.UtcNow).ToUnixTimeSeconds();
        return Math.Max(0, (int)((ExpiresAt - moment + 86399) / 86400));
    }

    public IReadOnlyDictionary<string, long> CurrentFeatures(DateTimeOffset? now = null)
    {
        var result = new Dictionary<string, long>(StringComparer.Ordinal);
        foreach (var feature in Features)
            result[feature] = FeatureExpiry(feature) ?? ExpiresAt;
        return result;
    }

    private string GetString(string name, string fallback = "")
        => Claims.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String
            ? value.GetString() ?? fallback : fallback;

    private long GetLong(string name)
        => Claims.TryGetProperty(name, out var value) && value.TryGetInt64(out var number)
            ? number : 0;
}

public static class ProductStatement
{
    public const string Prefix = "PCS1";

    public static JsonElement Verify(string text, string issuerPublicPem)
    {
        var parts = (text ?? "").Trim().Replace("\r", "").Replace("\n", "").Split('.');
        if (parts.Length != 3 || parts[0] != Prefix)
            throw new MalformedLicense("产品声明格式不正确");
        var body = parts[1];
        var publicKey = Crypto.LoadEd25519PublicKey(issuerPublicPem);
        if (!Crypto.VerifyEd25519(publicKey, Encoding.ASCII.GetBytes(body),
                Base64Url.Decode(parts[2])))
            throw new BadSignature("产品声明的签名校验失败");
        try
        {
            return CanonicalJson.Parse(Base64Url.Decode(body));
        }
        catch (Exception error)
        {
            throw new MalformedLicense("产品声明内容损坏：" + error.Message);
        }
    }
}
