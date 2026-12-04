# Shared helpers for recording windows with ffmpeg (Windows Graphics Capture). Dot-source this file.
#   . .\demo-video\tools\win.ps1

Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class WinFind {
    public delegate bool EnumProc(IntPtr h, IntPtr l);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc p, IntPtr l);
    [DllImport("user32.dll")] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    public static long Find(string needle) {
        long found = 0;
        EnumWindows(delegate (IntPtr h, IntPtr l) {
            if (!IsWindowVisible(h)) return true;
            StringBuilder sb = new StringBuilder(256);
            GetWindowText(h, sb, 256);
            if (sb.ToString().Contains(needle)) { found = h.ToInt64(); return false; }
            return true;
        }, IntPtr.Zero);
        return found;
    }
}
"@

$script:DemoRoot = Split-Path $PSScriptRoot -Parent
$script:RawDir = Join-Path $script:DemoRoot 'raw'

function Find-WindowHandle([string]$TitlePart, [int]$WaitSeconds = 20) {
    for ($i = 0; $i -lt $WaitSeconds * 2; $i++) {
        $h = [WinFind]::Find($TitlePart)
        if ($h -ne 0) { return $h }
        Start-Sleep -Milliseconds 500
    }
    throw "window with title containing '$TitlePart' not found"
}

# Start a hidden ffmpeg that records one window into a fragmented MP4 (safe against abrupt stop). Returns the ffmpeg process.
function Start-WindowRecording([long]$Hwnd, [string]$Name, [int]$Fps = 4) {
    New-Item -ItemType Directory -Force -Path $script:RawDir | Out-Null
    $ffmpeg = (Get-Command ffmpeg -ErrorAction Stop).Source
    $src = "gfxcapture=hwnd=${Hwnd}:max_framerate=${Fps}:capture_cursor=0,hwdownload,format=bgra,pad=ceil(iw/2)*2:ceil(ih/2)*2"
    $out = Join-Path $script:RawDir ($Name + '-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.mp4')
    $ffArgs = @('-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', $src,
                '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '30', '-pix_fmt', 'yuv420p', '-g', ([string]($Fps * 2)),
                '-movflags', '+frag_keyframe+empty_moov+default_base_moof', $out)  # fragmented MP4: playable even if ffmpeg is killed
    $log = Join-Path $script:RawDir ($Name + '.log')
    $p = Start-Process -FilePath $ffmpeg -ArgumentList $ffArgs -WindowStyle Hidden -PassThru -RedirectStandardError $log
    $p.Id | Out-File -Encoding ascii (Join-Path $script:RawDir ($Name + '.pid'))
    return $p
}

function Stop-AllRecordings {
    Get-ChildItem $script:RawDir -Filter *.pid -ErrorAction SilentlyContinue | ForEach-Object {
        $procId = [int](Get-Content $_.FullName)
        Stop-Process -Id $procId -ErrorAction SilentlyContinue
        Remove-Item $_.FullName
    }
}

# Open a dedicated console window running a script, wait for it, and start recording it.
function Open-RecordedTerminal([string]$Title, [string]$ScriptFile, [string]$Name) {
    $inner = "-NoLogo -NoExit -ExecutionPolicy Bypass -File `"$ScriptFile`""
    Start-Process -FilePath conhost.exe -ArgumentList "powershell.exe $inner" | Out-Null
    $h = Find-WindowHandle $Title
    Start-WindowRecording $h $Name | Out-Null
    return $h
}
