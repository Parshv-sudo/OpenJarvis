param(
    [switch]$BackgroundOnly
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ProjPath = Join-Path $RepoRoot "native\aura_tray\AuraTray.csproj"
$ExePath  = Join-Path $RepoRoot "native\aura_tray\bin\Release\net8.0-windows\AuraTray.exe"
$TaskName = "AURA Local Assistant"

Write-Host "Building AURA Windows tray launcher (Release)..."
dotnet build $ProjPath -c Release --nologo
if ($LASTEXITCODE -ne 0) {
    throw "dotnet build failed with exit code $LASTEXITCODE"
}
if (-not (Test-Path $ExePath)) {
    throw "Expected launcher binary not found at $ExePath"
}

$CheckOut = & $ExePath --check --repo-root $RepoRoot
if ($LASTEXITCODE -ne 0) {
    throw "AuraTray --check failed: $CheckOut"
}
Write-Host "Launcher check: $CheckOut"

# Remove any existing task with the same name so updates are idempotent.
$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

$ArgList = "--repo-root `"$RepoRoot`""
if ($BackgroundOnly) {
    $ArgList = "$ArgList --background"
}

$Action = New-ScheduledTaskAction -Execute $ExePath -Argument $ArgList -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Auto-starts Ollama, OpenJarvis local backend, and AURA desktop window at logon." | Out-Null

# Create Start Menu shortcut so AURA is searchable anytime.
$StartMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$ShortcutPath = Join-Path $StartMenuDir "AURA.lnk"
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $ExePath
$Shortcut.Arguments = "--repo-root `"$RepoRoot`""
$Shortcut.WorkingDirectory = $RepoRoot
$Shortcut.Description = "Launch AURA Local Personal AI OS"
$Shortcut.Save()

Write-Host ""
Write-Host "Installed Windows 11 startup task: '$TaskName' (AtLogOn, AC & Battery)."
Write-Host "Created Start Menu shortcut:       $ShortcutPath"
Write-Host "Mode: $(if ($BackgroundOnly) { 'Silent tray + backend on boot' } else { 'Auto-start backend + Ollama + open AURA window on boot' })"
Write-Host "To uninstall anytime: .\scripts\windows\uninstall-aura-startup.ps1"
