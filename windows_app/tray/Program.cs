using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace AuraTray;

internal static class Program
{
    private const string MutexName = @"Local\AURA_Local_Assistant_Tray_SingleInstance";
    private const string ServerBase = "http://127.0.0.1:8000";
    private const string OllamaBase = "http://127.0.0.1:11434";

    [DllImport("user32.dll", CharSet = CharSet.Auto)]
    private static extern bool DestroyIcon(IntPtr handle);

    [STAThread]
    private static int Main(string[] args)
    {
        bool checkMode = args.Any(a => string.Equals(a, "--check", StringComparison.OrdinalIgnoreCase));
        bool background = args.Any(a => string.Equals(a, "--background", StringComparison.OrdinalIgnoreCase));
        bool noBrowser = args.Any(a => string.Equals(a, "--no-browser", StringComparison.OrdinalIgnoreCase));
        string? explicitRoot = ReadArgValue(args, "--repo-root");

        string? repoRoot = ResolveRepoRoot(explicitRoot);
        string? browserExe = FindAppBrowser();

        if (checkMode)
        {
            string jarvisPath = repoRoot is null ? "" : Path.Combine(repoRoot, ".venv", "Scripts", "jarvis.exe");
            bool ok = repoRoot is not null && File.Exists(jarvisPath);
            Console.WriteLine(ok
                ? $"OK repo={repoRoot} jarvis={jarvisPath} browser={browserExe ?? "default"}"
                : $"MISSING repo={repoRoot ?? "<not found>"} jarvis={jarvisPath}");
            return ok ? 0 : 1;
        }

        using var mutex = new Mutex(true, MutexName, out bool isFirst);
        if (!isFirst)
        {
            // Another AURA tray instance is already running — just open the standalone window.
            if (!noBrowser)
            {
                OpenStandaloneWindow(ServerBase, browserExe);
            }
            return 0;
        }

        if (repoRoot is null)
        {
            MessageBox.Show(
                "Could not locate OpenJarvis repo root (.venv\\Scripts\\jarvis.exe).\nPass --repo-root <path> or re-run install-aura-startup.ps1.",
                "AURA Local Assistant",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
            return 1;
        }

        ApplicationConfiguration.Initialize();
        using var context = new AuraTrayContext(repoRoot, browserExe, openWindowOnReady: !background && !noBrowser);
        Application.Run(context);
        return 0;
    }

    private static string? ReadArgValue(string[] args, string flag)
    {
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (string.Equals(args[i], flag, StringComparison.OrdinalIgnoreCase))
            {
                return args[i + 1];
            }
        }
        return null;
    }

    private static string? ResolveRepoRoot(string? explicitRoot)
    {
        if (!string.IsNullOrWhiteSpace(explicitRoot))
        {
            string full = Path.GetFullPath(explicitRoot);
            if (File.Exists(Path.Combine(full, ".venv", "Scripts", "jarvis.exe")))
                return full;
        }

        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        for (int i = 0; i < 8 && dir is not null; i++)
        {
            if (File.Exists(Path.Combine(dir.FullName, ".venv", "Scripts", "jarvis.exe")))
                return dir.FullName;
            dir = dir.Parent;
        }
        return null;
    }

    internal static string? FindAppBrowser()
    {
        string[] candidates =
        {
            @"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            @"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            @"C:\Program Files\Google\Chrome\Application\chrome.exe",
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Google\Chrome\Application\chrome.exe"),
        };
        return candidates.FirstOrDefault(File.Exists);
    }

    internal static void OpenStandaloneWindow(string url, string? browserExe)
    {
        try
        {
            if (browserExe is not null)
            {
                var psi = new ProcessStartInfo
                {
                    FileName = browserExe,
                    Arguments = $"--app={url} --window-size=1440,900",
                    UseShellExecute = false,
                    CreateNoWindow = true,
                };
                Process.Start(psi);
                return;
            }
            Process.Start(new ProcessStartInfo { FileName = url, UseShellExecute = true });
        }
        catch
        {
            // Swallow launch error silently; user can retry from tray menu.
        }
    }

