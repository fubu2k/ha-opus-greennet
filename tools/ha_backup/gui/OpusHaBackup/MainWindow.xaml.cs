using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Windows.Controls;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
using Microsoft.Win32;
using OpusHaBackup.Services;

namespace OpusHaBackup;

/// <summary>The single window of the program.</summary>
public partial class MainWindow : Window, IDisposable
{
    private readonly SettingsStore _settingsStore;
    private readonly TokenStore _tokenStore;
    private readonly HaConnectionTester _tester;
    private readonly BackupEngine _engine;
    private readonly GatewayCredentialStore _gatewayCredentials;
    private const string GatewayMarker = "@gateway ";
    private const string Integration = "opus_greennet";
    private static readonly SolidColorBrush OkBrush = Freeze(new SolidColorBrush(Color.FromRgb(0x22, 0xC5, 0x5E)));
    private static readonly SolidColorBrush FailBrush = Freeze(new SolidColorBrush(Color.FromRgb(0xEF, 0x44, 0x44)));
    private static readonly SolidColorBrush PendingBrush = Freeze(new SolidColorBrush(Color.FromRgb(0xFB, 0xBF, 0x24)));
    private CancellationTokenSource? _running;
    private string? _checkedFile;
    private string? _checkedUrl;
    private List<string>? _checkedArguments;
    private string? _gatewayHost;
    private bool _gatewayConfigured;

    /// <summary>Create the window.</summary>
    public MainWindow(
        SettingsStore settingsStore,
        TokenStore tokenStore,
        HaConnectionTester tester,
        BackupEngine engine,
        GatewayCredentialStore gatewayCredentials)
    {
        _gatewayCredentials = gatewayCredentials;
        _settingsStore = settingsStore;
        _tokenStore = tokenStore;
        _tester = tester;
        _engine = engine;
        InitializeComponent();
        LoadSettings();
    }

    private void LoadSettings()
    {
        var settings = _settingsStore.Load();
        UrlBox.Text = settings.HaUrl ?? AppSettings.SuggestedHaUrl;
        CaBox.Text = settings.CaFile ?? string.Empty;
        FolderBox.Text = string.IsNullOrWhiteSpace(settings.BackupFolder) ? AppPaths.DefaultBackupFolder : settings.BackupFolder;
        ConfigDirBox.Text = settings.ConfigDir ?? string.Empty;
        GatewayUrlBox.Text = settings.GatewayUrl ?? string.Empty;
        GatewayFingerprintBox.Text = settings.GatewayFingerprint ?? string.Empty;
        GatewayUserBox.Text = _gatewayCredentials.Load()?.User ?? string.Empty;
        if (string.IsNullOrWhiteSpace(UrlBox.Text))
        {
            _ = DiscoverAsync(quiet: true);
        }
        else if (_tokenStore.HasToken)
        {
            // Show the gateway and its address right away (reads only).
            _ = RefreshGatewaysAsync();
        }
        SetConnection(_tokenStore.HasToken ? ConnectionState.Unknown : ConnectionState.Missing, _tokenStore.HasToken ? "Token gespeichert" : "Kein Token gespeichert");
        var engine = _engine.Describe();
        StatusText.Text = engine is null
            ? "Die Sicherungs-Engine fehlt. Bitte das Programm vollständig entpacken."
            : "Bereit.";
    }

    private AppSettings CurrentSettings()
    {
        // Start from the saved ones: the gateway fields are not part of this form.
        var settings = _settingsStore.Load();
        settings.HaUrl = UrlBox.Text.Trim();
        settings.CaFile = string.IsNullOrWhiteSpace(CaBox.Text) ? null : CaBox.Text.Trim();
        settings.ConfigDir = string.IsNullOrWhiteSpace(ConfigDirBox.Text) ? null : ConfigDirBox.Text.Trim();
        settings.BackupFolder = FolderBox.Text.Trim();
        return settings;
    }

