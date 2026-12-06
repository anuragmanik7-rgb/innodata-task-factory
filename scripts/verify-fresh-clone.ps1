# One-command repeatability check (Windows PowerShell 5.1+ or PowerShell 7).
#
# Clones this repository (its committed HEAD) into a new folder, links the click clone next to it, and re-runs the whole
# pipeline (prepare + run --count 5 + report) in STRICT replay mode: no API key, every model request must match a recorded
# request exactly. It then checks that
#   1. five tasks were built and the task folders under tasks/ are byte-identical to the committed ones,
#   2. no model call was live and no request needed the step-label fallback (0 fallbacks),
#   3. the sequence of model requests is the same as in the recorded run (evidence/stages/llm-requests.json),
# and prints PASS or FAIL. Docker and Git must be available; Python 3.11+ for the native mode.
#
#   scripts\verify-fresh-clone.ps1                       native: a venv in the clone
#   scripts\verify-fresh-clone.ps1 -Docker               the pipeline in its container (scripts\docker-run.ps1 all)
#   scripts\verify-fresh-clone.ps1 -ClickSrc D:\click    click clone elsewhere (default: CLICK_SRC or ..\click-src)
#   scripts\verify-fresh-clone.ps1 -EvidenceDir evidence\replay-check   also copy the log and result there
param(
    [string]$Work = '',
    [string]$ClickSrc = '',
    [string]$Python = 'python',
    [switch]$Docker,
    [string]$EvidenceDir = ''
)
$ErrorActionPreference = 'Continue'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $ClickSrc) { $ClickSrc = if ($env:CLICK_SRC) { $env:CLICK_SRC } else { Join-Path $repo '..\click-src' } }
$clickResolved = Resolve-Path $ClickSrc -ErrorAction SilentlyContinue   # a missing clone is reported by the preflight
$ClickSrc = if ($clickResolved) { $clickResolved.Path } else { [IO.Path]::GetFullPath($ClickSrc) }
if (-not $Work) { $Work = Join-Path ([IO.Path]::GetTempPath()) ('tfactory-verify-' + (Get-Date -Format 'yyyyMMdd-HHmmss')) }
New-Item -ItemType Directory -Force $Work | Out-Null
$clone = Join-Path $Work 'tf'
$log = Join-Path $Work 'verify.log'
$started = Get-Date

# Log and result files are written as UTF-8 WITHOUT a byte-order mark: Windows PowerShell 5.1's `-Encoding utf8`
# writes one, and Python's json.load then fails on the result file.
$utf8NoBom = New-Object System.Text.UTF8Encoding $false
function Write-LogLine([string]$m) { [IO.File]::AppendAllText($log, $m + "`n", $utf8NoBom) }
function Say([string]$m) { Write-Host "[verify] $m"; Write-LogLine "[verify] $m" }
# Runs a command line through cmd (stderr merged without PowerShell error records); shows and logs every line.
function Invoke-Logged([string]$line) {
    cmd /c "$line 2>&1" | ForEach-Object { Write-Host $_; Write-LogLine "$_" }
    return $LASTEXITCODE
}

# Preflight first (scripts\preflight.py): Python, git checkout, click clone and its pinned origin/main, Docker daemon,
# compose plugin, paths, disk. A missing piece is reported in seconds, not after a 40-minute run.
# $env:TFACTORY_SKIP_PREFLIGHT = '1' skips it.
$preflight = Join-Path $repo 'scripts\preflight.py'
if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) {
    Say "$Python not found; pass -Python <path of a Python 3.11+ python.exe>"; exit 2
}
if ($env:TFACTORY_SKIP_PREFLIGHT -ne '1') {
    $env:PYTHONUTF8 = '1'
    $mode = if ($Docker) { 'docker' } else { 'native' }
    $preOut = & $Python $preflight --mode $mode --repo $repo --click $ClickSrc --work $Work
    $preCode = $LASTEXITCODE
    $preOut | ForEach-Object { Write-Host $_; Write-LogLine "$_" }
    if ($preCode -ne 0) { Say "preflight failed (exit $preCode): fix the FAIL lines above, then run again"; exit 2 }
}

Say "repository: $repo (HEAD $(git -C $repo rev-parse HEAD))"
git clone -q $repo $clone
if ($LASTEXITCODE -ne 0) { Say 'git clone failed'; exit 2 }
New-Item -ItemType Junction -Path (Join-Path $Work 'click-src') -Target $ClickSrc | Out-Null
Say "fresh clone: $clone; click clone linked at $(Join-Path $Work 'click-src') -> $ClickSrc"

# Strict replay, and no key anywhere: the clone has no .env, and the variable is removed for the child processes.
$env:TFACTORY_LLM_MODE = 'replay'
Remove-Item Env:TFACTORY_REPLAY_FALLBACK -ErrorAction SilentlyContinue
Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
$env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'
$commit = 'cf19179e8e2fd54c601378cec9e0d21bb12b6fb1'
$click = Join-Path $Work 'click-src'

