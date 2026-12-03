# Scripted terminal session for the walkthrough video. Everything shown is a real command with its real output.
# It runs in a dedicated console window that is recorded by record-demo.ps1 (nothing else on the screen is captured).
#
#   run-demo.ps1 -Repo <fresh clone of the task factory> -Flag <file that record-demo.ps1 creates when recording has started>
#
# Each step prints a short caption, types the command, runs it and writes a marker line (seconds since recording start,
# step number, speed) to markers.csv. Steps marked as time-lapse are sped up afterwards by assemble-demo.ps1.
param(
    [Parameter(Mandatory)] [string]$Repo,
    [Parameter(Mandatory)] [string]$Flag,
    [string]$Markers = '',
    [double]$Pace = 1.0          # multiply every pause (use 0.1 for a dry run)
)
$ErrorActionPreference = 'Continue'
if (-not $Markers) { $Markers = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) '..\raw\markers.csv' }
$Markers = [System.IO.Path]::GetFullPath($Markers)
$env:PYTHONUTF8 = '1'
$env:TFACTORY_LLM_MODE = 'replay'
Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
Set-Location $Repo
$env:Path = (Join-Path $Repo '.venv\Scripts') + ';' + $env:Path
$commit = 'cf19179e8e2fd54c601378cec9e0d21bb12b6fb1'
$null = New-Item -ItemType Directory -Force -Path (Split-Path $Markers)
Set-Content -Path $Markers -Value 'seconds,step,speed,title' -Encoding ascii

try { Start-Transcript -Path (Join-Path (Split-Path $Markers) 'demo-transcript.txt') -Force | Out-Null } catch {}
function prompt { 'tfactory> ' }
try { $Host.UI.RawUI.WindowTitle = 'tfactory demo' } catch {}
Clear-Host
Write-Host 'waiting for the recorder...' -ForegroundColor DarkGray
while (-not (Test-Path $Flag)) { Start-Sleep -Milliseconds 200 }
$t0 = Get-Date
Clear-Host

function Pause-Reading([double]$s) { Start-Sleep -Milliseconds ([int]($s * 1000 * $Pace)) }

function Say([int]$n, [string]$title, [string[]]$caption) {
    $script:Step = $n
    Mark $n 1 $title
    Clear-Host
    Write-Host ('=' * 100) -ForegroundColor DarkCyan
    Write-Host ("  STEP {0}/12  {1}" -f $n, $title) -ForegroundColor Cyan
    Write-Host ('=' * 100) -ForegroundColor DarkCyan
    foreach ($line in $caption) { Write-Host ("  " + $line) -ForegroundColor Yellow }
    Write-Host ''
    Pause-Reading 5
}

function Mark([int]$n, [string]$speed, [string]$title) {
    '{0:N1},{1},{2},{3}' -f ((Get-Date) - $t0).TotalSeconds, $n, $speed, $title | Add-Content -Path $Markers -Encoding ascii
}

$script:Step = 0
function Run([string]$cmd, [double]$after = 3, [int]$speed = 1) {
    Write-Host -NoNewline 'tfactory> ' -ForegroundColor Green
    foreach ($ch in $cmd.ToCharArray()) { Write-Host -NoNewline $ch; Start-Sleep -Milliseconds ([int](18 * $Pace)) }
    Write-Host ''
    Pause-Reading 0.5
    if ($speed -ne 1) { Mark $script:Step $speed 'long command (time-lapse)' }
    # native stderr lines become plain text; everything else (including Format-List / Format-Table output) goes through Out-String
    Invoke-Expression $cmd 2>&1 | ForEach-Object { if ($_ -is [System.Management.Automation.ErrorRecord]) { "$_" } else { $_ } } | Out-String -Stream | Out-Host
    if ($speed -ne 1) { Mark $script:Step 1 'normal speed' }
    Pause-Reading $after
}

# ---------------------------------------------------------------------------------------------------------------
Say 1 'What this is' @('A pipeline, not hand-written tasks: it reads pallets/click at release 8.5.1 and produces five',
                      'Harbor feature tasks, each checked by the organizers'' own commands.',
                      'Model responses come from the recorded run (replay mode): no API key is set in this window.')
Run 'Get-Content README.md -TotalCount 14' 6

Say 2 'prepare: pin the commit and baseline the existing tests' @('The commit is resolved to its full 40-character hash, the tree must be clean, and the existing click test',
                      'suite runs three times in Docker. Only tests that pass in all three runs form the baseline.')
Run 'tfactory --help' 4
Run "tfactory prepare --repo ..\click-src --commit $commit" 4 6

Say 3 'mine: propose features and drop any that already exist' @('One model call proposes features from an outline of the code. Each candidate''s new names are searched in',
                      'the base tree, upstream main and the later commits; candidates whose names exist are dropped.')