    /// <summary>
    /// The address the engine may send the token to: only the saved one, and
    /// only while the boxes still show it. A typed or discovered address must
    /// go through "Speichern &amp; testen" first.
    /// </summary>
    private bool TryGetConnection(bool quiet, out Uri url, out string? caFile)
    {
        var saved = _settingsStore.Load();
        url = null!;
        caFile = saved.CaFile;
        var typedCa = string.IsNullOrWhiteSpace(CaBox.Text) ? null : CaBox.Text.Trim();
        if (!string.Equals(UrlBox.Text.Trim(), saved.HaUrl, StringComparison.OrdinalIgnoreCase)
            || !string.Equals(typedCa, saved.CaFile, StringComparison.OrdinalIgnoreCase))
        {
            if (!quiet)
            {
                ShowError("Adresse oder Zertifikat sind noch nicht gespeichert. Bitte erst unter 1. „Speichern & testen“ klicken.");
            }

            return false;
        }

        if (Uri.TryCreate(saved.HaUrl, UriKind.Absolute, out var parsed)
            && (parsed.Scheme == Uri.UriSchemeHttp || parsed.Scheme == Uri.UriSchemeHttps)
            && parsed.UserInfo.Length == 0)
        {
            url = parsed;
            return true;
        }

        if (!quiet)
        {
            ShowError("Bitte unter 1. eine gültige Adresse speichern, z. B. http://homeassistant.local:8123");
        }

        return false;
    }

    private void SaveLocalSettings()
    {
        // Only folders: address and certificate change through "Speichern & testen".
        var saved = _settingsStore.Load();
        saved.BackupFolder = FolderBox.Text.Trim();
        saved.ConfigDir = string.IsNullOrWhiteSpace(ConfigDirBox.Text) ? null : ConfigDirBox.Text.Trim();
        _settingsStore.Save(saved);
    }

    private bool TryGetUrl(out Uri url)
    {
        // No user info: "http://homeassistant.local@other.host" only looks familiar.
        if (Uri.TryCreate(UrlBox.Text.Trim(), UriKind.Absolute, out var parsed)
            && (parsed.Scheme == Uri.UriSchemeHttp || parsed.Scheme == Uri.UriSchemeHttps)
            && parsed.UserInfo.Length == 0)
        {
            url = parsed;
            return true;
        }

        url = null!;
        ShowError("Die Adresse muss mit http:// oder https:// beginnen und darf keinen Benutzernamen enthalten, z. B. http://homeassistant.local:8123");
        return false;
    }

    /// <summary>
    /// Whether the saved token belongs to this address: same scheme, host and port.
    /// A discovered address is not authenticated, any device in the network can offer one.
    /// </summary>
    private bool IsSavedOrigin(Uri url) =>
        Uri.TryCreate(_settingsStore.Load().HaUrl, UriKind.Absolute, out var saved)
        && Uri.Compare(url, saved, UriComponents.SchemeAndServer, UriFormat.UriEscaped, StringComparison.OrdinalIgnoreCase) == 0;

    /// <summary>Save address and token so that a failure never pairs a token with a foreign address.</summary>
    private bool TrySaveConnection(AppSettings settings, bool newOrigin, string newToken)
    {
        try
        {
            if (newOrigin)
            {
                _tokenStore.Delete();
            }

            _settingsStore.Save(settings);
            if (newToken.Length > 0)
            {
                _tokenStore.Save(newToken);
                TokenBox.Clear();
            }

            return true;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or CryptographicException)
        {
            SetConnection(ConnectionState.Failed, "Nicht gespeichert");
            ShowError($"Adresse und Token ließen sich nicht speichern: {ex.Message} Bitte Token noch einmal einfügen und speichern.");
            return false;
        }
    }

