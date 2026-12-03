@echo off
setlocal enabledelayedexpansion

set PORT=8765
set SERVER_DIR=%~dp0
set PYTHON_EXE=python
set "TAILSCALE_EXE=C:\Program Files\Tailscale\tailscale.exe"

echo [Remote Play] Starting server on port %PORT%...

:: Kill anything holding the port
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":%PORT% "') do (
    if not "%%a"=="0" taskkill /F /T /PID %%a >nul 2>&1
)

timeout /t 2 >nul

:: Start server.py detached in the background
cd /d "%SERVER_DIR%"
where %PYTHON_EXE% >nul 2>&1 || set PYTHON_EXE=py
start "" /b "%PYTHON_EXE%" server.py >nul 2>&1

timeout /t 2 >nul

:: Enable Tailscale Funnel (exposes localhost:%PORT% to the internet)
if exist "%TAILSCALE_EXE%" (
    echo [Remote Play] Enabling Tailscale Funnel...
    "%TAILSCALE_EXE%" funnel reset >nul 2>&1
    "%TAILSCALE_EXE%" funnel --bg https+insecure://localhost:%PORT%
    echo [Remote Play] Funnel status:
    "%TAILSCALE_EXE%" funnel status
) else (
    echo [Remote Play] Tailscale not found at "%TAILSCALE_EXE%"
    echo [Remote Play] Install Tailscale to enable remote access, or connect via ws://localhost:%PORT%
)

echo.
echo [Remote Play] Server running. Open index.html and connect to:
echo [Remote Play]   ws://localhost:%PORT%   (local)
echo [Remote Play]   wss://<your-tailscale-url> (remote via Funnel)
echo.
pause
