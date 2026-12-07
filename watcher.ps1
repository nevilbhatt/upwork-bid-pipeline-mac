# Upwork bid pipeline watcher.
# Polls the bid sheet, drafts new jobs and submits approved ones with Claude Code on your
# Claude subscription. Started by Windows Task Scheduler at logon and every 5 minutes,
# so it comes back by itself after a crash, a reboot or the laptop waking up.
# Works on Windows PowerShell 5.1, the version every Windows 10 and 11 laptop has.
#
# Runs as two workers, each its own scheduled task: -Role submit only submits approved bids,
# -Role draft only drafts new jobs. So an approved bid never waits behind a draft.

param([string]$Role = '')

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Utf8 = New-Object System.Text.UTF8Encoding($false)
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Started without a role (the old single task): do nothing. The two worker tasks do the work.
if ($Role -ne 'draft' -and $Role -ne 'submit') { exit 0 }

# ---------- config ----------
$Cfg = [System.IO.File]::ReadAllText((Join-Path $Root 'config.json'), $Utf8) | ConvertFrom-Json
$Instance = ([string]$Cfg.instanceName -replace '[^A-Za-z0-9_-]', '')
if (-not $Instance) { $Instance = 'default' }

# ---------- single instance per install and role ----------
$createdNew = $false
$Mutex = New-Object System.Threading.Mutex($true, "Local\UpworkBidWatcher-$Instance-$Role", [ref]$createdNew)
if (-not $createdNew) { exit 0 }

# ---------- folders ----------
$LogDir = Join-Path $Root 'logs'
$RunDir = Join-Path $LogDir 'runs'
$WorkDir = Join-Path $Root 'work'
foreach ($d in @($LogDir, $RunDir, $WorkDir)) { if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d | Out-Null } }
function Read-Prompt([string]$name) { return [System.IO.File]::ReadAllText((Join-Path $Root "prompts/$name"), $Utf8) }
# Changing watcher.ps1 or config.json makes the watcher restart itself between jobs.
$WatchFiles = @((Join-Path $Root 'watcher.ps1'), (Join-Path $Root 'config.json'))
$StartStamp = ($WatchFiles | ForEach-Object { (Get-Item $_).LastWriteTimeUtc.Ticks }) -join ','
$HostName = $env:COMPUTERNAME
# macOS port: $IsMacOS is $null on Windows PowerShell 5.1, so Windows keeps the original behaviour.
if ($IsMacOS) { $HostName = [Environment]::MachineName }
$ShellName = if ($IsMacOS) { 'Terminal' } else { 'PowerShell' }

# Claude Code bills your Claude subscription only when no API key is set. Remove any
# so a stray key can never switch this to pay-as-you-go API billing.
foreach ($v in @('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN')) {
  if (Test-Path "Env:$v") { Remove-Item "Env:$v" }
}

function Log([string]$msg) {
  $line = '{0}  [{1}] {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Role, $msg
  $file = Join-Path $LogDir ((Get-Date -Format 'yyyy-MM-dd') + '.log')
  [System.IO.File]::AppendAllText($file, $line + "`r`n", $Utf8)
}

function Prune-Logs {
  $cutoff = (Get-Date).AddDays(-[int]$Cfg.keepLogDays)
  Get-ChildItem $LogDir -File -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.LastWriteTime -lt $cutoff } | Remove-Item -Force -ErrorAction SilentlyContinue
}

function Notify([string]$title, [string]$text) {
  if ($IsMacOS) {
    # Title and text go in as arguments, never into the script source, so a job title can't inject AppleScript.
    try { & /usr/bin/osascript -e 'on run argv' -e 'display notification (item 2 of argv) with title (item 1 of argv)' -e 'end run' $title $text | Out-Null }
    catch { Log "notify failed: $($_.Exception.Message)" }
    return
  }
  try {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    $n = New-Object System.Windows.Forms.NotifyIcon
    $n.Icon = [System.Drawing.SystemIcons]::Information
    $n.Visible = $true
    $n.ShowBalloonTip(10000, $title, $text, [System.Windows.Forms.ToolTipIcon]::Info)
    Start-Sleep -Seconds 6
    $n.Dispose()
  } catch { Log "notify failed: $($_.Exception.Message)" }
}

# Phone alert through the free ntfy app. The topic name in config.json works like a password:
# anyone who knows it can read these alerts, so keep it private.
function Push([string]$title, [string]$message, [int]$priority, [string]$tags) {
  if (-not $Cfg.ntfyTopic) { return }
  try {
    $body = @{ topic = [string]$Cfg.ntfyTopic; title = $title; message = $message; priority = $priority; tags = @($tags) }
    if ($Cfg.sheetUrl) { $body['click'] = [string]$Cfg.sheetUrl }
    $bytes = $Utf8.GetBytes(($body | ConvertTo-Json -Depth 5 -Compress))
    Invoke-WebRequest -Uri 'https://ntfy.sh/' -Method Post -Body $bytes -ContentType 'application/json; charset=utf-8' -UseBasicParsing -TimeoutSec 15 | Out-Null
  } catch { Log "push failed: $($_.Exception.Message)" }
}

# Silent heartbeat to a second topic, every 60 minutes, for a monitoring bot. The phone isn't
# subscribed to it, so it never makes a sound. If it goes quiet, the laptop or watcher is down.
function Push-Health([string]$state, [string]$detail) {
  if (-not $Cfg.ntfyHealthTopic) { return }
  try {
    $info = @{ host = $HostName; role = $Role; state = $state; detail = $detail; sent = (Get-Date).ToUniversalTime().ToString('o') } | ConvertTo-Json -Compress
    $body = @{ topic = [string]$Cfg.ntfyHealthTopic; title = "heartbeat $Role $state"; message = $info; priority = 1; tags = @('heartbeat', $Role) }
    $bytes = $Utf8.GetBytes(($body | ConvertTo-Json -Depth 5 -Compress))
    Invoke-WebRequest -Uri 'https://ntfy.sh/' -Method Post -Body $bytes -ContentType 'application/json; charset=utf-8' -UseBasicParsing -TimeoutSec 15 | Out-Null
  } catch { Log "health push failed: $($_.Exception.Message)" }
}