    private async void SaveConnection_Click(object sender, RoutedEventArgs e)
    {
        if (!TryGetUrl(out var url))
        {
            return;
        }

        ResetCheck();
        var settings = CurrentSettings();
        if (settings.CaFile is not null && !File.Exists(settings.CaFile))
        {
            ShowError("Die Zertifikatsdatei wurde nicht gefunden.");
            return;
        }

        var newToken = TokenBox.Password.Trim();
        var newOrigin = !IsSavedOrigin(url);
        if (newOrigin && newToken.Length == 0)
        {
            // Nothing is saved: otherwise a second click would send the old token.
            SetConnection(ConnectionState.Missing, "Bitte Token einfügen");
            if (_tokenStore.HasToken)
            {
                ShowError($"Für die Adresse {url.GetComponents(UriComponents.SchemeAndServer, UriFormat.UriEscaped)} ist noch kein Token gespeichert. "
                    + "Das vorhandene Token wird nicht dorthin geschickt. Wenn das wirklich dein Home Assistant ist, füge ein Token ein. "
                    + "Hast du das alte nicht mehr, lege in Home Assistant ein neues an.");
            }

            return;
        }

        if (!TrySaveConnection(settings, newOrigin, newToken))
        {
            return;
        }

        var token = _tokenStore.Load();
        if (token is null)
        {
            SetConnection(ConnectionState.Missing, "Bitte Token einfügen");
            return;
        }

        SaveConnectionButton.IsEnabled = false;
        SetConnection(ConnectionState.Unknown, "Teste Verbindung …");
        try
        {
            var problem = await _tester.TestAsync(url, token, CancellationToken.None);
            if (problem is null)
            {
                SetConnection(ConnectionState.Ok, "Verbunden");
                await RefreshGatewaysAsync();
            }
            else
            {
                SetConnection(ConnectionState.Failed, "Keine Verbindung");
                ShowError(problem);
            }
        }
        finally
        {
            SaveConnectionButton.IsEnabled = true;
        }
    }

    private async void Discover_Click(object sender, RoutedEventArgs e) => await DiscoverAsync(quiet: false);

    private async Task DiscoverAsync(bool quiet)
    {
        DiscoverButton.IsEnabled = false;
        StatusText.Text = "Suche Home Assistant im Netz …";
        try
        {
            var found = await HaDiscovery.FindAsync(TimeSpan.FromSeconds(3), CancellationToken.None);
            if (found.Count == 0)
            {
                StatusText.Text = "Bereit.";
                if (!quiet)
                {
                    ShowError("Kein Home Assistant gefunden. Liegt er in einem anderen Netz (VLAN), kommt die Suche (mDNS) "
                        + "oft nicht durch. Dann die Adresse bitte von Hand eintragen, z. B. http://192.168.1.10:8123");
                }

                return;
            }

            if (found.Count == 1)
            {
                UseDiscovered(found[0]);
                return;
            }

            StatusText.Text = $"{found.Count} Home-Assistant-Instanzen gefunden. Bitte eine auswählen.";
            var menu = new ContextMenu { PlacementTarget = DiscoverButton };
            foreach (var item in found)
            {
                var entry = new MenuItem { Header = $"{item.Name}  ({item.Url})" };
                entry.Click += (_, _) => UseDiscovered(item);
                menu.Items.Add(entry);
            }

            menu.IsOpen = true;
        }
        finally
        {
            DiscoverButton.IsEnabled = true;
        }
    }

    private void UseDiscovered(DiscoveredHa item)
    {
        // Only filled in: nothing connects until "Speichern & testen". Never open a
        // share on this host: Windows would send it the user's NTLM response.
        var address = item.Url.ToString().TrimEnd('/');
        if (!string.Equals(UrlBox.Text.Trim(), address, StringComparison.OrdinalIgnoreCase))
        {
            // A token pasted while the search ran was meant for the address shown then.
            TokenBox.Clear();
        }

        UrlBox.Text = address;
        StatusText.Text = $"Gefunden: {item.Name}. Jetzt Token einfügen und „Speichern & testen“.";
    }

