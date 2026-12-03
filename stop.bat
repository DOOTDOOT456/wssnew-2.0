@echo off
setlocal enabledelayedexpansion

set PORT=8765
set TAILSCALE_EXE="C:\Program Files\Tailscale\tailscale.exe"

echo [Remote Play] Stopping server on port %PORT%...

:: Reset Tailscale Funnel
if exist %TAILSCALE_EXE% (
    "%TAILSCALE_EXE%" funnel reset >nul 2>&1
)

:: Kill anything holding the port
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":%PORT% "') do (
    if not "%%a"=="0" taskkill /F /T /PID %%a >nul 2>&1
)

echo [Remote Play] Stopped server and Tailscale Funnel on port %PORT%.
pause
