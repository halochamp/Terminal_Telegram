# Install Terminal_Telegram for Windows (Windows Terminal / PowerShell / cmd.exe)
$ErrorActionPreference = "Stop"

$Src = Split-Path -Parent $MyInvocation.MyCommand.Path
$Dst = Join-Path $env:LOCALAPPDATA "Terminal_Telegram"
$App = Join-Path $Dst "app"
$Bin = Join-Path $Dst "bin"

New-Item -ItemType Directory -Force -Path $App, $Bin, (Join-Path $Dst "state"), (Join-Path $Dst "inbox") | Out-Null
$PkgDst = Join-Path $App "terminal_telegram"
if (Test-Path $PkgDst) { Remove-Item -Recurse -Force $PkgDst }
Copy-Item -Recurse -Force (Join-Path $Src "terminal_telegram") $PkgDst

@"
@echo off
set PYTHONPATH=$App
python -m terminal_telegram %*
"@ | Set-Content -Encoding ASCII (Join-Path $Bin "terminal-telegram.cmd")

@"
@echo off
set PYTHONPATH=$App
python -m terminal_telegram.reply %*
"@ | Set-Content -Encoding ASCII (Join-Path $Bin "terminal-telegram-reply.cmd")

Write-Host "Installed to $Dst"
Write-Host "Add '$Bin' to your User PATH, then run:"
Write-Host "  terminal-telegram setup --mode windows"
Write-Host "  terminal-telegram run"