    private async Task RefreshGatewaysAsync()
    {
        if (!TryGetConnection(quiet: true, out var url, out var caFile) || _tokenStore.Load() is not { } token)
        {
            return;
        }

        var gateways = new List<GatewayInfo>();
        int exitCode;
        try
        {
            exitCode = await _engine.RunAsync(
                new EngineRun(url, token, caFile, ["gateways", "--integration", Integration]),
                line =>
                {
                    if (line.StartsWith(GatewayMarker, StringComparison.Ordinal))
                    {
                        try
                        {
                            if (JsonSerializer.Deserialize<GatewayInfo>(line[GatewayMarker.Length..]) is { } info)
                            {
                                lock (gateways)
                                {
                                    gateways.Add(info);
                                }
                            }
                        }
                        catch (JsonException)
                        {
                            // Not ours: ignore.
                        }
                    }
                },
                CancellationToken.None);
        }
        catch (Exception ex) when (ex is InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            exitCode = -1;
        }

        if (exitCode != 0)
        {
            // Failed is not the same as "no gateway": offer nothing.
            _gatewayConfigured = false;
            _gatewayHost = null;
            GatewayPanel.Visibility = Visibility.Visible;
            AddGatewayButton.Visibility = Visibility.Collapsed;
            GatewayText.Text = "Gateway-Status unbekannt: Home Assistant hat die Abfrage nicht beantwortet. Verbindung unter 1. testen.";
            return;
        }

        ShowGateways(gateways);
    }

    private void ShowGateways(List<GatewayInfo> gateways)
    {
        var configured = gateways.Where(g => g.Kind == "entry").ToList();
        var discovered = gateways.Where(g => g.Kind == "discovered" && !string.IsNullOrEmpty(g.Host)).ToList();
        _gatewayConfigured = configured.Count > 0;
        _gatewayHost = discovered.FirstOrDefault()?.Host;
        GatewayPanel.Visibility = Visibility.Visible;
        AddGatewayButton.Visibility = _gatewayConfigured ? Visibility.Collapsed : Visibility.Visible;
        if (_gatewayConfigured && GatewayUrlBox.Text.Trim().Length == 0
            && configured.FirstOrDefault(g => !string.IsNullOrWhiteSpace(g.Host))?.Host is { } host)
        {
            // Suggest the address Home Assistant uses; older gateways listen on 8080.
            GatewayUrlBox.Text = host.Contains(':', StringComparison.Ordinal) ? $"http://{host}" : $"http://{host}:8080";
        }

        if (_gatewayConfigured)
        {
            GatewayText.Text = string.Join(
                "\n",
                configured.Select(g => $"OPUS-Gateway „{g.Title}“ unter {g.Host ?? "unbekannter Adresse"}"));
        }
        else if (_gatewayHost is not null)
        {
            GatewayText.Text = $"Noch kein OPUS-Gateway eingerichtet. Home Assistant hat eins unter {_gatewayHost} gefunden.";
        }
        else
        {
            GatewayText.Text = "Noch kein OPUS-Gateway eingerichtet und keins im Netz gefunden.";
        }
    }

    private void AddGateway_Click(object sender, RoutedEventArgs e)
    {
        if (!TryGetConnection(quiet: false, out var url, out _))
        {
            return;
        }

        // A discovered gateway waits under "Entdeckt" with its address filled in;
        // otherwise the dialog starts empty and the address is in the clipboard.
        var path = _gatewayHost is null
            ? $"_my_redirect/config_flow_start?domain={Integration}"
            : "config/integrations/dashboard";
        var copied = _gatewayHost is not null && TrySetClipboard(_gatewayHost);

        Process.Start(new ProcessStartInfo(new Uri(url, path).ToString()) { UseShellExecute = true })?.Dispose();
        StatusText.Text = _gatewayHost is null
            ? "Home Assistant ist offen. Adresse und Passwort des Gateways dort eintragen."
            : copied
                ? $"Home Assistant ist offen. Die Adresse {_gatewayHost} liegt in der Zwischenablage; das Passwort gibst du dort ein."
                : $"Home Assistant ist offen. Gateway-Adresse: {_gatewayHost}; das Passwort gibst du dort ein.";
    }

