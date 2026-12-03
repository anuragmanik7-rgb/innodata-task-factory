# Stop every running window recording and copy the finished MP4 files to Google Drive (Drive for desktop, drive G:).
param([string]$Destination = 'G:\My Drive\Innodata Hackathon - Task Factory Recordings')
. (Join-Path $PSScriptRoot 'win.ps1')

Stop-AllRecordings
Start-Sleep -Seconds 3

if (-not (Test-Path 'G:\My Drive')) { throw 'Google Drive is not mounted as G:. Start Google Drive for desktop.' }
$session = Join-Path $Destination (Get-Date -Format 'yyyy-MM-dd_HHmm')
New-Item -ItemType Directory -Force -Path $session | Out-Null

Get-ChildItem $script:RawDir -Filter *.mp4 | Where-Object { $_.Length -gt 1024 } | ForEach-Object {
    Copy-Item $_.FullName -Destination $session
    '{0}  {1:N1} MB' -f $_.Name, ($_.Length / 1MB)
}
"Copied to $session (Drive for desktop uploads them in the background)."
