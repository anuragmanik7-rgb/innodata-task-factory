# Run the task factory inside its container (Windows, Docker Desktop).
#
#   scripts\docker-run.ps1 all [run options]   prepare + run --count 5 [run options] + report, at the pinned click commit
#   scripts\docker-run.ps1 <tfactory args...>  anything else is passed straight to the tfactory command
#
# Environment: CLICK_SRC (path of the click clone, default ..\click-src), ANTHROPIC_API_KEY (or a .env file in the
# repository), TFACTORY_LLM_MODE=replay to reuse the recorded model responses without a key.
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$clickDir = if ($env:CLICK_SRC) { $env:CLICK_SRC } else { Join-Path $repo '..\click-src' }
$click = (Resolve-Path $clickDir).Path
$commit = 'cf19179e8e2fd54c601378cec9e0d21bb12b6fb1'   # pallets/click 8.5.1

# C:\Users\me\x -> /c/Users/me/x : Docker Desktop reads that form as the Windows path, and it is the same
# string inside the container, so Harbor's mount sources resolve on the host.
function ConvertTo-DockerPath([string]$p) { '/' + $p.Substring(0, 1).ToLower() + $p.Substring(2).Replace('\', '/') }
$repoD = ConvertTo-DockerPath $repo
$clickD = ConvertTo-DockerPath $click

docker build -q -t tfactory $repo | Out-Null

function Invoke-Factory {
    docker run --rm `
        -v /var/run/docker.sock:/var/run/docker.sock `
        -v "${repo}:${repoD}" -v "${click}:${clickD}" -w $repoD `
        -e PYTHONPATH=$repoD -e ANTHROPIC_API_KEY -e TFACTORY_LLM_MODE -e TFACTORY_BUDGET_USD -e TFACTORY_MODEL `
        tfactory @args
    if ($LASTEXITCODE -ne 0) { throw "tfactory exited with $LASTEXITCODE" }
}

if ($args.Count -gt 0 -and $args[0] -eq 'all') {
    Invoke-Factory prepare --repo $clickD --commit $commit
    $runOptions = @($args | Select-Object -Skip 1)   # e.g. --exclude ID, passed to tfactory run
    Invoke-Factory run --repo $clickD --count 5 @runOptions
    Invoke-Factory report
} else {
    Invoke-Factory @args
}
