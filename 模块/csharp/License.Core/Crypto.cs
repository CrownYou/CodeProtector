using System.Security.Cryptography;
using System.Text;
using Org.BouncyCastle.Crypto.Parameters;
using Org.BouncyCastle.Crypto.Signers;
using Org.BouncyCastle.Security;

namespace LicenseCore;

/// <summary>Ed25519 verification and X25519 device key handling.</summary>
public static class Crypto
{
    public static Ed25519PublicKeyParameters LoadEd25519PublicKey(string pem)
    {
        if (string.IsNullOrWhiteSpace(pem))
            throw new BadSignature("产品公钥为空");
        var base64 = string.Concat(pem
            .Split('\n', '\r')
            .Where(line => !line.TrimStart().StartsWith("-----"))
            .Select(line => line.Trim()));
        byte[] der;
        try
        {
            der = Convert.FromBase64String(base64);
        }
        catch (FormatException error)
        {
            throw new BadSignature("产品公钥不是有效的 PEM", error);
        }
        var key = PublicKeyFactory.CreateKey(der);
        if (key is not Ed25519PublicKeyParameters ed25519)
            throw new BadSignature("产品公钥必须是 Ed25519");
        return ed25519;
    }

    public static bool VerifyEd25519(Ed25519PublicKeyParameters publicKey,
                                     ReadOnlySpan<byte> message,
                                     ReadOnlySpan<byte> signature)
    {
        var verifier = new Ed25519Signer();
        verifier.Init(false, publicKey);
        var buffer = message.ToArray();
        verifier.BlockUpdate(buffer, 0, buffer.Length);
        return verifier.VerifySignature(signature.ToArray());
    }

    public static byte[] HkdfSha256(byte[] inputKey, byte[] info, int length = 32)
        => HKDF.DeriveKey(HashAlgorithmName.SHA256, inputKey, length, salt: null, info: info);

    public static byte[] AesGcmDecrypt(byte[] key, byte[] nonce,
                                      ReadOnlySpan<byte> cipherWithTag,
                                      ReadOnlySpan<byte> associatedData)
    {
        if (cipherWithTag.Length < 16)
            throw new UnwrapError("密钥块长度不正确");
        var cipher = cipherWithTag[..^16].ToArray();
        var tag = cipherWithTag[^16..].ToArray();
        var plain = new byte[cipher.Length];
        try
        {
            using var aes = new AesGcm(key, 16);
            aes.Decrypt(nonce, cipher, tag, plain, associatedData);
            return plain;
        }
        catch (CryptographicException error)
        {
            throw new UnwrapError("功能密钥无法解包：授权不是发给这台机器的", error);
        }
    }

    public static byte[] AesGcmEncrypt(byte[] key, byte[] nonce,
                                       ReadOnlySpan<byte> plain,
                                       ReadOnlySpan<byte> associatedData)
    {
        var cipher = new byte[plain.Length];
        var tag = new byte[16];
        using var aes = new AesGcm(key, 16);
        aes.Encrypt(nonce, plain, cipher, tag, associatedData);
        var result = new byte[cipher.Length + tag.Length];
        Buffer.BlockCopy(cipher, 0, result, 0, cipher.Length);
        Buffer.BlockCopy(tag, 0, result, cipher.Length, tag.Length);
        return result;
    }
}

public sealed class DeviceKey
{
    private readonly X25519PrivateKeyParameters _private;

    public DeviceKey()
    {
        _private = new X25519PrivateKeyParameters(new SecureRandom());
    }

    private DeviceKey(X25519PrivateKeyParameters privateKey)
    {
        _private = privateKey;
    }

    public static DeviceKey FromRaw(byte[] raw)
    {
        if (raw.Length != 32)
            throw new LicenseException("设备私钥必须是 32 字节");
        return new DeviceKey(new X25519PrivateKeyParameters(raw, 0));
    }

    public byte[] PrivateRaw => _private.GetEncoded();
    public byte[] PublicRaw => _private.GeneratePublicKey().GetEncoded();

    public byte[] DeriveShared(byte[] peerPublicRaw)
    {
        if (peerPublicRaw.Length != 32)
            throw new UnwrapError("设备公钥长度不正确");
        var shared = new byte[32];
        _private.GenerateSecret(new X25519PublicKeyParameters(peerPublicRaw, 0), shared);
        return shared;
    }
}
