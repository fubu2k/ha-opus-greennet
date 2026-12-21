using System.Runtime.InteropServices;

namespace OpusHaBackup.Services;

/// <summary>Win32 calls used for window styling.</summary>
internal static partial class NativeMethods
{
    /// <summary>DWMWA_USE_IMMERSIVE_DARK_MODE.</summary>
    internal const int DwmwaUseImmersiveDarkMode = 20;

    [LibraryImport("dwmapi.dll")]
    internal static partial int DwmSetWindowAttribute(nint hwnd, int attribute, ref int value, int size);
}
