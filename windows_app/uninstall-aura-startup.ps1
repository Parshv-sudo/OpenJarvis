$ErrorActionPreference = "Stop"

$TaskName = "AURA Local Assistant"
$ShortcutPath = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\AURA.lnk"

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed scheduled task: '$TaskName'"
} else {
    Write-Host "Scheduled task '$TaskName' was not registered."
}

if (Test-Path $ShortcutPath) {
    Remove-Item $ShortcutPath -Force
    Write-Host "Removed Start Menu shortcut: $ShortcutPath"
} else {
    Write-Host "Start Menu shortcut was not present."
}

Write-Host "Your local data under %USERPROFILE%\.openjarvis\ was not modified."
