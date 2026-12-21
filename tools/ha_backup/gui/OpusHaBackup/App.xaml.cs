using System.Windows;
using Microsoft.Extensions.DependencyInjection;
using OpusHaBackup.Services;

namespace OpusHaBackup;

/// <summary>Composition root: wires services and opens the main window.</summary>
public partial class App : Application
{
    private ServiceProvider? _services;

    /// <inheritdoc />
    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

        var services = new ServiceCollection();
        services.AddSingleton<SettingsStore>();
        services.AddSingleton<TokenStore>();
        services.AddSingleton<GatewayCredentialStore>();
        services.AddSingleton<CaTrust>();
        services.AddHttpClient(HaConnectionTester.ClientName)
            .ConfigurePrimaryHttpMessageHandler(sp => sp.GetRequiredService<CaTrust>().CreateHandler());
        services.AddSingleton<HaConnectionTester>();
        services.AddSingleton<BackupEngine>();
        services.AddSingleton<MainWindow>();
        _services = services.BuildServiceProvider();

        _services.GetRequiredService<MainWindow>().Show();
    }

    /// <inheritdoc />
    protected override void OnExit(ExitEventArgs e)
    {
        _services?.Dispose();
        base.OnExit(e);
    }
}
