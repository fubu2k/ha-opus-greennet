namespace OpusHaBackup.Services;

/// <summary>Folders the program reads and writes.</summary>
internal static class AppPaths
{
    /// <summary>Per-user data folder (settings and encrypted token).</summary>
    public static string DataFolder { get; } = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "OpusHaBackup");

    /// <summary>Default folder for backup files.</summary>
    public static string DefaultBackupFolder { get; } = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "OPUS-Sicherungen");
}