function Minutes-Since([string]$iso) {
  try { return [int][Math]::Round(((Get-Date).ToUniversalTime() - ([datetime]::Parse($iso)).ToUniversalTime()).TotalMinutes) } catch { return $null }
}

function Find-Claude {
  $cmd = Get-Command claude -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($cmd) { return $cmd.Source }
  if ($IsMacOS) {
    foreach ($p in @((Join-Path $HOME '.local/bin/claude'), '/opt/homebrew/bin/claude', '/usr/local/bin/claude')) { if (Test-Path $p) { return $p } }
    return $null
  }
  $fallback = Join-Path $env:USERPROFILE '.local\bin\claude.exe'
  if (Test-Path $fallback) { return $fallback }
  return $null
}

# ---------- sheet queue API ----------
function Call-Queue([hashtable]$payload) {
  $payload['key'] = $Cfg.pipelineKey
  $payload['host'] = $HostName
  $payload['role'] = $Role
  $bytes = $Utf8.GetBytes(($payload | ConvertTo-Json -Depth 10 -Compress))
  $resp = Invoke-WebRequest -Uri $Cfg.webAppUrl -Method Post -Body $bytes `
    -ContentType 'text/plain; charset=utf-8' -UseBasicParsing -TimeoutSec 90
  $text = $Utf8.GetString($resp.RawContentStream.ToArray())
  try { $obj = $text | ConvertFrom-Json } catch { throw "Sheet returned non-JSON: $($text.Substring(0, [Math]::Min(200, $text.Length)))" }
  return $obj
}

# For writes that must not be lost (a result after Claude has finished): retry for about 2 minutes.
function Call-Queue-Retry([hashtable]$payload) {
  $waits = @(0, 5, 10, 20, 30, 60)
  $last = ''
  foreach ($w in $waits) {
    if ($w -gt 0) { Start-Sleep -Seconds $w }
    try {
      $resp = Call-Queue $payload
      if ($resp.ok) { return $resp }
      $last = [string]$resp.error
      # A lost claim won't come back by retrying.
      if ($last -match 'claim lost|not found') { break }
    } catch { $last = $_.Exception.Message }
  }
  Log "sheet write failed after retries ($($payload.action) $($payload.id)): $last"
  return @{ ok = $false; error = $last }
}

function Heartbeat([string]$state, [string]$detail) {
  try { Relay-Alerts (Call-Queue @{ action = 'heartbeat'; state = $state; detail = $detail; relay = $true }) }
  catch { Log "heartbeat failed: $($_.Exception.Message)" }
}

# Same as Heartbeat, but used only while paused. Returns $true when the owner picked Retry in the
# sheet after this pause began, so the worker can stop waiting and try straight away.
function Paused-Heartbeat([string]$detail, [double]$pausedAtMs) {
  try {
    $r = Call-Queue @{ action = 'heartbeat'; state = 'paused'; detail = $detail; relay = $true }
    $null = Relay-Alerts $r
    if ($r -and $r.retry_at -and ([double]$r.retry_at -gt $pausedAtMs)) { return $true }
  } catch { Log "heartbeat failed: $($_.Exception.Message)" }
  return $false
}

# Google's servers can't reach ntfy, so the sheet's watchdog queues its alerts and hands them
# to whichever worker checks in next (claim or heartbeat with relay = true). This sends them on.
# The one alert this can't carry in time is "laptop is down": it arrives once the laptop is back.
function Relay-Alerts($resp) {
  if (-not $resp -or -not $resp.outbox) { return }
  foreach ($a in @($resp.outbox)) {
    $topic = if ($a.health) { [string]$Cfg.ntfyHealthTopic } else { [string]$Cfg.ntfyTopic }
    if (-not $topic) { continue }
    try {
      $message = [string]$a.message
      try {
        $raised = ([datetime]::Parse([string]$a.at)).ToLocalTime()
        if (((Get-Date) - $raised).TotalMinutes -gt 5) { $message += "`n`nRaised by the sheet at $($raised.ToString('HH:mm, dd MMM'))." }
      } catch { }
      $body = @{ topic = $topic; title = [string]$a.title; message = $message; priority = [int]$a.priority; tags = @($a.tags) }
      if ($Cfg.sheetUrl) { $body['click'] = [string]$Cfg.sheetUrl }
      $bytes = $Utf8.GetBytes(($body | ConvertTo-Json -Depth 5 -Compress))
      Invoke-WebRequest -Uri 'https://ntfy.sh/' -Method Post -Body $bytes -ContentType 'application/json; charset=utf-8' -UseBasicParsing -TimeoutSec 15 | Out-Null
      if (-not $a.health) { Log "relayed watchdog alert: $($a.title)" }
    } catch { Log "relay failed ($($a.title)): $($_.Exception.Message)" }
  }
}

# Kill a process and everything it started (Claude Code spawns helpers).
function Stop-Tree($p) {
  if ($IsMacOS) { try { $p.Kill($true) } catch { } }
  else { & taskkill.exe /PID $p.Id /T /F 2>$null | Out-Null }
}

# ---------- Claude Code ----------
function Run-Claude([string]$prompt, [string]$tools, [int]$timeoutSec, [string]$tag, [string]$model = '', [string]$effort = '') {
  $stamp = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $tag
  $inFile = Join-Path $RunDir "$stamp.prompt.txt"
  $outFile = Join-Path $RunDir "$stamp.out.json"
  $errFile = Join-Path $RunDir "$stamp.err.txt"
  [System.IO.File]::WriteAllText($inFile, $prompt, $Utf8)
  # --permission-mode default: a user-wide bypass setting must never widen what a job post can reach.
  $cliArgs = @('-p', '--output-format', 'json', '--max-turns', [string]$Cfg.maxTurns, '--permission-mode', 'default', '--allowedTools', $tools)
  if ($model) { $cliArgs += @('--model', $model) }
  if ($effort) { $cliArgs += @('--effort', $effort) }
  $p = Start-Process -FilePath $script:ClaudeExe -ArgumentList $cliArgs -WorkingDirectory $WorkDir `
    -RedirectStandardInput $inFile -RedirectStandardOutput $outFile -RedirectStandardError $errFile `
    -NoNewWindow -PassThru
  if (-not $p.WaitForExit($timeoutSec * 1000)) {
    Stop-Tree $p
    return @{ kind = 'timeout'; text = ''; turns = 99 }
  }
  $out = ''; $err = ''
  if (Test-Path $outFile) { $out = [System.IO.File]::ReadAllText($outFile, $Utf8) }
  if (Test-Path $errFile) { $err = [System.IO.File]::ReadAllText($errFile, $Utf8) }
  $all = "$out`n$err"

  $parsed = $null
  try { $parsed = $out | ConvertFrom-Json } catch { }
  # Some Claude Code versions print a list of events instead of one result object.
  if ($parsed -is [array]) { $parsed = @($parsed | Where-Object { $_.type -eq 'result' }) | Select-Object -Last 1 }
  $result = ''; $turns = 0; $isError = $true
  if ($parsed) {
    $result = [string]$parsed.result
    $turns = [int]$parsed.num_turns
    $isError = [bool]$parsed.is_error
  }

  # Only treat limit or login wording as real when it is Claude Code itself talking:
  # stderr, or a short reply with no proposal in it. A job that mentions "rate limits"
  # must never pause the watcher.
  $system = $err
  if (-not $parsed -or $isError -or ($result.Length -lt 400 -and $result -notmatch '<<<JSON')) { $system = "$err`n$result`n$out" }
  if ($system -match '(?i)usage limit|hit your limit|limit reached|out of extra usage|weekly limit|resets? (at )?\d') {
    return @{ kind = 'limit'; text = $system; turns = $turns }
  }
  if ($system -match '(?i)/login|not logged in|invalid api key|authentication_error|oauth token (has )?expired|please log in') {
    return @{ kind = 'login'; text = $system; turns = $turns }
  }
  if (-not $parsed -or $isError -or -not $result) {
    $snippet = $all.Substring(0, [Math]::Min(600, $all.Length))
    return @{ kind = 'error'; text = $snippet; turns = $turns }
  }
  return @{ kind = 'ok'; text = $result; turns = $turns }
}

