using System;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using Windows.Security.Credentials.UI;

internal static class Program
{
    [DllImport("kernel32.dll")]
    private static extern IntPtr GetConsoleWindow();

    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();

    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern IntPtr CreateWindowExW(
        uint dwExStyle,
        string lpClassName,
        string lpWindowName,
        uint dwStyle,
        int x,
        int y,
        int nWidth,
        int nHeight,
        IntPtr hWndParent,
        IntPtr hMenu,
        IntPtr hInstance,
        IntPtr lpParam);

    [DllImport("user32.dll")]
    private static extern bool DestroyWindow(IntPtr hWnd);

    [DllImport("user32.dll")]
    private static extern bool SetForegroundWindow(IntPtr hWnd);

    private const uint WS_POPUP = 0x80000000;
    private const uint WS_EX_TOPMOST = 0x00000008;
    private const uint WS_EX_TOOLWINDOW = 0x00000080;

    private static IntPtr AcquireOwnerWindow(out bool shouldDestroy)
    {
        shouldDestroy = false;
        IntPtr hwnd = GetForegroundWindow();
        if (hwnd != IntPtr.Zero)
        {
            return hwnd;
        }
        hwnd = GetConsoleWindow();
        if (hwnd != IntPtr.Zero)
        {
            return hwnd;
        }
        // Background/tray invocation fallback: create a tiny hidden topmost owner window
        // so Windows Hello always has a valid HWND and surfaces properly.
        hwnd = CreateWindowExW(
            WS_EX_TOPMOST | WS_EX_TOOLWINDOW,
            "STATIC",
            "OpenJarvis Auth",
            WS_POPUP,
            0, 0, 1, 1,
            IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
        if (hwnd != IntPtr.Zero)
        {
            shouldDestroy = true;
            SetForegroundWindow(hwnd);
        }
        return hwnd;
    }

    private static async Task<int> Main(string[] args)
    {
        if (args.Length >= 1 && args[0] == "--check")
        {
            try
            {
                var availability = await UserConsentVerifier.CheckAvailabilityAsync();
                if (availability == UserConsentVerifierAvailability.Available)
                {
                    Console.WriteLine("AVAILABLE");
                    return 0;
                }
                Console.WriteLine(availability.ToString().ToUpperInvariant());
                return 2;
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"CHECK_ERROR: {ex.Message}");
                return 3;
            }
        }

        string message = "Verify your identity for OpenJarvis";
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (args[i] == "--prompt" && !string.IsNullOrWhiteSpace(args[i + 1]))
            {
                message = args[i + 1].Trim();
                break;
            }
        }

        bool destroyHwnd = false;
        IntPtr hwnd = AcquireOwnerWindow(out destroyHwnd);
        try
        {
            var availability = await UserConsentVerifier.CheckAvailabilityAsync();
            if (availability != UserConsentVerifierAvailability.Available)
            {
                Console.WriteLine(availability.ToString().ToUpperInvariant());
                return 2;
            }

            if (hwnd == IntPtr.Zero)
            {
                Console.WriteLine("NO_HWND");
                return 4;
            }

            var result = await UserConsentVerifierInterop.RequestVerificationForWindowAsync(
                hwnd,
                message);
            Console.WriteLine(result.ToString().ToUpperInvariant());
            return result == UserConsentVerificationResult.Verified ? 0 : 1;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"VERIFY_ERROR: {ex.Message}");
            return 5;
        }
        finally
        {
            if (destroyHwnd && hwnd != IntPtr.Zero)
            {
                DestroyWindow(hwnd);
            }
        }
    }
}
