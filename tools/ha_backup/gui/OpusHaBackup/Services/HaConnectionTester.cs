using System.Net;
using System.Net.Http.Headers;

namespace OpusHaBackup.Services;

/// <summary>Checks address and token against the Home Assistant REST API.</summary>
public sealed class HaConnectionTester(IHttpClientFactory httpClientFactory)
{
    /// <summary>Name of the configured HTTP client.</summary>
    public const string ClientName = "home-assistant";

    /// <summary>Return null on success, otherwise a message for the user.</summary>
    public async Task<string?> TestAsync(Uri baseUrl, string token, CancellationToken cancellationToken)
    {
        using var client = httpClientFactory.CreateClient(ClientName);
        client.Timeout = TimeSpan.FromSeconds(15);
        using var request = new HttpRequestMessage(HttpMethod.Get, new Uri(baseUrl, "/api/config"));
        request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
        try
        {
            using var response = await client.SendAsync(request, cancellationToken).ConfigureAwait(false);
            return response.StatusCode switch
            {
                HttpStatusCode.OK => null,
                HttpStatusCode.Unauthorized => "Das Token wird abgelehnt. Bitte ein neues langlebiges Token anlegen.",
                _ => $"Home Assistant antwortet mit {(int)response.StatusCode} {response.ReasonPhrase}.",
            };
        }
        catch (HttpRequestException ex)
        {
            return $"Keine Verbindung zu {baseUrl}: {ex.Message}";
        }
        catch (TaskCanceledException) when (!cancellationToken.IsCancellationRequested)
        {
            return $"Keine Antwort von {baseUrl} (Zeitüberschreitung).";
        }
    }
}
