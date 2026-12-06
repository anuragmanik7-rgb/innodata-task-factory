# Scripted terminal session for the walkthrough video. Everything shown is a real command with its real output.
# It runs in a dedicated console window that is recorded by record-demo.ps1 (nothing else on the screen is captured).
#
#   run-demo.ps1 -Repo <fresh clone of the task factory> -Flag <file that record-demo.ps1 creates when recording has started>
#
# Each step prints a short caption, types the command, runs it and writes a marker line (seconds since recording start,
# step number, speed) to markers.csv. Steps marked as time-lapse are sped up afterwards by assemble_demo.py.
param(
    [Parameter(Mandatory)] [string]$Repo,
    [Parameter(Mandatory)] [string]$Flag,
    [string]$Markers = '',
    [double]$Pace = 1.0          # multiply every pause (use 0.1 for a dry run)
)
$ErrorActionPreference = 'Continue'
if (-not $Markers) { $Markers = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) '..\raw\markers.csv' }
$Markers = [System.IO.Path]::GetFullPath($Markers)

# UTF-8 end to end, so that Python's output (and Harbor's box drawing) is not shown as mojibake in the console.
try { chcp 65001 > $null } catch {}
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUNBUFFERED = '1'
$env:TFACTORY_LLM_MODE = 'replay'          # strict replay: recorded responses only, no API key in this window
Remove-Item Env:TFACTORY_REPLAY_FALLBACK -ErrorAction SilentlyContinue
Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
Set-Location $Repo
$env:Path = (Join-Path $Repo '.venv\Scripts') + ';' + $env:Path
$commit = 'cf19179e8e2fd54c601378cec9e0d21bb12b6fb1'
$null = New-Item -ItemType Directory -Force -Path (Split-Path $Markers)
Set-Content -Path $Markers -Value 'seconds,step,speed,title' -Encoding ascii

$summary = Get-Content evidence\run-summary.json -Raw -Encoding utf8 | ConvertFrom-Json
$total = 13

try { Start-Transcript -Path (Join-Path (Split-Path $Markers) 'demo-transcript.txt') -Force | Out-Null } catch {}
function prompt { 'tfactory> ' }
try { $Host.UI.RawUI.WindowTitle = 'tfactory demo' } catch {}
Clear-Host
Write-Host 'waiting for the recorder...' -ForegroundColor DarkGray
while (-not (Test-Path $Flag)) { Start-Sleep -Milliseconds 200 }
$t0 = Get-Date
Clear-Host

function Pause-Reading([double]$s) { Start-Sleep -Milliseconds ([int]($s * 1000 * $Pace)) }

function Mark([int]$n, [string]$speed, [string]$title) {
    # F1, not N1: N1 adds a thousands separator ("1,021.2") once a recording passes 1000 s, which breaks the CSV
    '{0:F1},{1},{2},{3}' -f ((Get-Date) - $t0).TotalSeconds, $n, $speed, $title | Add-Content -Path $Markers -Encoding ascii
}

function Say([int]$n, [string]$title, [string[]]$caption) {
    $script:Step = $n
    Mark $n 1 $title
    Clear-Host
    Write-Host ('=' * 100) -ForegroundColor DarkCyan
    Write-Host ("  STEP {0}/{1}  {2}" -f $n, $total, $title) -ForegroundColor Cyan
    Write-Host ('=' * 100) -ForegroundColor DarkCyan
    foreach ($line in $caption) { Write-Host ("  " + $line) -ForegroundColor Yellow }
    Write-Host ''
    Pause-Reading 5
}