    private async void Compare_Click(object sender, RoutedEventArgs e)
    {
        var file = FileBox.Text.Trim();
        if (!File.Exists(file))
        {
            ShowError("Bitte eine Sicherungsdatei auswählen.");
            return;
        }

        var arguments = new List<string> { "compare", file };
        var configDir = ConfigDirBox.Text.Trim();
        if (configDir.Length > 0 && await DirectoryExistsAsync(Path.Combine(configDir, "blueprints"), TimeSpan.FromSeconds(10)))
        {
            arguments.Add("--config-dir");
            arguments.Add(configDir);
        }

        var exitCode = await RunEngineAsync(arguments, "Vergleiche (ändert nichts) …");
        if (exitCode == 0)
        {
            StatusText.Text = "Vergleich fertig. Die Unterschiede stehen unten im Protokoll.";
        }
    }

    private void ForgetToken_Click(object sender, RoutedEventArgs e)
    {
        _tokenStore.Delete();
        SetConnection(ConnectionState.Missing, "Token gelöscht");
    }

    private void PickCa_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFileDialog { Filter = "Zertifikat (*.pem;*.crt;*.cer)|*.pem;*.crt;*.cer|Alle Dateien|*.*" };
        if (dialog.ShowDialog(this) == true)
        {
            CaBox.Text = dialog.FileName;
        }
    }

    private void PickFolder_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFolderDialog { InitialDirectory = FolderBox.Text };
        if (dialog.ShowDialog(this) == true)
        {
            FolderBox.Text = dialog.FolderName;
            SaveLocalSettings();
        }
    }

    private void PickConfigDir_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFolderDialog();
        if (dialog.ShowDialog(this) == true)
        {
            ConfigDirBox.Text = dialog.FolderName;
            SaveLocalSettings();
        }
    }

    private static async Task<bool> DirectoryExistsAsync(string path, TimeSpan timeout)
    {
        try
        {
            // An unreachable host can block a UNC lookup for many seconds: never on the UI thread.
            return await Task.Run(() => Directory.Exists(path)).WaitAsync(timeout);
        }
        catch (TimeoutException)
        {
            return false;
        }
    }

    private void OpenFolder_Click(object sender, RoutedEventArgs e)
    {
        var folder = FolderBox.Text.Trim();
        Directory.CreateDirectory(folder);
        Process.Start(new ProcessStartInfo { FileName = folder, UseShellExecute = true })?.Dispose();
    }

    private void PickFile_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFileDialog
        {
            Filter = "Sicherung (*.json)|*.json",
            InitialDirectory = Directory.Exists(FolderBox.Text) ? FolderBox.Text : null,
        };
        if (dialog.ShowDialog(this) == true)
        {
            FileBox.Text = dialog.FileName;
        }
    }

    private void FileBox_TextChanged(object sender, System.Windows.Controls.TextChangedEventArgs e) => ResetCheck();

    private void OverwriteBox_Changed(object sender, RoutedEventArgs e) => ResetCheck();

    // The folder decides which blueprints are compared, so a check is only good for one.
    private void ConfigDirBox_TextChanged(object sender, System.Windows.Controls.TextChangedEventArgs e) => ResetCheck();

    private void ResetCheck()
    {
        _checkedFile = null;
        _checkedUrl = null;
        if (RestoreButton is not null)
        {
            RestoreButton.IsEnabled = false;
        }
    }

    private async void Backup_Click(object sender, RoutedEventArgs e)
    {
        var folder = FolderBox.Text.Trim();
        if (folder.Length == 0)
        {
            ShowError("Bitte einen Speicherort wählen.");
            return;
        }

        try
        {
            Directory.CreateDirectory(folder);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ArgumentException or NotSupportedException)
        {
            ShowError($"Der Speicherort lässt sich nicht anlegen: {ex.Message}");
            return;
        }

        SaveLocalSettings();
        string? note = null;
        var file = Path.Combine(folder, $"opus-sicherung-{DateTime.Now:yyyy-MM-dd_HH-mm-ss}.json");
        var arguments = new List<string> { "backup", "-o", file };
        if (EverythingBox.IsChecked == true)
        {
            arguments.Add("--everything");
        }

        var configDir = ConfigDirBox.Text.Trim();
        if (configDir.Length > 0)
        {
            if (await DirectoryExistsAsync(Path.Combine(configDir, "blueprints"), TimeSpan.FromSeconds(10)))
            {
                arguments.Add("--config-dir");
                arguments.Add(configDir);
            }
            else
            {
                note = $"Hinweis: In {configDir} gibt es keinen Ordner „blueprints“ (oder er antwortet nicht). Blueprints werden über ihre Quell-Adresse geladen.";
            }
        }

        var exitCode = await RunEngineAsync(arguments, "Sichere …", note);
        if (exitCode == 0)
        {
            FileBox.Text = file;
            StatusText.Text = $"Sicherung gespeichert: {file}";
        }
    }

    private async void GatewayBackup_Click(object sender, RoutedEventArgs e)
    {
        var folder = FolderBox.Text.Trim();
        if (folder.Length == 0)
        {
            ShowError("Bitte einen Speicherort wählen.");
            return;
        }

        var gatewayUrl = GatewayUrlBox.Text.Trim().TrimEnd('/');
        if (!Uri.TryCreate(gatewayUrl, UriKind.Absolute, out var parsed)
            || (parsed.Scheme != Uri.UriSchemeHttp && parsed.Scheme != Uri.UriSchemeHttps)
            || parsed.AbsolutePath != "/" || parsed.Query.Length > 0 || parsed.UserInfo.Length > 0)
        {
            ShowError("Die Gateway-Adresse muss so aussehen: http://192.168.1.20:8080 oder https://192.168.1.20");
            return;
        }

        var fingerprint = GatewayFingerprintBox.Text.Trim();
        var user = GatewayUserBox.Text.Trim();
        var password = GatewayPasswordBox.Password;
        if (password.Length == 0 && _gatewayCredentials.Load() is { } saved && saved.User == user)
        {
            password = saved.Password;
        }

        if (parsed.Scheme == Uri.UriSchemeHttps && (user.Length == 0 || password.Length == 0))
        {
            ShowError("Für ein Gateway mit WebUI 2026 bitte Benutzer und Passwort eintragen.");
            return;
        }

        try
        {
            Directory.CreateDirectory(folder);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ArgumentException or NotSupportedException)
        {
            ShowError($"Der Speicherort lässt sich nicht anlegen: {ex.Message}");
            return;
        }

        SaveLocalSettings();
        var settings = _settingsStore.Load();
        settings.GatewayUrl = gatewayUrl;
        settings.GatewayFingerprint = fingerprint.Length == 0 ? null : fingerprint;
        _settingsStore.Save(settings);
        if (user.Length > 0 || password.Length > 0)
        {
            _gatewayCredentials.Save(new GatewayCredentials(user, password));
        }

        GatewayPasswordBox.Clear();
        var environment = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["GW_URL"] = gatewayUrl,
            ["GW_USER"] = user,
            ["GW_PASSWORD"] = password,
        };
        if (fingerprint.Length > 0)
        {
            environment["GW_FINGERPRINT"] = fingerprint;
        }

        var file = Path.Combine(folder, $"opus-gateway-{DateTime.Now:yyyy-MM-dd_HH-mm-ss}.ogwb");
        var arguments = new List<string> { "gateway", "backup", "-o", file };
        if (GatewayRadioBox.IsChecked == true)
        {
            arguments.Add("--radio");
        }

        var exitCode = await RunEngineAsync(arguments, "Lese das Gateway (ändert nichts) …", gatewayEnvironment: environment);
        if (exitCode is 0 or 3 && File.Exists(file))
        {
            StatusText.Text = exitCode == 0
                ? $"Gateway gesichert: {file}"
                : $"Gateway gesichert, einzelne Abfragen fehlten (siehe Protokoll): {file}";
        }
    }

    private async void Check_Click(object sender, RoutedEventArgs e)
    {
        var file = FileBox.Text.Trim();
        if (!File.Exists(file))
        {
            ShowError("Bitte eine Sicherungsdatei auswählen.");
            return;
        }

        // Kept as run: a box changed during the check must not count as checked.
        var arguments = RestoreArguments(file, apply: false);
        var exitCode = await RunEngineAsync(arguments, "Prüfe (ändert nichts) …");
        if (!_gatewayConfigured)
        {
            await RefreshGatewaysAsync();
        }

        if (exitCode == 0)
        {
            _checkedFile = file;
            _checkedArguments = arguments;
            _checkedUrl = _settingsStore.Load().HaUrl;
            RestoreButton.IsEnabled = true;
            StatusText.Text = "Prüfung fertig. Wenn die Liste passt: „2. Wiederherstellen“.";
        }
    }

    private async void Restore_Click(object sender, RoutedEventArgs e)
    {
        var file = FileBox.Text.Trim();
        if (_checkedFile is null
            || _checkedArguments is null
            || !_checkedArguments.SequenceEqual(RestoreArguments(file, apply: false))
            || !string.Equals(_checkedFile, file, StringComparison.OrdinalIgnoreCase)
            || !string.Equals(_checkedUrl, _settingsStore.Load().HaUrl, StringComparison.OrdinalIgnoreCase)
            || !TryGetConnection(quiet: true, out _, out _))
        {
            ResetCheck();
            ShowError("Bitte die Datei zuerst prüfen.");
            return;
        }

        var answer = MessageBox.Show(
            this,
            "Die geprüften Änderungen werden jetzt in Home Assistant geschrieben.\n\n"
            + "Tipp: Vorher in Home Assistant unter Einstellungen → System → Backups ein Backup anlegen.\n\nFortfahren?",
            "Wiederherstellen",
            MessageBoxButton.YesNo,
            MessageBoxImage.Warning,
            MessageBoxResult.No);
        if (answer != MessageBoxResult.Yes)
        {
            return;
        }

        var exitCode = await RunEngineAsync(RestoreArguments(file, apply: true), "Stelle wieder her …");
        RestoreButton.IsEnabled = false;
        _checkedFile = null;
        if (exitCode == 0)
        {
            StatusText.Text = "Wiederherstellung fertig. Die Zusammenfassung steht unten im Protokoll.";
        }
    }

    private List<string> RestoreArguments(string file, bool apply)
    {
        var arguments = new List<string> { "restore", file };
        if (apply)
        {
            arguments.Add("--apply");
        }

        if (OverwriteBox.IsChecked == true)
        {
            arguments.Add("--overwrite");
        }

        var configDir = ConfigDirBox.Text.Trim();
        if (configDir.Length > 0)
        {
            // Lets the engine compare blueprints before it overwrites them.
            arguments.Add("--config-dir");
            arguments.Add(configDir);
        }

        return arguments;
    }

    private async Task<int> RunEngineAsync(
        IReadOnlyList<string> arguments,
        string busyText,
        string? note = null,
        IReadOnlyDictionary<string, string>? gatewayEnvironment = null)
    {
        Uri? url = null;
        string? caFile = null;
        var token = string.Empty;
        if (gatewayEnvironment is null)
        {
            // Everything but the gateway backup talks to Home Assistant.
            if (!TryGetConnection(quiet: false, out var haUrl, out caFile))
            {
                return -1;
            }

            if (_tokenStore.Load() is not { } savedToken)
            {
                ShowError("Bitte zuerst unter 1. das Zugriffstoken einfügen und speichern.");
                return -1;
            }

            url = haUrl;
            token = savedToken;
        }

        SetBusy(true, busyText);
        LogBox.Clear();
        if (note is not null)
        {
            AppendLog(note);
        }

        using var cancellation = new CancellationTokenSource();
        _running = cancellation;
        try
        {
            var exitCode = await _engine.RunAsync(
                new EngineRun(url, token, caFile, arguments, gatewayEnvironment),
                line =>
                {
                    if (!line.StartsWith(GatewayMarker, StringComparison.Ordinal))
                    {
                        Dispatcher.BeginInvoke(() => AppendLog(line));
                    }
                },
                cancellation.Token);
            await Dispatcher.InvokeAsync(() => { });
            StatusText.Text = exitCode == 0
                ? "Fertig."
                : "Fertig, aber mit Fehlern. Details stehen im Protokoll.";
            return exitCode;
        }
        catch (OperationCanceledException)
        {
            StatusText.Text = "Abgebrochen.";
            return -1;
        }
        catch (InvalidOperationException ex)
        {
            ShowError(ex.Message);
            return -1;
        }
        catch (System.ComponentModel.Win32Exception ex)
        {
            ShowError($"Die Sicherungs-Engine ließ sich nicht starten: {ex.Message}");
            return -1;
        }
        finally
        {
            _running = null;
            SetBusy(false, null);
        }
    }

    private void AppendLog(string line)
    {
        LogBox.AppendText(line + Environment.NewLine);
        LogBox.ScrollToEnd();
    }

    private void SetBusy(bool busy, string? text)
    {
        Busy.IsIndeterminate = busy;
        BackupButton.IsEnabled = !busy;
        GatewayBackupButton.IsEnabled = !busy;
        CheckButton.IsEnabled = !busy;
        CompareButton.IsEnabled = !busy;
        SaveConnectionButton.IsEnabled = !busy;
        CancelButton.IsEnabled = busy;
        if (busy)
        {
            RestoreButton.IsEnabled = false;
        }

        if (text is not null)
        {
            StatusText.Text = text;
        }
    }

    private void Cancel_Click(object sender, RoutedEventArgs e) => _running?.Cancel();

    private void CopyLog_Click(object sender, RoutedEventArgs e)
    {
        if (!TrySetClipboard(LogBox.Text))
        {
            StatusText.Text = "Die Zwischenablage ist gerade belegt. Bitte gleich noch einmal versuchen.";
        }
    }

    private static bool TrySetClipboard(string text)
    {
        try
        {
            Clipboard.SetText(text);
            return true;
        }
        catch (System.Runtime.InteropServices.ExternalException)
        {
            // Another program holds the clipboard open.
            return false;
        }
    }

    /// <inheritdoc />
    public void Dispose()
    {
        _running?.Cancel();
        _running = null;
        GC.SuppressFinalize(this);
    }

    /// <inheritdoc />
    protected override void OnClosed(EventArgs e)
    {
        Dispose();
        base.OnClosed(e);
    }

    private void SetConnection(ConnectionState state, string text)
    {
        ConnectionStatus.Text = text;
        ConnectionStatus.ToolTip = text;
        StatusDot.Fill = state switch
        {
            ConnectionState.Ok => OkBrush,
            ConnectionState.Failed => FailBrush,
            ConnectionState.Missing => FailBrush,
            _ => PendingBrush,
        };
    }

    /// <inheritdoc />
    protected override void OnSourceInitialized(EventArgs e)
    {
        base.OnSourceInitialized(e);
        // Dark title bar to match the window (Windows 10 20H1 and later; ignored elsewhere).
        var handle = new WindowInteropHelper(this).Handle;
        var enabled = 1;
        _ = NativeMethods.DwmSetWindowAttribute(handle, NativeMethods.DwmwaUseImmersiveDarkMode, ref enabled, sizeof(int));
    }

    private void ShowError(string message) =>
        MessageBox.Show(this, message, "Hinweis", MessageBoxButton.OK, MessageBoxImage.Information);

    private static SolidColorBrush Freeze(SolidColorBrush brush)
    {
        brush.Freeze();
        return brush;
    }

    private enum ConnectionState
    {
        Unknown,
        Ok,
        Failed,
        Missing,
    }
}

/// <summary>One "@gateway" line of the engine.</summary>
internal sealed record GatewayInfo(
    [property: JsonPropertyName("kind")] string Kind,
    [property: JsonPropertyName("title")] string? Title,
    [property: JsonPropertyName("state")] string? State,
    [property: JsonPropertyName("host")] string? Host);
