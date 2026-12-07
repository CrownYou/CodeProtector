using System.Security.Cryptography;
using System.Text;

namespace LicenseCore;

/// <summary>
/// LCA1 feature assembly envelope:
/// magic | uint16 name length | name (UTF-8) | nonce(12) | AES-GCM(cipher + tag)
/// The AES key is SHA256("LC1-feature" + feature key); AAD is the feature name.
/// </summary>
public static class FeatureModule
{
    private static readonly byte[] Magic = Encoding.ASCII.GetBytes("LCA1");
    private static readonly byte[] KeySalt = Encoding.ASCII.GetBytes("LC1-feature");

    public static byte[] Encrypt(byte[] plain, string feature, byte[] featureKey)
    {
        var name = Encoding.UTF8.GetBytes(feature);
        if (name.Length > ushort.MaxValue) throw new LicenseException("功能名过长");
        var nonce = RandomNumberGenerator.GetBytes(12);
        var aesKey = SHA256.HashData(Combine(KeySalt, featureKey));
        var cipher = Crypto.AesGcmEncrypt(aesKey, nonce, plain, name);
        using var output = new MemoryStream();
        output.Write(Magic);
        output.WriteByte((byte)(name.Length & 0xFF));
        output.WriteByte((byte)(name.Length >> 8));
        output.Write(name);
        output.Write(nonce);
        output.Write(cipher);
        return output.ToArray();
    }

    public static byte[] Decrypt(byte[] blob, string feature, byte[] featureKey)
    {
        if (blob.Length < 4 + 2 + 12 || !blob.AsSpan(0, 4).SequenceEqual(Magic))
            throw new LicenseException("不是有效的 LCA1 功能模块");
        var length = blob[4] | (blob[5] << 8);
        var offset = 6;
        if (offset + length + 12 > blob.Length)
            throw new LicenseException("LCA1 模块长度不正确");
        var name = Encoding.UTF8.GetString(blob, offset, length);
        offset += length;
        if (name != feature)
            throw new LicenseException($"模块属于功能 {name}，不是 {feature}");
        var nonce = blob.AsSpan(offset, 12).ToArray();
        offset += 12;
        var aesKey = SHA256.HashData(Combine(KeySalt, featureKey));
        return Crypto.AesGcmDecrypt(aesKey, nonce, blob.AsSpan(offset), Encoding.UTF8.GetBytes(name));
    }

    private static byte[] Combine(byte[] left, byte[] right)
    {
        var result = new byte[left.Length + right.Length];
        Buffer.BlockCopy(left, 0, result, 0, left.Length);
        Buffer.BlockCopy(right, 0, result, left.Length, right.Length);
        return result;
    }
}