Run 'tfactory mine --repo ..\click-src' 4
Run '(Get-Content evidence\stages\mining.json | ConvertFrom-Json) | Select-Object proposed, accepted, dropped_not_novel | Format-List' 4

Say 4 'select: rank, then a diversity gate' @('A second call ranks the candidates. The gate takes only candidates from different feature areas with',
                      'low source-file overlap and low interface-vocabulary similarity.')
Run 'Get-Content evidence\stages\ranked-queue.json | ConvertFrom-Json | Select-Object -First 7' 5
Run '(Get-Content evidence\run-summary.json | ConvertFrom-Json).diversity | ConvertTo-Json -Depth 3' 6

Say 5 'synthesize (1/2): contract, tests, reference patch' @('The contract is the single source of truth. Tests are written from it without seeing any implementation.',
                      'The reference patch is a real git diff, run in the container and repaired for up to five rounds.')
Run 'Get-Content evidence\echo-table\contract.md -TotalCount 22' 6
Run '(Get-Content evidence\echo-table\synthesis.json | ConvertFrom-Json) | Select-Object instruction_chars, @{n="solver_rounds";e={@($_.rounds).Count}}, strengthening | Format-List' 5

Say 6 'synthesize (2/2): build one task end to end' @('The solution is mutated line by line; changes the tests miss go back to the test writer. The task description is',
                      'written from the contract alone. A reviewer then lists every assertion the description does not pin down.')
Run 'tfactory build --repo ..\click-src --id echo-table' 4 6
Run 'Get-Content tasks\click-cf19179\echo-table\instruction.md -TotalCount 24' 7

Say 7 'validate with the organizers'' commands' @('No-op agent: reward 0.0. Reference solution: reward 1.0. `harbor lint` is clean too.')
Run 'harbor run -p tasks/click-cf19179/echo-table -a nop -k 1 -o out/demo-nop --no-delete -y' 3 6
Run 'harbor run -p tasks/click-cf19179/echo-table -a oracle -k 1 -o out/demo-oracle --no-delete -y' 3 6

Say 8 'offline run and mutation testing' @('The feature tests are re-run with Docker networking disabled. Mutation testing breaks the reference',
                      'solution one line at a time and checks that the tests notice.')
Run '(Get-Content evidence\echo-table\offline.json | ConvertFrom-Json) | Select-Object passed | Format-List' 3
Run '(Get-Content evidence\echo-table\mutation.json | ConvertFrom-Json) | Select-Object total, killed, score | Format-List' 3
Run 'Get-Content evidence\echo-table\mutation.json | ConvertFrom-Json | ForEach-Object { $_.mutants } | Where-Object status -eq "survived" | Select-Object line, operator | Format-Table' 5

Say 9 'the five tasks' @('Five tasks, all with nop 0.0 and oracle 1.0; the numbers below are read from evidence/run-summary.json.')
Run '(Get-Content evidence\run-summary.json | ConvertFrom-Json).built | Select-Object id, axis, @{n="f2p";e={$_.lists.fail_to_pass}}, @{n="p2p";e={$_.lists.pass_to_pass}}, nop, oracle, mutation_score | Format-Table -AutoSize' 8
Run '"model spend so far (USD): " + [math]::Round(((Get-Content evidence\llm_ledger.jsonl | ForEach-Object { ($_ | ConvertFrom-Json).cost_usd } | Measure-Object -Sum).Sum), 2) + " of the 50 cap"' 5

Say 10 'failure cases' @('Candidates that fail are replaced automatically and never hand-fixed; the reason is kept.')
Run '(Get-Content evidence\run-summary.json | ConvertFrom-Json).log | Where-Object status -ne "built" | Select-Object id, status | Format-Table -AutoSize' 4
Run 'Get-Content evidence\default-map-from-json-file\failure.txt -TotalCount 12' 6

Say 11 'repeatability without a key' @('From a fresh clone with no API key, replay mode rebuilt all five tasks from the stored model responses:',
                      'identical task folders, nop 0.0 and oracle 1.0 again, 0 dollars spent.')
Run 'Get-Content evidence\replay-check\README.txt' 8

Say 12 'limits, stated plainly' @('One model family generates and reviews; surviving mutants can be equivalent; the novelty check only sees the',
                      'history we fetched. No task file was edited by hand.')
Run 'Get-Content docs\MANUAL_FIXES.md -TotalCount 5' 5
Run 'Select-String -Path docs\TECHNICAL.md -Pattern "^## 8" -Context 0,8 | ForEach-Object { $_.Context.PostContext }' 8

Write-Host ''
Write-Host '  END' -ForegroundColor Cyan
Pause-Reading 4
Set-Content -Path ($Flag + '.done') -Value 'done' -Encoding ascii
