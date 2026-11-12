# Stops both workers of this install and removes their scheduled tasks. Jobs they were working
# on recover by themselves in the sheet within 15 minutes. Other installs are left alone.
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Utf8 = New-Object System.Text.UTF8Encoding($false)
$Cfg = [System.IO.File]::ReadAllText((Join-Path $Root 'config.json'), $Utf8) | ConvertFrom-Json
$Instance = ([string]$Cfg.instanceName -replace '[^A-Za-z0-9 _-]', '').Trim()
foreach ($name in @("$Instance Upwork Bid Submit Worker", "$Instance Upwork Bid Draft Worker")) {
  if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Host "Removed '$name'."
  }
}
$watcher = Join-Path $Root 'watcher.ps1'
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
  Where-Object { $_.CommandLine -and $_.CommandLine.Contains($watcher) } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