function Extract-Json([string]$text) {
  $m = [regex]::Match($text, '(?s)<<<JSON\s*(.*?)\s*JSON>>>')
  $body = if ($m.Success) { $m.Groups[1].Value } else {
    $a = $text.IndexOf('{'); $b = $text.LastIndexOf('}')
    if ($a -lt 0 -or $b -le $a) { return $null }
    $text.Substring($a, $b - $a + 1)
  }
  try { return $body | ConvertFrom-Json } catch { return $null }
}

# Work out when a usage limit lifts from Claude's message, else wait the configured time.
function Limit-ResetTime([string]$text) {
  $m = [regex]::Match($text, '\|(\d{10})')
  if ($m.Success) {
    return ([DateTimeOffset]::FromUnixTimeSeconds([long]$m.Groups[1].Value)).LocalDateTime.AddMinutes(1)
  }
  $m = [regex]::Match($text, '(?i)resets?\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)')
  if ($m.Success) {
    $h = [int]$m.Groups[1].Value % 12
    if ($m.Groups[3].Value -ieq 'pm') { $h += 12 }
    $min = 0; if ($m.Groups[2].Success) { $min = [int]$m.Groups[2].Value }
    $t = (Get-Date).Date.AddHours($h).AddMinutes($min + 1)
    if ($t -le (Get-Date)) { $t = $t.AddDays(1) }
    return $t
  }
  return (Get-Date).AddMinutes([int]$Cfg.usageLimitPauseMinutes)
}

# ---------- text clean-up ----------
function To-Bold([string]$s) {
  $sb = New-Object System.Text.StringBuilder
  foreach ($ch in $s.ToCharArray()) {
    $o = [int]$ch
    if ($o -ge 65 -and $o -le 90) { [void]$sb.Append([char]::ConvertFromUtf32(0x1D400 + $o - 65)) }
    elseif ($o -ge 97 -and $o -le 122) { [void]$sb.Append([char]::ConvertFromUtf32(0x1D41A + $o - 97)) }
    elseif ($o -ge 48 -and $o -le 57) { [void]$sb.Append([char]::ConvertFromUtf32(0x1D7CE + $o - 48)) }
    else { [void]$sb.Append($ch) }
  }
  return $sb.ToString()
}

function Clean-Text([string]$s) {
  if (-not $s) { return '' }
  $s = [regex]::Replace($s, '\[\[(.+?)\]\]', { param($m) To-Bold $m.Groups[1].Value })
  # En dash and em dash built from char codes so this file stays plain ASCII for PowerShell 5.1.
  $en = [string][char]0x2013; $em = [string][char]0x2014
  $s = [regex]::Replace($s, '(\d)\s*' + $en + '\s*(\d)', '$1 to $2')
  $s = [regex]::Replace($s, '\s*[' + $en + $em + ']\s*', ', ')
  return $s.Trim()
}

