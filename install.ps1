# Installs the watcher as two Windows scheduled tasks for the current user:
#   <instanceName> Upwork Bid Submit Worker  submits approved bids only
#   <instanceName> Upwork Bid Draft Worker   drafts new jobs only
# Each starts at logon and is re-checked every minute, so it restarts itself within a minute
# after a crash, a reboot or the laptop waking up. Only one copy of each ever runs.
# Run from this folder:  powershell -ExecutionPolicy Bypass -File .\install.ps1

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Watcher = Join-Path $Root 'watcher.ps1'
$Utf8 = New-Object System.Text.UTF8Encoding($false)
$Cfg = [System.IO.File]::ReadAllText((Join-Path $Root 'config.json'), $Utf8) | ConvertFrom-Json
$Instance = ([string]$Cfg.instanceName -replace '[^A-Za-z0-9 _-]', '').Trim()
if (-not $Instance) { throw 'config.json has no instanceName. Run setup.ps1 init first.' }

$claude = Get-Command claude -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $claude -and -not (Test-Path (Join-Path $env:USERPROFILE '.local\bin\claude.exe'))) {
  throw 'Claude Code was not found. Install it and log in first, then run this again.'
}
foreach ($f in @('draft.md', 'submit.md', 'profile.md', 'letter-close.txt')) {
  if (-not (Test-Path (Join-Path $Root "prompts\$f"))) { throw "prompts\$f is missing. Run setup.ps1 prompts first." }
}

$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
  -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
  -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

foreach ($role in @('submit', 'draft')) {
  $name = if ($role -eq 'submit') { "$Instance Upwork Bid Submit Worker" } else { "$Instance Upwork Bid Draft Worker" }
  # conhost --headless keeps a window from flashing up every minute.
  $action = New-ScheduledTaskAction -Execute 'C:\Windows\System32\conhost.exe' `
    -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Watcher`" -Role $role" `
    -WorkingDirectory $Root
  $atLogon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
  $everyMinute = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration (New-TimeSpan -Days 3650)
  if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
  }
  Register-ScheduledTask -TaskName $name -Action $action -Trigger @($atLogon, $everyMinute) `
    -Settings $settings -Principal $principal -Description "Upwork bid pipeline ($Instance): the $role worker." | Out-Null
  Start-ScheduledTask -TaskName $name
  Write-Host "Installed and started '$name'."
}
Write-Host "Check the sheet's Workers tab: both rows should say ONLINE within a minute."