    internal static (Icon icon, IntPtr handle) CreateAuraIcon()
    {
        using var bmp = new Bitmap(32, 32);
        using var g = Graphics.FromImage(bmp);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.Clear(Color.Transparent);

        // Deep obsidian circular tile
        using (var bgBrush = new SolidBrush(Color.FromArgb(255, 8, 11, 20)))
        {
            g.FillEllipse(bgBrush, 1, 1, 30, 30);
        }

        // Subtle cyan-to-violet ring
        using (var ringBrush = new LinearGradientBrush(
            new Rectangle(1, 1, 30, 30),
            Color.FromArgb(255, 34, 211, 238),
            Color.FromArgb(255, 168, 85, 247),
            LinearGradientMode.ForwardDiagonal))
        using (var ringPen = new Pen(ringBrush, 2.2f))
        {
            g.DrawEllipse(ringPen, 2, 2, 28, 28);
        }

        // Waveform bars matching AURA brand mark
        int[] heights = { 6, 12, 18, 10, 14, 7 };
        Color[] colors =
        {
            Color.FromArgb(255, 34, 211, 238),
            Color.FromArgb(255, 56, 189, 248),
            Color.FromArgb(255, 59, 130, 246),
            Color.FromArgb(255, 99, 102, 241),
            Color.FromArgb(255, 139, 92, 246),
            Color.FromArgb(255, 168, 85, 247),
        };
        int startX = 7;
        for (int i = 0; i < heights.Length; i++)
        {
            int h = heights[i];
            int y = (32 - h) / 2;
            using var barBrush = new SolidBrush(colors[i]);
            g.FillRectangle(barBrush, startX + i * 3, y, 2, h);
        }

        IntPtr hIcon = bmp.GetHicon();
        return (Icon.FromHandle(hIcon), hIcon);
    }

    internal static void ReleaseIconHandle(IntPtr handle)
    {
        if (handle != IntPtr.Zero)
        {
            DestroyIcon(handle);
        }
    }

    internal static async Task<bool> ProbeUrlAsync(HttpClient http, string url)
    {
        try
        {
            using var resp = await http.GetAsync(url);
            return resp.IsSuccessStatusCode;
        }
        catch
        {
            return false;
        }
    }

    internal sealed class AuraTrayContext : ApplicationContext
    {
        private readonly string _repoRoot;
        private readonly string? _browserExe;
        private readonly string _logDir;
        private readonly string _logPath;
        private readonly HttpClient _http;
        private readonly NotifyIcon _trayIcon;
        private readonly Icon _icon;
        private readonly IntPtr _iconHandle;
        private readonly ToolStripMenuItem _statusItem;
        private readonly System.Windows.Forms.Timer _pollTimer;
        private readonly object _logLock = new();

        private Process? _backendProc;
        private bool _backendOwned;
        private bool _shuttingDown;

        public AuraTrayContext(string repoRoot, string? browserExe, bool openWindowOnReady)
        {
            _repoRoot = repoRoot;
            _browserExe = browserExe;
            _logDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                ".openjarvis",
                "logs");
            Directory.CreateDirectory(_logDir);
            _logPath = Path.Combine(_logDir, "backend.log");

            _http = new HttpClient { Timeout = TimeSpan.FromSeconds(2) };
            (_icon, _iconHandle) = CreateAuraIcon();

            _statusItem = new ToolStripMenuItem("Status: Starting...") { Enabled = false };
            var menu = new ContextMenuStrip();
            menu.Items.Add(new ToolStripMenuItem("Open AURA", null, (_, _) => OpenStandaloneWindow(ServerBase, _browserExe))
            {
                Font = new Font(menu.Font, FontStyle.Bold),
            });
            menu.Items.Add(_statusItem);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Assistant", null, (_, _) => OpenStandaloneWindow($"{ServerBase}/assistant", _browserExe));
            menu.Items.Add("Tasks", null, (_, _) => OpenStandaloneWindow($"{ServerBase}/tasks", _browserExe));
            menu.Items.Add("Activity Log", null, (_, _) => OpenStandaloneWindow($"{ServerBase}/audit", _browserExe));
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Restart Backend", null, async (_, _) => await RestartBackendAsync());
            menu.Items.Add("Open Backend Log", null, (_, _) => OpenLogFile());
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Quit AURA (Stop Backend)", null, (_, _) => ShutdownAndExit());