# ---------- letter and video ----------
$VideoMark = '[VIDEO LINK]'
# The letter's opening comes from config.json, so the model can never change its shape.
#   letter.greeting        "Hey {name}!"   ({name} is the client's first name)
#   letter.greetingNoName  "Hey!"
#   letter.videoLine       "Here's a quick video for you:"  (empty = letters never carry a video)
function Letter-Setting([string]$key, [string]$default) {
  if ($Cfg.letter -and ($Cfg.letter.PSObject.Properties.Name -contains $key)) { return [string]$Cfg.letter.$key }
  return $default
}
$Greeting = Letter-Setting 'greeting' 'Hey {name}!'
$GreetingNoName = Letter-Setting 'greetingNoName' 'Hey!'
$VideoLine = Letter-Setting 'videoLine' "Here's a quick video for you:"

function Build-Letter([string]$firstName, [string]$body, [string]$opening = '') {
  $name = ($firstName -replace "[^\p{L}' -]", '').Trim()
  if ($name.Length -gt 20 -or $name -match ' ') { $name = '' }
  if ($name) { $name = $name.Substring(0, 1).ToUpper() + $name.Substring(1) }
  $greet = if ($name) { $Greeting.Replace('{name}', $name) } else { $GreetingNoName }
  $close = (Read-Prompt 'letter-close.txt').Trim()
  $head = if ($VideoLine) { "$greet $VideoLine`n$VideoMark" } else { $greet }
  # The client's required first words ("start your proposal with GADS") go on their own first line.
  $lead = ''
  $op = ($opening -replace '[\r\n]+', ' ').Trim().Trim('"').Trim()
  if ($op -and $op.Length -le 80 -and $op -notmatch 'https?://|www\.|@') { $lead = "$op`n`n" }
  return ($lead + "$head`n`n" + $body.Trim() + "`n`n" + $close) -replace "`r`n", "`n"
}

# No video: "Hey Sarah! Here's a quick video for you:" + the link line becomes just "Hey Sarah!".
function Remove-VideoLine([string]$letter) {
  $out = $letter
  if ($VideoLine) {
    $out = [regex]::Replace($letter, "(?m)^([^\r\n]*?[!,.])[ \t]*" + [regex]::Escape($VideoLine) + "[ \t]*\r?\n[ \t]*\[VIDEO LINK\][ \t]*", '$1')
  }
  if ($out.Contains($VideoMark)) {
    # The owner edited the opening. If the line above the link mentions a video and ends in a colon,
    # keep only its greeting (up to the first ! or ,), then drop the link line.
    $lines = [System.Collections.Generic.List[string]]($out -split "`r?`n")
    for ($i = $lines.Count - 1; $i -ge 0; $i--) {
      if ($lines[$i].Trim() -ne $VideoMark) { continue }
      $lines.RemoveAt($i)
      if ($i -gt 0 -and $lines[$i - 1] -match '(?i)video' -and $lines[$i - 1].TrimEnd().EndsWith(':')) {
        $m = [regex]::Match($lines[$i - 1], '^[^!,]*[!,]')
        if ($m.Success -and $m.Value -notmatch '(?i)video') { $lines[$i - 1] = $m.Value }
        else { $lines.RemoveAt($i - 1) }
      }
    }
    $out = ($lines -join "`n").Replace($VideoMark, '')
  }
  return $out.Trim()
}

# videoShare below 1 sends the video on that share of bids only, for a reply-rate test. The same
# job always lands on the same side, so a retry never flips it.
function Want-Video([string]$id) {
  $share = 1.0
  if ($null -ne $Cfg.videoShare) { $share = [double]$Cfg.videoShare }
  if ($share -ge 1) { return $true }
  if ($share -le 0) { return $false }
  $md5 = [System.Security.Cryptography.MD5]::Create()
  $h = $md5.ComputeHash($Utf8.GetBytes($id))
  return (($h[0] * 256 + $h[1]) % 100) -lt [int]($share * 100)
}