$script:Step = 0
function Run([string]$cmd, [double]$after = 3, [int]$speed = 1) {
    Write-Host -NoNewline 'tfactory> ' -ForegroundColor Green
    foreach ($ch in $cmd.ToCharArray()) { Write-Host -NoNewline $ch; Start-Sleep -Milliseconds ([int](18 * $Pace)) }
    Write-Host ''
    Pause-Reading 0.5
    if ($speed -ne 1) { Mark $script:Step $speed 'long command (time-lapse)' }
    # The pipeline's progress lines go to stderr. PowerShell 5.1 holds native stderr back until the process ends, which left the
    # long commands as a blank screen in the time-lapse; cmd /c merges stderr into stdout, so each line shows as it is printed.
    $line = if ($cmd -match '^(tfactory|harbor) ') { "cmd /c `"$cmd 2>&1`"" } else { $cmd }
    Invoke-Expression $line | Out-String -Stream | Out-Host
    if ($speed -ne 1) { Mark $script:Step 1 'normal speed' }
    Pause-Reading $after
}

# ---------------------------------------------------------------------------------------------------------------
Say 1 'What this is' @('A pipeline, not hand-written tasks: it reads pallets/click at release 8.5.1 and produces five',
                      'Harbor feature tasks, each checked by the organizers'' own commands.',
                      'Model responses come from the recorded run (strict replay): no API key is set in this window.')
Run 'Get-Content README.md -TotalCount 12' 6

Say 2 'prepare: pin the commit and baseline the existing tests' @('The commit is resolved to its full 40-character hash, the tree must be clean, and the existing click test',
                      'suite runs three times in Docker. Only tests that pass in all three runs form the baseline. (time-lapse)')
Run "tfactory prepare --repo ..\click-src --commit $commit" 4 6

Say 3 'mine: propose features in different areas' @('One model call lists the feature areas of the code base and proposes candidates in them. New names that',
                      'already exist in the base tree, upstream main or later commits are dropped.')
Run 'tfactory mine --repo ..\click-src' 4
# The task shown end to end: of the committed tasks that this replayed `mine` call proposed (`tfactory build` reads
# runs\current\candidates.json), the one whose reference solution converged in the fewest rounds.
$mined = @((Get-Content runs\current\candidates.json -Raw -Encoding utf8 | ConvertFrom-Json).accepted | ForEach-Object { $_.id })
$demo = (@($summary.built) | Where-Object { $mined -contains $_.id } | Sort-Object solver_rounds, seconds | Select-Object -First 1).id
Run '$m = Get-Content evidence\stages\mining.json -Raw -Encoding utf8 | ConvertFrom-Json; [pscustomobject]@{ areas = @($m.areas).Count; proposed = $m.proposed; accepted = @($m.accepted).Count; dropped_not_novel = @($m.dropped_not_novel).Count; malformed = @($m.malformed).Count } | Format-List; $m.accepted | Select-Object -First 10 id, axis, change_kind, difficulty | Format-Table -AutoSize' 8

Say 4 'select: the gate that keeps the five different' @('Structural rules (change kind, extended class, source files, difficulty), a behaviour-level novelty check',
                      'against docs and changelog, and a pairwise model check of the abstract mechanic. Rejections are recorded.')
Run '(Get-Content evidence\stages\selection.json -Raw | ConvertFrom-Json) | Select-Object -First 16 id, decision, outcome, @{n="first structural reason";e={"$(@($_.structural_conflicts)[0])"}} | Format-Table -AutoSize' 9
Run '(Get-Content evidence\run-summary.json -Raw | ConvertFrom-Json).diversity.pairs | Select-Object a, b, model_same_core_mechanic, file_overlap | Format-Table -AutoSize' 8

Say 5 "build one task end to end: $demo" @('Contract, tests from the contract only (behavioural lint), a reference patch repaired in the container,',
                      'mutation-guided test strengthening, a feature-request description, a fairness review. (time-lapse)')
# A task built with the opt-in issue-style description must be replayed with the same option (it is recorded in run-summary.json).
$styleFlag = if (@($summary.options.issue_style) -contains $demo) { ' --issue-style' } else { '' }
Run "tfactory build --repo ..\click-src --id $demo$styleFlag" 4 8

Say 6 'the task description is a feature request' @('Motivation, proposal, examples and behaviour rules; no placement, signature positions, helper names or',
                      'test talk (a lint rejects those). The writer never sees the tests.')
Run "Get-Content tasks\click-cf19179\$demo\instruction.md -TotalCount 26" 9

Say 7 'validate with the organizers'' commands' @('No-op agent: reward 0.0. Reference solution: reward 1.0. (time-lapse)')
Run "harbor run -p tasks/click-cf19179/$demo -a nop -k 1 -o out/demo-nop --no-delete -y" 3 6
Run "harbor run -p tasks/click-cf19179/$demo -a oracle -k 1 -o out/demo-oracle --no-delete -y" 3 6

Say 8 'mutation testing' @('The reference solution is broken one small edit at a time by 14 operators (capped and sampled per operator).',
                      'Every surviving mutant is listed and classified; none is hidden.')
Run "(Get-Content evidence\$demo\mutation.json -Raw | ConvertFrom-Json) | Select-Object eligible, total, killed, score, capped | Format-List" 3
Run "(Get-Content evidence\$demo\mutation.json -Raw | ConvertFrom-Json).survivor_triage.survivors | Select-Object line, operator, class | Format-Table -AutoSize" 6

Say 9 'the five tasks' @('All five with nop 0.0 and oracle 1.0; the numbers are read from evidence/run-summary.json.')
Run '(Get-Content evidence\run-summary.json -Raw | ConvertFrom-Json).built | Select-Object id, change_kind, difficulty, @{n="f2p";e={$_.lists.fail_to_pass}}, nop, oracle, @{n="mutants killed";e={"{0}/{1}" -f $_.mutation.killed, $_.mutation.total}} | Format-Table -AutoSize' 9

Say 10 'a real agent on the tasks' @('Claude Code with Claude Sonnet 5.5 was run on the tasks through the same harbor run command.',
                      'Rewards, cost and the agent''s patches are kept as evidence (runs on earlier task sets are not shown).')
Run 'Get-ChildItem evidence\agent-runs -Recurse -Filter summary.json | Where-Object { $_.Directory.Name -eq "claude-code-claude-sonnet-5-5" -and (@($summary.built).id -contains $_.Directory.Parent.Name) } | ForEach-Object { Get-Content $_.FullName -Raw | ConvertFrom-Json } | Select-Object task, @{n="reward";e={$_.trials[0].reward}}, @{n="cost_usd";e={[math]::Round($_.trials[0].usage.cost_usd, 2)}}, @{n="f2p tests failed";e={@($_.trials[0].fail_to_pass_failed).Count}}, seconds | Format-Table -AutoSize' 8

Say 11 'failure cases' @('Candidates that fail a check are replaced automatically and never hand-fixed; the reason is kept.',
                      'A failure of the environment (Docker, Harbor, host memory) stops the run instead.')
Run '(Get-Content evidence\run-summary.json -Raw | ConvertFrom-Json).log | Where-Object status -ne "built" | Select-Object id, status | Format-Table -AutoSize' 6

Say 12 'repeatability without a key' @('A fresh clone, no API key, strict replay: every model request must match a recorded one exactly.',
                      'Result of each check of the current task set, read from evidence/replay-check (earlier sets: see its README).')
Run 'Get-ChildItem evidence\replay-check -Filter "verify-*.json" | Where-Object Name -notmatch "failed|-r[0-9]" | ForEach-Object { Get-Content $_.FullName -Raw | ConvertFrom-Json } | Select-Object result, mode, @{n="clone commit";e={$_.repository_head.Substring(0,7)}}, minutes, @{n="checks passed";e={"{0} of {1}" -f @($_.checks.PSObject.Properties | Where-Object Value).Count, @($_.checks.PSObject.Properties).Count}} | Format-Table -AutoSize' 8

Say 13 'limits, stated plainly' @('One model family generates and reviews; survivor classification is model judgement; the novelty check only',
                      'sees the history we fetched. No task file was edited by hand.')
Run 'Get-Content docs\MANUAL_FIXES.md -TotalCount 6' 5

Write-Host ''
Write-Host '  END' -ForegroundColor Cyan
Pause-Reading 4
Set-Content -Path ($Flag + '.done') -Value 'done' -Encoding ascii