            _trayIcon = new NotifyIcon
            {
                Icon = _icon,
                Text = "AURA Local Assistant — Starting...",
                ContextMenuStrip = menu,
                Visible = true,
            };
            _trayIcon.DoubleClick += (_, _) => OpenStandaloneWindow(ServerBase, _browserExe);

            _pollTimer = new System.Windows.Forms.Timer { Interval = 15000 };
            _pollTimer.Tick += async (_, _) => await RefreshStatusAsync();
            _pollTimer.Start();

            _ = BootstrapAsync(openWindowOnReady);
        }

        private async Task BootstrapAsync(bool openWindowOnReady)
        {
            UpdateStatusText("Status: Waiting for Ollama...");
            bool ollamaUp = await WaitForOllamaAsync(maxSeconds: 60);
            if (!ollamaUp)
            {
                AppendLog("[AuraTray] Warning: Ollama did not respond within 60s; attempting backend start anyway.");
            }

            bool backendUp = await ProbeUrlAsync(_http, $"{ServerBase}/health");
            if (!backendUp)
            {
                UpdateStatusText("Status: Starting backend...");
                StartBackend();
                for (int i = 0; i < 90 && !_shuttingDown; i++)
                {
                    await Task.Delay(500);
                    if (await ProbeUrlAsync(_http, $"{ServerBase}/health"))
                    {
                        backendUp = true;
                        break;
                    }
                }
            }

            await RefreshStatusAsync();
            if (backendUp)
            {
                _trayIcon.ShowBalloonTip(
                    2500,
                    "AURA is ready",
                    "Local backend and AI assistant are running on 127.0.0.1:8000.",
                    ToolTipIcon.Info);
                if (openWindowOnReady)
                {
                    OpenStandaloneWindow(ServerBase, _browserExe);
                }
            }
            else
            {
                _trayIcon.ShowBalloonTip(
                    4000,
                    "AURA startup delayed",
                    "Check %USERPROFILE%\\.openjarvis\\logs\\backend.log from the tray menu.",
                    ToolTipIcon.Warning);
            }
        }

        private async Task<bool> WaitForOllamaAsync(int maxSeconds)
        {
            if (await ProbeUrlAsync(_http, $"{OllamaBase}/api/tags"))
                return true;

            EnsureOllamaRunning();
            for (int i = 0; i < maxSeconds && !_shuttingDown; i++)
            {
                await Task.Delay(1000);
                if (await ProbeUrlAsync(_http, $"{OllamaBase}/api/tags"))
                {
                    AppendLog($"[AuraTray] Ollama ready after {i + 1}s.");
                    return true;
                }
            }
            return false;
        }