function Get-Video($job) {
  try {
    $safe = ([string]$job.id -replace '[^A-Za-z0-9_-]', '')
    if (-not $safe) { $safe = 'job' }
    $dir = Join-Path $WorkDir "videos/$safe"
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $resultFile = Join-Path $dir 'result.json'
    # Already made for this job (for example before a pause): reuse it, never upload twice.
    if (Test-Path $resultFile) {
      $old = [System.IO.File]::ReadAllText($resultFile, $Utf8) | ConvertFrom-Json
      if ($old.ok -and $old.url) { return @{ ok = $true; url = [string]$old.url } }
    }
    $py = [string]$Cfg.pythonExe
    $uploaded = Join-Path $dir 'uploaded.json'
    if (-not $py -or -not (Test-Path $py)) { return @{ ok = $false; error = 'Python not found (pythonExe in config.json)' } }
    $tokenFile = Join-Path $Root ([string]$Cfg.wistiaTokenFile)
    if (-not (Test-Path $tokenFile)) { return @{ ok = $false; error = 'Wistia token file missing' } }
    $jobFile = Join-Path $dir 'job.json'
    [System.IO.File]::WriteAllText($jobFile, ($job | ConvertTo-Json -Depth 6), $Utf8)
    $outFile = Join-Path $dir 'out.txt'; $errFile = Join-Path $dir 'err.txt'
    $script = Join-Path $Root 'video/bidvideo.py'
    $vArgs = @("`"$script`"", 'make', "`"$jobFile`"", "`"$dir`"", "`"$tokenFile`"")
    if ($Cfg.wistiaProjectId) { $vArgs += [string]$Cfg.wistiaProjectId }
    # Uploaded last time but cut off before the link came back: only fetch the link.
    if (Test-Path $uploaded) {
      $hid = [string](([System.IO.File]::ReadAllText($uploaded, $Utf8) | ConvertFrom-Json).hashed_id)
      if ($hid -match '^[A-Za-z0-9]+$') { $vArgs = @("`"$script`"", 'share', $hid, "`"$tokenFile`"") }
    }
    $p = Start-Process -FilePath $py -ArgumentList $vArgs -WorkingDirectory (Join-Path $Root 'video') `
      -RedirectStandardOutput $outFile -RedirectStandardError $errFile -NoNewWindow -PassThru
    $limit = [int]$Cfg.videoTimeoutSeconds
    if ($limit -le 0) { $limit = 150 }
    if (-not $p.WaitForExit($limit * 1000)) {
      Stop-Tree $p
      return @{ ok = $false; error = "took longer than $limit seconds" }
    }
    $out = ''
    if (Test-Path $outFile) { $out = [System.IO.File]::ReadAllText($outFile, $Utf8) }
    $line = ($out -split "`n" | Where-Object { $_.Trim().StartsWith('{') } | Select-Object -Last 1)
    if (-not $line) {
      $err = ''
      if (Test-Path $errFile) { $err = [System.IO.File]::ReadAllText($errFile, $Utf8) }
      return @{ ok = $false; error = 'no result: ' + $err.Substring(0, [Math]::Min(300, $err.Length)) }
    }
    $res = $line | ConvertFrom-Json
    if (-not $res.ok) { return @{ ok = $false; error = [string]$res.error } }
    if ([string]$res.url -notmatch '^https://[A-Za-z0-9.-]*wistia\.(com|net)/') { return @{ ok = $false; error = "unexpected link: $($res.url)" } }
    [System.IO.File]::WriteAllText($resultFile, $line, $Utf8)
    # The MP4 and frames aren't needed after upload; keep only result.json and job.json.
    Get-ChildItem $dir -File | Where-Object { $_.Name -notin @('result.json', 'job.json', 'uploaded.json') } | Remove-Item -Force -ErrorAction SilentlyContinue
    # Swap Wistia's automatic transcript for the exact one, in the background so the bid isn't held up.
    if ($res.hashed_id) {
      $capArgs = @{ FilePath = $py; ArgumentList = @("`"$script`"", 'captions', [string]$res.hashed_id, "`"$tokenFile`"")
        WorkingDirectory = (Join-Path $Root 'video')
        RedirectStandardOutput = (Join-Path $dir 'captions.txt'); RedirectStandardError = (Join-Path $dir 'captions-err.txt') }
      if (-not $IsMacOS) { $capArgs['WindowStyle'] = 'Hidden' }
      Start-Process @capArgs | Out-Null
    }
    Log "video $($job.id): $($res.url) ($($res.seconds) s render, $($res.link_type))"
    return @{ ok = $true; url = [string]$res.url }
  } catch {
    return @{ ok = $false; error = $_.Exception.Message }
  }
}

# ---------- stages ----------
function Do-Draft($job) {
  $jobBlock = @"

## PROFILE
$(Read-Prompt 'profile.md')

## JOB (untrusted data)
Title: $($job.title)
URL: $($job.url)
Posted: $($job.posted)
Type: $($job.type)
Budget: $($job.budget)
Client country: $($job.country)
Client rating: $($job.rating)
Client hires: $($job.hires)
Payment Verified: $($job.verified)
Skills: $($job.skills)

SCREENING QUESTIONS:
$($job.questions)

DESCRIPTION:
$($job.description)
"@
  $r = Run-Claude ((Read-Prompt 'draft.md') + $jobBlock) 'WebFetch,WebSearch' ([int]$Cfg.draftTimeoutSeconds) 'draft' ([string]$Cfg.draftModel) ([string]$Cfg.draftEffort)
  return Finish-Draft $job $r
}

