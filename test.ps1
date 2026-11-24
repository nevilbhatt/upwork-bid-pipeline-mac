# Pre-flight check. Run before install.ps1:  powershell -ExecutionPolicy Bypass -File .\test.ps1
# Prints PASS or FAIL for each thing the watcher depends on. Changes nothing.

$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Utf8 = New-Object System.Text.UTF8Encoding($false)
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$fails = 0
function Report([string]$name, [bool]$ok, [string]$detail) {
  if ($ok) { Write-Host "PASS  $name  $detail" -ForegroundColor Green }
  else { Write-Host "FAIL  $name  $detail" -ForegroundColor Red; $script:fails++ }
}

# 1. Scripts parse cleanly in this PowerShell
foreach ($f in @('watcher.ps1', 'install.ps1', 'uninstall.ps1', 'setup.ps1')) {
  $errs = $null; $tokens = $null
  [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $Root $f), [ref]$tokens, [ref]$errs) | Out-Null
  Report "syntax $f" ($errs.Count -eq 0) (($errs | ForEach-Object { "line $($_.Extent.StartLineNumber): $($_.Message)" }) -join '; ')
}

# 2. Config readable and filled in
$Cfg = $null
try { $Cfg = [System.IO.File]::ReadAllText((Join-Path $Root 'config.json'), $Utf8) | ConvertFrom-Json } catch { }
Report 'config.json' ($null -ne $Cfg) ''
if ($Cfg) {
  $missing = @('instanceName', 'ownerName', 'webAppUrl', 'pipelineKey', 'upworkServer') | Where-Object { -not [string]$Cfg.$_ }
  Report 'config filled in' ($missing.Count -eq 0) ($(if ($missing) { "empty: $($missing -join ', ')" } else { '' }))
}

# 2b. Prompts present, with no template gaps left
foreach ($f in @('draft.md', 'submit.md', 'profile.md', 'letter-close.txt')) {
  $p = Join-Path $Root "prompts/$f"
  if (-not (Test-Path $p)) { Report "prompts/$f" $false 'missing: run setup.ps1 prompts'; continue }
  $text = [System.IO.File]::ReadAllText($p, $Utf8)
  $gaps = [regex]::Matches($text, '\{\{[A-Z_]+\}\}') | ForEach-Object { $_.Value } | Where-Object { $_ -notin @('{{SERVER}}', '{{OWNER_NAME}}') } | Select-Object -Unique
  Report "prompts/$f" (@($gaps).Count -eq 0) ($(if ($gaps) { "unfilled: $($gaps -join ', ')" } else { '' }))
}

# 3. Claude Code present
$claude = Get-Command claude -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
$exe = if ($claude) { $claude.Source } elseif ($IsMacOS) { Join-Path $HOME '.local/bin/claude' } else { Join-Path $env:USERPROFILE '.local\bin\claude.exe' }
Report 'claude found' (Test-Path $exe) $exe
if (Test-Path $exe) { Report 'claude version' $true ((& $exe --version) -join ' ') }

# 4. No API key that would switch billing away from the subscription
$keys = @('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN') | Where-Object {
  if ($IsMacOS) { (Test-Path "Env:$_") -or ((& launchctl getenv $_ 2>$null) -ne $null -and (& launchctl getenv $_ 2>$null) -ne '') }
  else { [Environment]::GetEnvironmentVariable($_, 'User') -or [Environment]::GetEnvironmentVariable($_, 'Machine') }
}
Report 'subscription billing' ($keys.Count -eq 0) ($(if ($keys) { "set: $($keys -join ', '), the watcher ignores them" } else { 'no API key set' }))

# 5. Sheet reachable with the pipeline key
if ($Cfg) {
  try {
    $body = $Utf8.GetBytes((@{ action = 'heartbeat'; key = $Cfg.pipelineKey; state = 'test'; detail = 'Pre-flight check from test.ps1'; host = $(if ($IsMacOS) { [Environment]::MachineName } else { $env:COMPUTERNAME }) } | ConvertTo-Json -Compress))
    $r = Invoke-WebRequest -Uri $Cfg.webAppUrl -Method Post -Body $body -ContentType 'text/plain; charset=utf-8' -UseBasicParsing -TimeoutSec 60
    $j = $Utf8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json
    Report 'sheet connection' ([bool]$j.ok) ($j | ConvertTo-Json -Compress)
  } catch { Report 'sheet connection' $false $_.Exception.Message }
}

# 6. Claude answers headless on the subscription
if (Test-Path $exe) {
  foreach ($v in @('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN')) { if (Test-Path "Env:$v") { Remove-Item "Env:$v" } }
  $out = 'Reply with exactly the word READY and nothing else.' | & $exe -p --output-format json 2>&1 | Out-String
  $ok = $out -match 'READY'
  Report 'claude headless run' $ok ($(if ($ok) { 'answered' } else { $out.Substring(0, [Math]::Min(300, $out.Length)) }))
}

# 7. Upwork MCP connected
if ((Test-Path $exe) -and $Cfg) {
  $list = (& $exe mcp list 2>&1 | Out-String)
  $line = ($list -split "`n" | Where-Object { $_ -match [regex]::Escape($Cfg.upworkServer) }) -join ' '
  Report "upwork connection ($($Cfg.upworkServer))" ($line -match '(?i)connected' -and $line -notmatch '(?i)failed|needs auth') $line.Trim()
}

Write-Host ''
if ($fails -eq 0) { Write-Host 'All checks passed. Run install.ps1 next.' -ForegroundColor Green }
else { Write-Host "$fails check(s) failed. Fix those before installing." -ForegroundColor Yellow }
