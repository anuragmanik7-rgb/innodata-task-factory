param([string]$Log = 'runs\run-all-2.log')
$Host.UI.RawUI.WindowTitle = 'tfactory - pipeline run (live log)'
mode con: cols=120 lines=32 | Out-Null
Set-Location (Join-Path $PSScriptRoot '..\..')
Write-Host 'tfactory run --repo ..\click-src --count 5      (live log)' -ForegroundColor Cyan
Write-Host ''
Get-Content $Log -Wait -Tail 40
