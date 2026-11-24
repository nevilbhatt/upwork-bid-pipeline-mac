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
if ($IsMacOS) {
  if (-not $claude) { foreach ($p in @((Join-Path $HOME '.local/bin/claude'), '/opt/homebrew/bin/claude', '/usr/local/bin/claude')) { if (Test-Path $p) { $claude = Get-Item $p; break } } }
  if (-not $claude) { throw 'Claude Code was not found. Install it and log in first, then run this again.' }
}
elseif (-not $claude -and -not (Test-Path (Join-Path $env:USERPROFILE '.local\bin\claude.exe'))) {
  throw 'Claude Code was not found. Install it and log in first, then run this again.'
}
foreach ($f in @('draft.md', 'submit.md', 'profile.md', 'letter-close.txt')) {
  if (-not (Test-Path (Join-Path $Root "prompts/$f"))) { throw "prompts/$f is missing. Run setup.ps1 prompts first." }
}

# macOS: two launchd agents in the user's GUI session (so Claude Code can use its keychain login).
# KeepAlive restarts a worker that exits or crashes; ThrottleInterval keeps that to once a minute.
if ($IsMacOS) {
  # Homebrew's /opt/homebrew/bin/pwsh is a launcher that sets DOTNET_ROOT; the inner binary can't start
  # without it, and its versioned Cellar path breaks on every brew upgrade. Prefer the launcher.
  $pwsh = @('/opt/homebrew/bin/pwsh', '/usr/local/bin/pwsh') | Where-Object { Test-Path $_ } | Select-Object -First 1
  if (-not $pwsh) { $pwsh = (Get-Command pwsh -CommandType Application | Select-Object -First 1).Source }
  $claudePath = if ($claude.Source) { $claude.Source } else { $claude.FullName }
  $claudeDir = Split-Path -Parent $claudePath
  $pathVar = (@($claudeDir, (Split-Path -Parent $pwsh), '/opt/homebrew/bin', '/usr/local/bin', '/usr/bin', '/bin', '/usr/sbin', '/sbin') | Select-Object -Unique) -join ':'
  $logDir = Join-Path $Root 'logs'
  if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir | Out-Null }
  $agentDir = Join-Path $HOME 'Library/LaunchAgents'
  if (-not (Test-Path $agentDir)) { New-Item -ItemType Directory -Path $agentDir | Out-Null }
  $uid = (& id -u).Trim()
  $slug = ($Instance.ToLower() -replace '[^a-z0-9]+', '-').Trim('-')
  $esc = { param($s) [System.Security.SecurityElement]::Escape([string]$s) }
  foreach ($role in @('submit', 'draft')) {
    $label = "com.upworkbid.$slug.$role"
    $plist = Join-Path $agentDir "$label.plist"
    $xml = @"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$(& $esc $label)</string>
  <key>ProgramArguments</key>
  <array>
    <string>$(& $esc $pwsh)</string>
    <string>-NoProfile</string>
    <string>-File</string>
    <string>$(& $esc $Watcher)</string>
    <string>-Role</string>
    <string>$role</string>
  </array>
  <key>WorkingDirectory</key><string>$(& $esc $Root)</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$(& $esc $pathVar)</string>
    <key>HOME</key><string>$(& $esc $HOME)</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>60</integer>
  <key>StandardOutPath</key><string>$(& $esc (Join-Path $logDir "launchd-$role.out.log"))</string>
  <key>StandardErrorPath</key><string>$(& $esc (Join-Path $logDir "launchd-$role.err.log"))</string>
</dict>
</plist>
"@
    & launchctl bootout "gui/$uid/$label" 2>$null | Out-Null
    [System.IO.File]::WriteAllText($plist, $xml, $Utf8)
    & launchctl bootstrap "gui/$uid" $plist
    if ($LASTEXITCODE -ne 0) { throw "launchctl bootstrap failed for $label" }
    Write-Host "Installed and started '$label'."
  }
  Write-Host "Check the sheet's Workers tab: both rows should say ONLINE within a minute."
  Write-Host 'macOS may show a "Background item added" notice. The workers can be switched off in System Settings > General > Login Items.'
  return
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
