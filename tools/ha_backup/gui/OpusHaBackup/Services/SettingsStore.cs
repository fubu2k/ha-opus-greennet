using System.Text.Json;

namespace OpusHaBackup.Services;

/// <summary>Non-secret settings, kept as JSON in the user's data folder.</summary>
public sealed class AppSettings
{
    /// <summary>Address the window suggests while none is saved. The token is never sent there unasked.</summary>
    public const string SuggestedHaUrl = "http://homeassistant.local:8123";

    /// <summary>Home Assistant base address the saved token belongs to, or null while none is saved.</summary>
    public string? HaUrl { get; set; }

    /// <summary>Optional PEM file with an own root CA for HTTPS.</summary>
    public string? CaFile { get; set; }

    /// <summary>Home Assistant config folder (e.g. Samba share) to copy blueprint files from.</summary>
    public string? ConfigDir { get; set; }

    /// <summary>Folder where new backups are written.</summary>
    public string? BackupFolder { get; set; }

    /// <summary>Gateway address for the direct gateway backup, e.g. http://192.168.1.20:8080.</summary>
    public string? GatewayUrl { get; set; }

    /// <summary>SHA-256 fingerprint of a WebUI 2026 gateway's certificate (https only).</summary>
    public string? GatewayFingerprint { get; set; }
}

/// <summary>Loads and saves <see cref="AppSettings"/>.</summary>
public sealed class SettingsStore
{
    private static readonly JsonSerializerOptions JsonOptions = new() { WriteIndented = true };
    private readonly string _path = Path.Combine(AppPaths.DataFolder, "settings.json");

    /// <summary>Read the settings, or defaults when there are none.</summary>
    public AppSettings Load()
    {
        try
        {
            if (File.Exists(_path))
            {
                return JsonSerializer.Deserialize<AppSettings>(File.ReadAllText(_path)) ?? new AppSettings();
            }
        }
        catch (JsonException)
        {
            // A broken file falls back to defaults; it is rewritten on the next save.
        }
        catch (IOException)
        {
            // Same as above.
        }

        return new AppSettings();
    }

    /// <summary>Write the settings.</summary>
    public void Save(AppSettings settings)
    {
        Directory.CreateDirectory(AppPaths.DataFolder);
        File.WriteAllText(_path, JsonSerializer.Serialize(settings, JsonOptions));
    }
}