Push-Location $clone
try {
    # The committed run's own options (evidence/run-summary.json, "options"), so the replay repeats the same command.
    $committedSummary = git show 'HEAD:evidence/run-summary.json' | Out-String | ConvertFrom-Json
    $runOptions = ''
    if ($committedSummary.options) { foreach ($x in @($committedSummary.options.exclude)) { if ($x) { $runOptions += " --exclude $x" } } }
    if ($committedSummary.options) { foreach ($x in @($committedSummary.options.issue_style)) { if ($x) { $runOptions += " --issue-style $x" } } }
    Say "run options of the committed run:$(if ($runOptions) { $runOptions } else { ' none' })"
    if ($Docker) {
        $env:CLICK_SRC = $click
        Say 'running scripts\docker-run.ps1 all (prepare + run --count 5 + report in the tfactory container)'
        $code = Invoke-Logged "powershell -NoProfile -ExecutionPolicy Bypass -File scripts\docker-run.ps1 all$runOptions"
    } else {
        Say "creating a venv and installing the pipeline ($Python)"
        & $Python -m venv .venv 2>&1 | ForEach-Object { Write-Host $_; Write-LogLine "$_" }
        if (-not (Test-Path '.venv\Scripts\python.exe')) { Say "$Python -m venv failed; see $log"; exit 2 }
        if ((Invoke-Logged '.venv\Scripts\python.exe -m pip install -q -e .') -ne 0) { Say "pip install -e . failed (network?); see $log"; exit 2 }
        if ((Invoke-Logged ".venv\Scripts\python.exe `"$preflight`" --installed") -ne 0) { Say "the venv lacks Harbor 0.25.x or tfactory; see $log"; exit 2 }
        Say 'tfactory prepare'
        $code = Invoke-Logged ".venv\Scripts\tfactory.exe prepare --repo `"$click`" --commit $commit"
        if ($code -eq 0) {
            Say 'tfactory run --count 5 (strict replay)'
            $code = Invoke-Logged ".venv\Scripts\tfactory.exe run --repo `"$click`" --count 5$runOptions"
            $null = Invoke-Logged '.venv\Scripts\tfactory.exe report'
        }
    }
    Say "pipeline exit code: $code"

    $checks = [ordered]@{}
    $summary = Get-Content 'evidence\run-summary.json' -Raw -Encoding utf8 | ConvertFrom-Json
    $checks['five tasks built'] = (@($summary.built).Count -eq 5)
    $checks['nop 0.0 and oracle 1.0 for every task'] = (@($summary.built | Where-Object { $_.nop -ne 0.0 -or $_.oracle -ne 1.0 }).Count -eq 0)
    $checks['no live model call'] = ($summary.llm_this_run.live_calls -eq 0)
    $checks['zero replay fallbacks'] = ($summary.llm_this_run.replay_fallbacks -eq 0)
    $changedTasks = @(git -c core.autocrlf=false status --porcelain -- tasks)
    $checks['tasks/ byte-identical to the committed folders'] = ($changedTasks.Count -eq 0)
    $recorded = (git show 'HEAD:evidence/stages/llm-requests.json' | Out-String | ConvertFrom-Json) | ForEach-Object { $_.request }
    $replayed = (Get-Content 'evidence\stages\llm-requests.json' -Raw -Encoding utf8 | ConvertFrom-Json) | ForEach-Object { $_.request }
    $checks['same model request sequence as the recorded run'] = (($recorded -join ',') -eq ($replayed -join ','))
    $changedEvidence = @(git -c core.autocrlf=false status --porcelain -- evidence | Where-Object { $_ -match '(test_lists|offline|mutation)\.json' })

    $ok = ($code -eq 0)
    foreach ($k in $checks.Keys) { Say ("{0,-50} {1}" -f $k, $(if ($checks[$k]) { 'yes' } else { 'NO' })); $ok = $ok -and $checks[$k] }
    if ($changedTasks.Count) { Say ('changed task files: ' + ($changedTasks -join '; ')) }
    Say ("test lists, offline and mutation results that differ from the committed ones: " + $(if ($changedEvidence.Count) { $changedEvidence -join '; ' } else { 'none' }))
    Say ("model requests: {0} recorded, {1} replayed, {2} exact cache hits" -f @($recorded).Count, @($replayed).Count, $summary.llm_this_run.exact_cache_hits)
    $minutes = [math]::Round(((Get-Date) - $started).TotalMinutes, 1)
    $result = [ordered]@{ result = $(if ($ok) { 'PASS' } else { 'FAIL' }); mode = $(if ($Docker) { 'container (scripts/docker-run.ps1 all)' } else { 'native venv' });
        repository_head = (git rev-parse HEAD); pipeline_exit_code = $code; minutes = $minutes; checks = $checks;
        changed_task_files = $changedTasks; changed_evidence_results = $changedEvidence;
        exact_cache_hits = $summary.llm_this_run.exact_cache_hits; replay_fallbacks = $summary.llm_this_run.replay_fallbacks;
        host = "$([Environment]::OSVersion.VersionString), PowerShell $($PSVersionTable.PSVersion), $(docker version --format '{{.Server.Os}}/{{.Server.Arch}} Docker {{.Server.Version}}')" }
    [IO.File]::WriteAllText((Join-Path $Work 'verify-result.json'), ($result | ConvertTo-Json -Depth 4) + "`n", $utf8NoBom)
    Say "$($result.result) in $minutes minutes (details: $(Join-Path $Work 'verify-result.json'))"
} finally {
    Pop-Location
}
if ($EvidenceDir) {
    $dest = if ([IO.Path]::IsPathRooted($EvidenceDir)) { $EvidenceDir } else { Join-Path $repo $EvidenceDir }
    New-Item -ItemType Directory -Force $dest | Out-Null
    $name = if ($Docker) { 'container' } else { 'native' }
    Copy-Item $log (Join-Path $dest "verify-$name-windows.log")
    Copy-Item (Join-Path $Work 'verify-result.json') (Join-Path $dest "verify-$name-windows.json")
}
if ($ok) { exit 0 } else { exit 1 }
