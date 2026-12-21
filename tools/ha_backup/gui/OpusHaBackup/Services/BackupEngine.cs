using System.Diagnostics;
using System.Text;

namespace OpusHaBackup.Services;

/// <summary>Options for one run of the backup engine.</summary>
public sealed record EngineRun(
    Uri HaUrl,
    string Token,
    string? CaFile,
    IReadOnlyList<string> Arguments);

/// <summary>
/// Runs the backup engine (ha_integration_backup) as a child process. The token is
/// handed over in the child's environment only, never on the command line.
/// </summary>
public sealed class BackupEngine
{
    private const string EngineName = "ha_integration_backup";
    private readonly string _baseDirectory = AppContext.BaseDirectory;

    /// <summary>Describe which engine will be used, or null when none was found.</summary>
    public string? Describe() => FindEngine() is { } engine ? engine.Display : null;

    /// <summary>Run the engine; every output line goes to <paramref name="output"/>.</summary>
    public async Task<int> RunAsync(EngineRun run, Action<string> output, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(run);
        ArgumentNullException.ThrowIfNull(output);
        var engine = FindEngine() ?? throw new InvalidOperationException(
            "Die Sicherungs-Engine fehlt. Bitte das Programm vollständig entpacken.");

        var start = new ProcessStartInfo
        {
            FileName = engine.FileName,
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            RedirectStandardInput = true,
            CreateNoWindow = true,
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8,
            WorkingDirectory = _baseDirectory,
        };
        foreach (var argument in engine.PrefixArguments)
        {
            start.ArgumentList.Add(argument);
        }

        foreach (var argument in run.Arguments)
        {
            start.ArgumentList.Add(argument);
        }

        start.Environment["HA_URL"] = run.HaUrl.ToString().TrimEnd('/');
        start.Environment["HA_TOKEN"] = run.Token;
        start.Environment["PYTHONUTF8"] = "1";
        start.Environment["PYTHONIOENCODING"] = "utf-8";
        start.Environment["PYTHONUNBUFFERED"] = "1";
        if (!string.IsNullOrWhiteSpace(run.CaFile))
        {
            start.Environment["HA_CA_FILE"] = run.CaFile;
        }
        else
        {
            start.Environment.Remove("HA_CA_FILE");
        }

        using var process = new Process { StartInfo = start, EnableRaisingEvents = true };
        process.OutputDataReceived += (_, e) =>
        {
            if (e.Data is not null)
            {
                output(e.Data);
            }
        };
        process.ErrorDataReceived += (_, e) =>
        {
            if (e.Data is not null)
            {
                output(e.Data);
            }
        };

        if (!process.Start())
        {
            throw new InvalidOperationException("Die Sicherungs-Engine ließ sich nicht starten.");
        }

        process.StandardInput.Close();
        process.BeginOutputReadLine();
        process.BeginErrorReadLine();
        try
        {
            await process.WaitForExitAsync(cancellationToken).ConfigureAwait(false);
        }
        catch (OperationCanceledException)
        {
            process.Kill(entireProcessTree: true);
            throw;
        }

        return process.ExitCode;
    }

    private EngineLocation? FindEngine()
    {
        var baseDir = _baseDirectory;
        var exe = Path.Combine(baseDir, "engine", EngineName + ".exe");
        if (File.Exists(exe))
        {
            return new EngineLocation(exe, [], "eingebaute Engine");
        }

        var script = Path.Combine(baseDir, "engine", EngineName + ".py");
        if (!File.Exists(script))
        {
            return null;
        }

        var venvPython = Path.Combine(baseDir, "engine", ".venv", "Scripts", "python.exe");
        if (File.Exists(venvPython))
        {
            return new EngineLocation(venvPython, [script], "Python (eigene Umgebung)");
        }

        var launcher = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), "py.exe");
        return File.Exists(launcher)
            ? new EngineLocation(launcher, ["-3", script], "Python (py-Launcher)")
            : null;
    }

    private sealed record EngineLocation(string FileName, string[] PrefixArguments, string Display);
}
