$Host.UI.RawUI.WindowTitle = 'tfactory - model calls and spend'
mode con: cols=120 lines=24 | Out-Null
Set-Location (Join-Path $PSScriptRoot '..\..')
while ($true) {
    Clear-Host
    $rows = @(Get-Content evidence\llm_ledger.jsonl | Where-Object { $_.Trim() } | ForEach-Object { $_ | ConvertFrom-Json })
    $spent = ($rows | Measure-Object cost_usd -Sum).Sum
    Write-Host ('Claude Sonnet 5.5 calls: {0}    spent on pipeline calls: ${1:N2} (overall cap $65.00, solver runs counted separately)' -f $rows.Count, $spent) -ForegroundColor Cyan
    Write-Host ''
    $rows | Select-Object -Last 14 @{n='time';e={$_.ts.Substring(11)}}, purpose, @{n='in';e={$_.input_tokens}}, @{n='out';e={$_.output_tokens}}, @{n='usd';e={$_.cost_usd}} | Format-Table -AutoSize
    Start-Sleep -Seconds 5
}