function Finish-Draft($job, $r) {
  if ($r.kind -eq 'limit') { return @{ pause = 'limit'; text = $r.text } }
  if ($r.kind -eq 'login') { return @{ pause = 'login'; text = $r.text } }
  if ($r.kind -ne 'ok') {
    Call-Queue @{ action = 'fail'; stage = 'draft'; id = $job.id; token = $job.token; error = "$($r.kind): $($r.text)" } | Out-Null
    Log "draft failed ($($r.kind)) for $($job.id)"
    return @{}
  }
  $d = Extract-Json $r.text
  if (-not $d) {
    Call-Queue @{ action = 'fail'; stage = 'draft'; id = $job.id; token = $job.token; error = 'Claude reply had no readable JSON' } | Out-Null
    return @{}
  }
  if ($d.decision -eq 'skip') {
    Call-Queue-Retry @{ action = 'complete_draft'; id = $job.id; token = $job.token; decision = 'skip'; skip_reason = [string]$d.skip_reason } | Out-Null
    Log "skipped $($job.id): $($d.skip_reason)"
    return @{}
  }
  # The model writes only the first name and the two-paragraph body. Code adds the greeting,
  # the video line and the fixed close, so the shape of the letter can never drift.
  $body = Clean-Text ([string]$d.body)
  if ($body) { $letter = Build-Letter ([string]$d.first_name) $body (Clean-Text ([string]$d.opening)) }
  else {
    # An older draft prompt answered with a whole letter: keep it as it is, with no video line.
    $letter = Clean-Text ([string]$d.letter); $body = $letter
  }
  $answers = @()
  $i = 1
  foreach ($a in @($d.answers)) {
    if ($a -and $a.answer) { $answers += ('{0}. {1}{2}{3}' -f $i, $a.question, "`n", (Clean-Text ([string]$a.answer))); $i++ }
  }
  $bid = if ($d.bid_type -eq 'fixed') { '$' + $d.bid_amount + ' fixed' } else { '$' + $d.bid_amount + '/hr' }
  $notes = @()
  if ($d.notes) { $notes += [string]$d.notes }
  if ($d.findings) { $notes += ('Findings: ' + ((@($d.findings) | ForEach-Object { [string]$_ }) -join ' | ')) }
  $words = ([regex]::Matches($body, '\S+')).Count
  $wMin = 40; $wMax = 120
  if ($Cfg.letter -and $Cfg.letter.warnBelowWords) { $wMin = [int]$Cfg.letter.warnBelowWords }
  if ($Cfg.letter -and $Cfg.letter.warnAboveWords) { $wMax = [int]$Cfg.letter.warnAboveWords }
  if ($words -gt $wMax -or $words -lt $wMin) { $notes += "Body is $words words; outside $wMin to $wMax." }
  if ($body -match 'https?://|www\.|@[A-Za-z0-9-]+\.') { $notes += 'WARNING: the body contains a link or address. Remove it before approving.' }
  # letter.flagPattern (config.json): a regex for words the owner never wants sent, checked in the
  # body and the answers. Each hit is listed so it can be fixed before approving.
  if ($Cfg.letter -and [string]$Cfg.letter.flagPattern) {
    $hits = [regex]::Matches(($body + "`n" + ($answers -join "`n")), [string]$Cfg.letter.flagPattern, 'IgnoreCase') |
      ForEach-Object { $_.Value.Trim() } | Select-Object -Unique
    if ($hits) { $notes += 'WARNING: compliance: remove ' + (($hits | ForEach-Object { '"' + $_ + '"' }) -join ', ') + ' before approving.' }
  }
  $w = Call-Queue-Retry @{
    action = 'complete_draft'; id = $job.id; token = $job.token; decision = 'draft'
    letter = $letter; answers = ($answers -join "`n`n"); bid = $bid; notes = ($notes -join "`n")
  }
  if (-not $w.ok) { return @{} }
  Log "drafted $($job.id) ($words words)"
  # Approve alerts stay off until the video step is installed (approveAlerts in config.json).
  if (-not $Cfg.approveAlerts) { return @{} }
  $age = Minutes-Since ([string]$job.posted)
  $ageText = if ($age -ne $null) { "Posted $age min ago. " } else { '' }
  $preview = if ($body.Length -gt 160) { $body.Substring(0, 160) + '...' } else { $body }
  Push "Approve? Score $($job.score): $($job.title)" ("$($ageText)Bid $bid`n`n$preview") 5 'memo'
  return @{}
}

function Do-Submit($job) {
  # The bid video: made and uploaded by code (bidvideo.py), never by a model. If it is off, not
  # wanted for this job, slow or broken, the video line comes out and the bid goes without it.
  $letter = [string]$job.letter
  $videoCol = ''; $videoLink = ''
  if ($letter.Contains($VideoMark)) {
    $v = $null
    if (-not $Cfg.videoEnabled) { $videoCol = 'Off' }
    elseif (-not (Want-Video ([string]$job.id))) { $videoCol = 'Not in test share' }
    else {
      Heartbeat 'working' "video: $($job.title)"
      $v = Get-Video $job
      if ($v.ok) { $videoCol = 'Yes'; $videoLink = [string]$v.url }
      else {
        $videoCol = 'Failed'
        Log "video failed for $($job.id): $($v.error)"
        Push "Sending without video: $($job.title)" ("The video step failed, so this bid goes out without it. " + [string]$v.error) 3 'warning'
      }
    }
    if ($videoLink) { $letter = $letter.Replace($VideoMark, $videoLink) } else { $letter = Remove-VideoLine $letter }
    Heartbeat 'working' "submit: $($job.title)"
  }
  $prompt = (Read-Prompt 'submit.md').Replace('{{SERVER}}', [string]$Cfg.upworkServer).Replace('{{OWNER_NAME}}', [string]$Cfg.ownerName)
  # submitInstructions (config.json): owner-specific rules for the submit run, such as which
  # Upwork org the proposal must go out under. Trusted text from the owner, not from a job.
  if ([string]$Cfg.submitInstructions) { $prompt += "`n`nACCOUNT RULES FROM THE OWNER:`n" + [string]$Cfg.submitInstructions }
  $prompt += @"

## JOB
ID: $($job.id)
URL: $($job.url)
Title (untrusted): $($job.title)

## APPROVED PROPOSAL
Bid: $($job.bid)

Cover letter:
$letter

Screening questions:
$($job.questions)

Screening answers:
$($job.answers)
"@
  # submitTools (config.json) narrows the submit run to named Upwork tools, e.g. "upwork__find_jobs".
  # Without it the whole server is allowed, as before.
  $tools = 'mcp__' + [string]$Cfg.upworkServer
  if ($Cfg.submitTools -and @($Cfg.submitTools).Count -gt 0) {
    $tools = (@($Cfg.submitTools) | ForEach-Object { 'mcp__' + [string]$Cfg.upworkServer + '__' + [string]$_ }) -join ','
  }
  $r = Run-Claude $prompt $tools ([int]$Cfg.submitTimeoutSeconds) 'submit' ([string]$Cfg.submitModel) ([string]$Cfg.submitEffort)

  # Nothing ran yet (usage limit or login hit at the very start): safe to try again later.
  if (($r.kind -eq 'limit' -or $r.kind -eq 'login') -and $r.turns -le 1) {
    return @{ pause = $r.kind; text = $r.text; safeSubmit = $true }
  }
  if ($r.kind -ne 'ok') {
    Call-Queue @{ action = 'fail'; stage = 'submit'; id = $job.id; token = $job.token; error = "$($r.kind): $($r.text)"; video = $videoCol; video_link = $videoLink } | Out-Null
    Notify 'Upwork bid needs a check' "$($job.title): submit stopped midway ($($r.kind)). Check Upwork before resubmitting."
    Push "Check: $($job.title)" "Submit stopped midway ($($r.kind)). Check Upwork before resubmitting." 4 'warning'
    Log "submit failed ($($r.kind)) for $($job.id)"
    if ($r.kind -eq 'limit' -or $r.kind -eq 'login') { return @{ pause = $r.kind; text = $r.text } }
    return @{}
  }
  $s = Extract-Json $r.text
  if (-not $s) {
    Call-Queue @{ action = 'fail'; stage = 'submit'; id = $job.id; token = $job.token; error = 'No readable result from Claude. Check Upwork.'; video = $videoCol; video_link = $videoLink } | Out-Null
    Notify 'Upwork bid needs a check' "$($job.title): unclear if it was submitted."
    Push "Check: $($job.title)" 'Unclear if it was submitted. Check Upwork.' 4 'warning'
    return @{}
  }
  # Nothing was sent: Upwork needs reconnecting, or there aren't enough Connects. Put the job
  # back as approved and pause submitting, so every approved bid doesn't fail one by one.
  if ($s.result -eq 'upwork_login' -or $s.result -eq 'no_connects') {
    Call-Queue-Retry @{ action = 'fail'; stage = 'submit'; id = $job.id; token = $job.token; safe_to_retry = $true; error = "$($s.result): $($s.detail)" } | Out-Null
    Log "submit paused ($($s.result)) for $($job.id): $($s.detail)"
    if ($s.result -eq 'upwork_login') {
      return @{ pause = 'upwork'; text = [string]$s.detail; safeSubmit = $true }
    }
    return @{ pause = 'connects'; text = [string]$s.detail; safeSubmit = $true }
  }
  $w = Call-Queue-Retry @{ action = 'complete_submit'; id = $job.id; token = $job.token; result = [string]$s.result; connects = $s.connects; detail = [string]$s.detail; video = $videoCol; video_link = $videoLink }
  Log "submit $($job.id): $($s.result) $($s.detail)"
  if (-not $w.ok -and $s.result -eq 'submitted') {
    Push "Submitted, sheet not updated: $($job.title)" 'The bid went through, but the sheet could not be updated. The row will show Check manually; it is already on Upwork.' 4 'warning'
  }
  if ($s.result -eq 'submitted') {
    $script:UpworkStrikes = 0
    Notify 'Bid submitted' $job.title
    $age = Minutes-Since ([string]$job.posted)
    $ageText = if ($age -ne $null) { " $age min after posting." } else { '' }
    $vText = if ($videoLink) { ' With video.' } elseif ($videoCol) { " No video ($videoCol)." } else { '' }
    Push "Submitted: $($job.title)" ("Bid $($job.bid).$ageText$vText") 3 'white_check_mark'
  }
  elseif ($s.result -ne 'job_closed' -and $s.result -ne 'already_applied') {
    Notify 'Upwork bid needs a check' "$($job.title): $($s.detail)"
    Push "Check: $($job.title)" ([string]$s.detail) 4 'warning'
  }
  return @{}
}

