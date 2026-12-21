using System.Security.Cryptography;
using System.Text;

namespace OpusHaBackup.Services;

/// <summary>
/// Keeps the Home Assistant token encrypted with DPAPI for the current Windows user.
/// Nobody else (and no other machine) can decrypt the file.
/// </summary>
public sealed class TokenStore
{
    private static readonly byte[] Entropy = Encoding.UTF8.GetBytes("OpusHaBackup.v1");
    private readonly string _path = Path.Combine(AppPaths.DataFolder, "token.dat");

    /// <summary>Whether a token has been saved.</summary>
    public bool HasToken => File.Exists(_path);

    /// <summary>Encrypt and save the token.</summary>
    public void Save(string token)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(token);
        Directory.CreateDirectory(AppPaths.DataFolder);
        var plain = Encoding.UTF8.GetBytes(token.Trim());
        try
        {
            var protectedBytes = ProtectedData.Protect(plain, Entropy, DataProtectionScope.CurrentUser);
            File.WriteAllBytes(_path, protectedBytes);
        }
        finally
        {
            CryptographicOperations.ZeroMemory(plain);
        }
    }

    /// <summary>Decrypt the saved token, or null when none is saved or it cannot be read.</summary>
    public string? Load()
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
                return Encoding.UTF8.GetString(plain);
            }
            finally
            {
                CryptographicOperations.ZeroMemory(plain);
            }
        }
        catch (CryptographicException)
        {
            return null;
        }
    }

    /// <summary>Delete the saved token.</summary>
    public void Delete()
    {
        if (File.Exists(_path))
        {
            File.Delete(_path);
        }
    }
}
