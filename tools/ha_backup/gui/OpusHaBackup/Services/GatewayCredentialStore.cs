using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace OpusHaBackup.Services;

/// <summary>User name and password of the gateway.</summary>
public sealed record GatewayCredentials(string User, string Password);

/// <summary>
/// Keeps the gateway login encrypted with DPAPI for the current Windows user,
/// like <see cref="TokenStore"/> does for the Home Assistant token.
/// </summary>
public sealed class GatewayCredentialStore
{
    private static readonly byte[] Entropy = Encoding.UTF8.GetBytes("OpusHaBackup.Gateway.v1");
    private readonly string _path = Path.Combine(AppPaths.DataFolder, "gateway.dat");

    /// <summary>Whether a login has been saved.</summary>
    public bool HasCredentials => File.Exists(_path);

    /// <summary>Encrypt and save the login.</summary>
    public void Save(GatewayCredentials credentials)
    {
        ArgumentNullException.ThrowIfNull(credentials);
        Directory.CreateDirectory(AppPaths.DataFolder);
        var plain = JsonSerializer.SerializeToUtf8Bytes(credentials);
        try
        {
            File.WriteAllBytes(_path, ProtectedData.Protect(plain, Entropy, DataProtectionScope.CurrentUser));
        }
        finally
        {
            CryptographicOperations.ZeroMemory(plain);
        }
    }

    /// <summary>Decrypt the saved login, or null when none is saved or it cannot be read.</summary>
    public GatewayCredentials? Load()
    {
        if (!File.Exists(_path))
        {
            return null;
        }

        try
        {
            var plain = ProtectedData.Unprotect(File.ReadAllBytes(_path), Entropy, DataProtectionScope.CurrentUser);
            try
            {
                return JsonSerializer.Deserialize<GatewayCredentials>(plain);
            }
            finally
            {
                CryptographicOperations.ZeroMemory(plain);
            }
        }
        catch (Exception ex) when (ex is CryptographicException or JsonException or IOException)
        {
            return null;
        }
    }

    /// <summary>Delete the saved login.</summary>
    public void Delete()
    {
        if (File.Exists(_path))
        {
            File.Delete(_path);
        }
    }
}