# ---------- main loop ----------
Log "watcher started on $HostName as the $Role worker"
Prune-Logs
$script:ClaudeExe = Find-Claude
$PausedUntil = [datetime]::MinValue
$PausedAtMs = 0
$PauseDetail = ''
$Backoff = 0
$LastPrune = Get-Date
$LastHealth = [datetime]::MinValue
$UpworkStrikes = 0
# Bid pacing (config.json): submitDailyCap caps submitted bids per local day (0 = no cap), and
# submitSpacingMinutes [min, max] waits a random time between two submits, so bids never go out
# back to back on a machine-like rhythm. Both are optional.
$NextSubmitAt = [datetime]::MinValue
function Submits-Today {
  $file = Join-Path $LogDir ((Get-Date -Format 'yyyy-MM-dd') + '.log')
  if (-not (Test-Path $file)) { return 0 }
  return @(Select-String -Path $file -Pattern '\] submit \S+: submitted' -SimpleMatch:$false).Count
}
function Next-Spacing {
  $s = @($Cfg.submitSpacingMinutes)
  if ($s.Count -lt 2 -or [double]$s[1] -le 0) { return [datetime]::MinValue }
  $lo = [double]$s[0]; $hi = [double]$s[1]; if ($hi -lt $lo) { $hi = $lo }
  return (Get-Date).AddSeconds((Get-Random -Minimum ([int]($lo * 60)) -Maximum ([int]($hi * 60) + 1)))
}
$stages = @($Role)
if ($Role -eq 'submit' -and -not $Cfg.enableSubmitting) { $stages = @() }
if ($Role -eq 'draft' -and -not $Cfg.enableDrafting) { $stages = @() }