        private void EnsureOllamaRunning()
        {
            try
            {
                if (Process.GetProcessesByName("ollama").Length > 0)
                    return;

                string ollamaApp = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    @"Programs\Ollama\ollama app.exe");
                if (File.Exists(ollamaApp))
                {
                    Process.Start(new ProcessStartInfo
                    {
                        FileName = ollamaApp,
                        UseShellExecute = false,
                        CreateNoWindow = true,
                    });
                }
            }
            catch (Exception ex)
            {
                AppendLog($"[AuraTray] Could not start Ollama: {ex.Message}");
            }
        }

        private void StartBackend()
        {
            try
            {
                string jarvisExe = Path.Combine(_repoRoot, ".venv", "Scripts", "jarvis.exe");
                if (!File.Exists(jarvisExe))
                {
                    AppendLog($"[AuraTray] Missing jarvis.exe at {jarvisExe}");
                    return;
                }

                var psi = new ProcessStartInfo
                {
                    FileName = jarvisExe,
                    Arguments = "serve --host 127.0.0.1 --port 8000",
                    WorkingDirectory = _repoRoot,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                };
                psi.Environment["JARVIS_NUM_CTX"] = "4096";

                var proc = new Process { StartInfo = psi, EnableRaisingEvents = true };
                proc.OutputDataReceived += (_, e) => { if (e.Data is not null) AppendLog(e.Data); };
                proc.ErrorDataReceived += (_, e) => { if (e.Data is not null) AppendLog($"[stderr] {e.Data}"); };
                proc.Start();
                proc.BeginOutputReadLine();
                proc.BeginErrorReadLine();

                _backendProc = proc;
                _backendOwned = true;
                AppendLog($"[AuraTray] Started jarvis serve (PID {proc.Id})");
            }
            catch (Exception ex)
            {
                AppendLog($"[AuraTray] Failed to start backend: {ex.Message}");
            }
        }

        private void StopOwnedBackend()
        {
            if (!_backendOwned || _backendProc is null)
                return;
            try
            {
                if (!_backendProc.HasExited)
                {
                    _backendProc.Kill(entireProcessTree: true);
                    _backendProc.WaitForExit(4000);
                    AppendLog("[AuraTray] Stopped managed backend cleanly.");
                }
            }
            catch (Exception ex)
            {
                AppendLog($"[AuraTray] Backend stop warning: {ex.Message}");
            }
            finally
            {
                _backendProc.Dispose();
                _backendProc = null;
                _backendOwned = false;
            }
        }

        private async Task RestartBackendAsync()
        {
            UpdateStatusText("Status: Restarting backend...");
            StopOwnedBackend();
            await WaitForOllamaAsync(maxSeconds: 30);
            await Task.Delay(400);
            if (!await ProbeUrlAsync(_http, $"{ServerBase}/health"))
            {
                StartBackend();
                for (int i = 0; i < 90; i++)
                {
                    await Task.Delay(500);
                    if (await ProbeUrlAsync(_http, $"{ServerBase}/health"))
                        break;
                }
            }
            await RefreshStatusAsync();
        }

        private async Task RefreshStatusAsync()
        {
            if (_shuttingDown) return;
            bool backendOk = await ProbeUrlAsync(_http, $"{ServerBase}/health");
            bool ollamaOk = await ProbeUrlAsync(_http, $"{OllamaBase}/api/tags");
            string text = $"Status: Backend {(backendOk ? "Online" : "Offline")} · Ollama {(ollamaOk ? "Ready" : "Starting")}";
            UpdateStatusText(text);
        }

        private void UpdateStatusText(string text)
        {
            try
            {
                _statusItem.Text = text;
                _trayIcon.Text = text.Length > 63 ? text[..63] : text;
            }
            catch
            {
                // Ignore if UI disposed during exit.
            }
        }

        private void AppendLog(string line)
        {
            lock (_logLock)
            {
                try
                {
                    File.AppendAllText(_logPath, $"{DateTime.Now:yyyy-MM-dd HH:mm:ss} {line}{Environment.NewLine}");
                }
                catch
                {
                    // Avoid crashing tray app on log contention.
                }
            }
        }

        private void OpenLogFile()
        {
            try
            {
                if (!File.Exists(_logPath))
                    File.WriteAllText(_logPath, "");
                Process.Start(new ProcessStartInfo { FileName = _logPath, UseShellExecute = true });
            }
            catch
            {
                // Ignore shell errors.
            }
        }

        private void ShutdownAndExit()
        {
            _shuttingDown = true;
            _pollTimer.Stop();
            StopOwnedBackend();
            _trayIcon.Visible = false;
            _trayIcon.Dispose();
            _icon.Dispose();
            ReleaseIconHandle(_iconHandle);
            _http.Dispose();
            ExitThread();
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing && !_shuttingDown)
            {
                _shuttingDown = true;
                _pollTimer.Stop();
                StopOwnedBackend();
                _trayIcon.Visible = false;
                _trayIcon.Dispose();
                _icon.Dispose();
                ReleaseIconHandle(_iconHandle);
                _http.Dispose();
            }
            base.Dispose(disposing);
        }
    }
}
