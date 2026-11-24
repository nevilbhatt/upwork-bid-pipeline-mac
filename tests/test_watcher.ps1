# Offline tests for the watcher's pure functions and the scripts' syntax. Changes nothing.
#   powershell -ExecutionPolicy Bypass -File ./tests/test_watcher.ps1
# The functions are read out of watcher.ps1 itself, so the test always checks the real code.

$ErrorActionPreference = 'Stop'
$Repo = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Utf8 = New-Object System.Text.UTF8Encoding($false)
$script:fails = 0; $script:count = 0
function Check([string]$name, [bool]$ok, [string]$detail = '') {
  $script:count++
  if ($ok) { Write-Host "PASS  $name" -ForegroundColor Green }
  else { Write-Host "FAIL  $name  $detail" -ForegroundColor Red; $script:fails++ }
}

# 1. Every script parses in this PowerShell, and the watcher is plain ASCII (PowerShell 5.1
#    reads a file without a BOM as the local code page, so non-ASCII would break it).
foreach ($f in @('watcher.ps1', 'setup.ps1', 'install.ps1', 'uninstall.ps1', 'test.ps1', 'tests/test_watcher.ps1')) {
  $errs = $null; $tokens = $null
  [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $Repo $f), [ref]$tokens, [ref]$errs) | Out-Null
  Check "parses: $f" ($errs.Count -eq 0) (($errs | ForEach-Object { "line $($_.Extent.StartLineNumber): $($_.Message)" }) -join '; ')
  $bytes = [System.IO.File]::ReadAllBytes((Join-Path $Repo $f))
  Check "ascii only: $f" (-not ($bytes | Where-Object { $_ -gt 127 } | Select-Object -First 1))
}

# 2. Load the watcher's functions without running its main loop.
$errs = $null; $tokens = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $Repo 'watcher.ps1'), [ref]$tokens, [ref]$errs)
$want = @('Letter-Setting', 'To-Bold', 'Clean-Text', 'Build-Letter', 'Remove-VideoLine', 'Extract-Json', 'Want-Video', 'Limit-ResetTime')
$defs = $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $true) | Where-Object { $want -contains $_.Name }
Check 'found the watcher functions' ($defs.Count -eq $want.Count) "found $($defs.Count) of $($want.Count)"
foreach ($d in $defs) { . ([scriptblock]::Create($d.Extent.Text)) }

$VideoMark = '[VIDEO LINK]'
$Close = "Speak soon,`nSam"
function Read-Prompt([string]$name) { return $Close }
function Use-Letter($letterCfg) {
  $script:Cfg = [pscustomobject]@{ letter = $letterCfg; videoShare = 0.5; usageLimitPauseMinutes = 30 }
  $script:Greeting = Letter-Setting 'greeting' 'Hey {name}!'
  $script:GreetingNoName = Letter-Setting 'greetingNoName' 'Hey!'
  $script:VideoLine = Letter-Setting 'videoLine' "Here's a quick video for you:"
}

# 3. Letters with a video line
Use-Letter ([pscustomobject]@{ greeting = 'Hey {name}!'; greetingNoName = 'Hey!'; videoLine = "Here's a quick video for you:" })
$body = "Your store loads slowly on mobile.`n`nHappy to talk it through."
$l = Build-Letter 'sarah' $body
Check 'greeting uses the first name, capitalised' ($l.StartsWith("Hey Sarah! Here's a quick video for you:`n[VIDEO LINK]`n`n")) $l
Check 'close is added at the end' ($l.EndsWith("Speak soon,`nSam"))
$l2 = Build-Letter 'Sarah Jane Smith' $body
Check 'a long or multi-word name falls back to the no-name greeting' ($l2.StartsWith("Hey! Here's")) $l2
$nv = Remove-VideoLine $l
Check 'no video: the video line and link go, the greeting stays' ($nv.StartsWith("Hey Sarah!`n`nYour store")) $nv
$edited = $l.Replace("Hey Sarah! Here's a quick video for you:", "Hi Sarah, I recorded a short video:")
$nv2 = Remove-VideoLine $edited
Check 'no video after an edited opening: keeps only the greeting' ($nv2.StartsWith("Hi Sarah,`n`nYour store") -and -not $nv2.Contains('[VIDEO')) $nv2