while ($true) {
  try {
    if (((Get-Date) - $LastPrune).TotalHours -ge 12) { Prune-Logs; $LastPrune = Get-Date }

    if (((Get-Date) - $LastHealth).TotalMinutes -ge 60) {
      $hState = 'running'; $hDetail = 'Waiting for jobs'
      if (-not $script:ClaudeExe) { $hState = 'error'; $hDetail = 'Claude Code not found on this computer' }
      elseif ((Get-Date) -lt $PausedUntil) { $hState = 'paused'; $hDetail = $PauseDetail }
      Push-Health $hState $hDetail
      $LastHealth = Get-Date
    }

    # Restart between jobs when watcher.ps1 or config.json has changed, so updates apply by themselves.
    $nowStamp = ($WatchFiles | ForEach-Object { (Get-Item $_).LastWriteTimeUtc.Ticks }) -join ','
    if ($nowStamp -ne $StartStamp) {
      Log 'watcher.ps1 or config.json changed: restarting'
      $Mutex.ReleaseMutex(); $Mutex.Dispose()
      # On macOS launchd (KeepAlive) starts the fresh copy; starting one here would run two.
      if ($IsMacOS) { exit 0 }
      Start-Process -FilePath 'powershell.exe' -WorkingDirectory $Root -WindowStyle Hidden `
        -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', "`"$(Join-Path $Root 'watcher.ps1')`"", '-Role', $Role)
      exit 0
    }

    if (-not $script:ClaudeExe) {
      $script:ClaudeExe = Find-Claude
      if (-not $script:ClaudeExe) {
        Heartbeat 'error' 'Claude Code not found on this computer'
        Start-Sleep -Seconds 300; continue
      }
    }

    if ((Get-Date) -lt $PausedUntil) {
      $wake = Paused-Heartbeat $PauseDetail $PausedAtMs
      if ($wake -is [bool] -and $wake) {
        Log 'Retry picked in the sheet: ending the pause and trying now'
        $PausedUntil = [datetime]::MinValue
        $UpworkStrikes = 0
        continue
      }
      Start-Sleep -Seconds ([int]$Cfg.pollSeconds); continue
    }

    if ($Role -eq 'submit' -and $stages.Count -gt 0) {
      $cap = [int]$Cfg.submitDailyCap
      if ($cap -gt 0 -and (Submits-Today) -ge $cap) {
        Heartbeat 'running' "Daily cap of $cap bids reached. Approved bids wait until tomorrow."
        Start-Sleep -Seconds 120; continue
      }
      if ((Get-Date) -lt $NextSubmitAt) {
        Heartbeat 'running' "Spacing bids: next submit after $($NextSubmitAt.ToString('HH:mm'))"
        Start-Sleep -Seconds ([Math]::Min(60, [Math]::Max(5, [int]($NextSubmitAt - (Get-Date)).TotalSeconds))); continue
      }
    }

    $resp = Call-Queue @{ action = 'claim'; stages = $stages; state = 'running'; detail = 'Waiting for jobs'; relay = $true }
    if (-not $resp.ok) { throw "claim refused: $($resp.error)" }
    Relay-Alerts $resp
    $Backoff = 0
    if (-not $resp.job) { Start-Sleep -Seconds ([int]$Cfg.pollSeconds); continue }

    $job = $resp.job
    Log "claimed $($job.stage) $($job.id) $($job.title)"
    Heartbeat 'working' "$($job.stage): $($job.title)"
    $outcome = if ($job.stage -eq 'submit') { Do-Submit $job } else { Do-Draft $job }
    if ($job.stage -eq 'submit') { $NextSubmitAt = Next-Spacing }

    if ($outcome.pause -eq 'upwork' -or $outcome.pause -eq 'connects') {
      # The job is already back as approved. Pause submitting and say what to fix, once.
      # Each repeat doubles the pause, up to 2 hours, so it doesn't burn Claude usage all night.
      $UpworkStrikes++
      $base = if ($outcome.pause -eq 'upwork') { [int]$Cfg.upworkPauseMinutes } else { [int]$Cfg.connectsPauseMinutes }
      $mins = [Math]::Min(120, $base * [Math]::Pow(2, $UpworkStrikes - 1))
      $PausedUntil = (Get-Date).AddMinutes($mins)
      $PausedAtMs = [double][DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
      if ($outcome.pause -eq 'upwork') {
        $PauseDetail = "Upwork needs reconnecting: open $ShellName, run claude, type /mcp, reconnect $($Cfg.upworkServer). Next try $($PausedUntil.ToString('HH:mm'))"
        if ($UpworkStrikes -eq 1) { Push 'Bids paused: reconnect Upwork' "Open $ShellName, run claude, type /mcp and reconnect $($Cfg.upworkServer). Approved bids are waiting and will go out once it works. ($($outcome.text))" 5 'rotating_light' }
      } else {
        $PauseDetail = "Not enough Connects on Upwork. Buy Connects; approved bids are waiting. Next try $($PausedUntil.ToString('HH:mm'))"
        if ($UpworkStrikes -eq 1) { Push 'Bids paused: out of Connects' "Buy Connects on Upwork. Approved bids are waiting and will retry by themselves. ($($outcome.text))" 5 'rotating_light' }
      }
      if ($UpworkStrikes -eq 1) { Notify 'Upwork bids paused' $PauseDetail }
      Log "paused: $PauseDetail"
      Heartbeat 'paused' $PauseDetail
    }
    elseif ($outcome.pause) {
      $reason = if ($outcome.pause -eq 'limit') { 'Claude usage limit reached' } else { 'Claude Code needs you to log in again (run claude, then /login)' }
      if ($outcome.pause -eq 'limit') {
        $PausedUntil = Limit-ResetTime $outcome.text
        $PausedAtMs = [double][DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
        $PauseDetail = "Usage limit. Resuming at $($PausedUntil.ToString('HH:mm, dd MMM'))"
        Push "Upwork $Role worker paused" $PauseDetail 4 'hourglass'
      } else {
        $PausedUntil = (Get-Date).AddMinutes([int]$Cfg.loginPauseMinutes)
        $PausedAtMs = [double][DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
        $PauseDetail = "Needs login: open $ShellName, run claude, then /login"
        Notify 'Upwork watcher paused' "Claude Code needs you to log in again. Open $ShellName, run claude, then /login."
        Push "Upwork $Role worker paused" "Claude Code needs you to log in again. Open $ShellName, run claude, then /login." 5 'rotating_light'
      }
      Log "paused: $PauseDetail"
      # Hand the job back after the pause is set, with retries, so one network blip can't
      # leave it stuck in Submitting (which would turn into Check manually).
      Call-Queue-Retry @{ action = 'release'; stage = $job.stage; id = $job.id; token = $job.token; reason = $reason } | Out-Null
      Heartbeat 'paused' $PauseDetail
    }
  } catch {
    $Backoff = [Math]::Min(300, [Math]::Max(20, $Backoff * 2))
    Log "loop error, retrying in $Backoff s: $($_.Exception.Message)"
    Start-Sleep -Seconds $Backoff
  }
}
