using System.Net.Security;
using System.Security.Cryptography.X509Certificates;

namespace OpusHaBackup.Services;

/// <summary>
/// Builds the HTTP handler. Certificates are always checked. With an own root CA
/// configured, the chain must end in exactly that CA (custom trust store) and the
/// host name must match; nothing is ever accepted blindly.
/// </summary>
public sealed class CaTrust(SettingsStore settings)
{
    /// <summary>Create the primary handler for the named HTTP client.</summary>
    public HttpMessageHandler CreateHandler()
    {
        var handler = new SocketsHttpHandler { ConnectTimeout = TimeSpan.FromSeconds(10) };
        var caFile = settings.Load().CaFile;
        if (string.IsNullOrWhiteSpace(caFile) || !File.Exists(caFile))
        {
            return handler;
        }

        var root = X509Certificate2.CreateFromPem(File.ReadAllText(caFile));
        handler.SslOptions.RemoteCertificateValidationCallback = (_, certificate, _, errors) =>
        {
            if (certificate is null || (errors & ~SslPolicyErrors.RemoteCertificateChainErrors) != SslPolicyErrors.None)
            {
                return false;
            }

            using var chain = new X509Chain();
            chain.ChainPolicy.TrustMode = X509ChainTrustMode.CustomRootTrust;
            chain.ChainPolicy.CustomTrustStore.Add(root);
            chain.ChainPolicy.RevocationMode = X509RevocationMode.NoCheck;
            var leaf = certificate as X509Certificate2 ?? new X509Certificate2(certificate);
            return chain.Build(leaf);
        };
        return handler;
    }
}