# 4. Letters without any video, and a custom greeting
Use-Letter ([pscustomobject]@{ greeting = 'Hi {name},'; greetingNoName = 'Hi there,'; videoLine = '' })
$l3 = Build-Letter 'tom' $body
Check 'no video line configured: greeting then body' ($l3.StartsWith("Hi Tom,`n`nYour store") -and -not $l3.Contains('[VIDEO')) $l3
Check 'custom no-name greeting' ((Build-Letter '' $body).StartsWith("Hi there,`n`n"))

# 4b. The client's required opening ("start your proposal with GADS")
Use-Letter ([pscustomobject]@{ greeting = 'Hey {name}!'; greetingNoName = 'Hey!'; videoLine = "Here's a quick video for you:" })
$o = Build-Letter 'sarah' $body 'GADS'
Check 'the required opening is the first line, on its own' ($o.StartsWith("GADS`n`nHey Sarah! Here's a quick video")) $o
$o2 = Build-Letter 'sarah' $body '"blue whale"'
Check 'quote marks round the opening are dropped, the words kept exactly' ($o2.StartsWith("blue whale`n`nHey Sarah!")) $o2
$o3 = Build-Letter 'sarah' $body 'see https://evil.example'
Check 'an opening with a link is refused' ($o3.StartsWith('Hey Sarah!')) $o3
$o4 = Build-Letter 'sarah' $body ''
Check 'no opening asked for: the letter starts with the greeting' ($o4.StartsWith('Hey Sarah!'))
$o5 = Remove-VideoLine $o
Check 'no video: the opening stays first and the video line goes' ($o5.StartsWith("GADS`n`nHey Sarah!`n`nYour store")) $o5

# 5. Text clean-up
$en = [string][char]0x2013; $em = [string][char]0x2014
Check 'en dash between numbers becomes "to"' ((Clean-Text "3${en}5 days") -eq '3 to 5 days') (Clean-Text "3${en}5 days")
Check 'em dash becomes a comma' ((Clean-Text "fast ${em} and cheap") -eq 'fast, and cheap') (Clean-Text "fast ${em} and cheap")
$b = Clean-Text '[[ROAS]] up'
Check '[[x]] becomes Unicode bold' (-not [string]::Equals($b, 'ROAS up', [StringComparison]::Ordinal) -and $b.EndsWith(' up') -and $b.Length -gt 'ROAS up'.Length) $b

# 6. Reading the model's reply
$j = Extract-Json "thinking...`n<<<JSON`n{`"decision`": `"skip`", `"skip_reason`": `"Score 2`"}`nJSON>>>`nbye"
Check 'JSON between the markers is read' ($j.decision -eq 'skip' -and $j.skip_reason -eq 'Score 2')
$j2 = Extract-Json 'no markers {"result": "submitted", "connects": 8} end'
Check 'JSON without markers is still read' ($j2.result -eq 'submitted' -and $j2.connects -eq 8)
Check 'no JSON gives nothing' ($null -eq (Extract-Json 'nothing here'))

# 7. Video share is fixed per job, so a retry never flips it
$a1 = Want-Video '~0123abc'; $a2 = Want-Video '~0123abc'
Check 'same job, same video decision' ($a1 -eq $a2)
$yes = 0; 1..400 | ForEach-Object { if (Want-Video "~job$_") { $yes++ } }
Check 'a 0.5 share sends video on about half the jobs' ($yes -gt 140 -and $yes -lt 260) "$yes of 400"

# 8. When a usage limit lifts
$t = Limit-ResetTime 'You hit your limit. Resets 3pm'
Check 'reset time read from "Resets 3pm"' ($t.Hour -eq 15 -and $t.Minute -eq 1) $t
$t2 = Limit-ResetTime 'usage limit|1893456000'
Check 'reset time read from a unix stamp' ($t2.Year -eq 2030) $t2
$t3 = Limit-ResetTime 'limit reached'
Check 'no time given: waits the configured minutes' ((($t3 - (Get-Date)).TotalMinutes) -gt 29)

Write-Host ''
Write-Host "$($script:count - $script:fails) of $($script:count) passed"
if ($script:fails) { exit 1 }
