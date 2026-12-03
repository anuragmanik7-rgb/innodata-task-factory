# Record the scripted terminal demo (run-demo.ps1) in its own console window and nothing else.
#
#   record-demo.ps1 -Repo C:\path\to\fresh\clone [-Pace 1.0]
#
# Output: demo-video\raw\demo-<timestamp>.mp4 and demo-video\raw\markers.csv (both gitignored).
param(
    [Parameter(Mandatory)] [string]$Repo,
    [double]$Pace = 1.0
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'win.ps1')

$flag = Join-Path $script:RawDir 'recording-started.flag'
Remove-Item $flag, ($flag + '.done') -ErrorAction SilentlyContinue

# Larger font and a fixed window size for this console only (conhost looks the settings up by the program path it was started with).
$keyName = 'C:_Windows_System32_WindowsPowerShell_v1.0_powershell.exe'
$key = "HKCU:\Console\$keyName"
New-Item -Path $key -Force | Out-Null
Set-ItemProperty $key FaceName 'Consolas'
Set-ItemProperty $key FontFamily 54 -Type DWord
Set-ItemProperty $key FontSize 0x00160000 -Type DWord                 # 22 px high
Set-ItemProperty $key FontWeight 400 -Type DWord
Set-ItemProperty $key WindowSize 0x001E0078 -Type DWord               # 30 rows x 120 columns
Set-ItemProperty $key ScreenBufferSize 0x0BB80078 -Type DWord         # 3000 rows x 120 columns
Set-ItemProperty $key QuickEdit 0 -Type DWord

try {
    $psArgs = "powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File `"$PSScriptRoot\run-demo.ps1`" -Repo `"$Repo`" -Flag `"$flag`" -Pace $Pace"
    Start-Process -FilePath conhost.exe -ArgumentList $psArgs | Out-Null
    $h = Find-WindowHandle 'tfactory demo' 60
    Start-Sleep -Seconds 2
    $rec = Start-WindowRecording $h 'demo' 10
    Start-Sleep -Seconds 3
    Set-Content -Path $flag -Value 'go' -Encoding ascii
    while (-not (Test-Path ($flag + '.done'))) { Start-Sleep -Seconds 2 }
    Start-Sleep -Seconds 3
}
finally {
    Stop-AllRecordings
    Remove-Item $key -ErrorAction SilentlyContinue
}
Get-ChildItem $script:RawDir -Filter 'demo-*.mp4' | Sort-Object LastWriteTime | Select-Object -Last 1 | ForEach-Object { '{0}  {1:N1} MB' -f $_.FullName, ($_.Length / 1MB) }
