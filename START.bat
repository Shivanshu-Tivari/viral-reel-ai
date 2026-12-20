@echo off
setlocal enabledelayedexpansion
title Viral Reel AI Launcher

echo ========================================================
echo   Viral Reel AI - Windows Launcher (No Docker / No Redis)
echo ========================================================
echo.

:: 1. Detect Python (prefer official signed Python 3.11)
set "PYTHON_EXE="
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
    set "PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
) else if exist "%USERPROFILE%\AppData\Roaming\uv\python\cpython-3.11.16-windows-x86_64-none\python.exe" (
    set "PYTHON_EXE=%USERPROFILE%\AppData\Roaming\uv\python\cpython-3.11.16-windows-x86_64-none\python.exe"
) else (
    for /f "tokens=*" %%i in ('where python 2^>nul') do (
        echo %%i | findstr /i "WindowsApps" >nul
        if errorlevel 1 (
            if not defined PYTHON_EXE set "PYTHON_EXE=%%i"
        )
    )
)

if not defined PYTHON_EXE (
    echo [ERROR] Python was not found!
    echo Please install Python 3.10+ or check C:\Users\rahul\AppData\Roaming\uv\python
    pause
    exit /b 1
)
echo [OK] Python located: %PYTHON_EXE%

:: 2. Detect Node / NPM
set "NPM_CMD="
if exist "%USERPROFILE%\.node20\node-v20.18.0-win-x64\npm.cmd" (
    set "NPM_CMD=%USERPROFILE%\.node20\node-v20.18.0-win-x64\npm.cmd"
    set "PATH=%USERPROFILE%\.node20\node-v20.18.0-win-x64;%PATH%"
) else (
    for /f "tokens=*" %%i in ('where npm.cmd 2^>nul') do (
        if not defined NPM_CMD set "NPM_CMD=%%i"
    )
)

if not defined NPM_CMD (
    echo [ERROR] Node.js / npm was not found!
    echo Please install Node 18+ or check C:\Users\rahul\.node20
    pause
    exit /b 1
)
echo [OK] NPM located: %NPM_CMD%

:: 3. Free Ports 3000 and 8001 if occupied (prevents EADDRINUSE)
echo.
echo Checking ports 3000 and 8001...
for /f "tokens=5" %%a in ('netstat -ano -p tcp ^| findstr /r ":3000[ ]" 2^>nul') do (
    if "%%a" neq "0" (
        echo Freeing port 3000 (terminating PID %%a)...
        taskkill /F /PID %%a >nul 2>&1
    )
)
for /f "tokens=5" %%a in ('netstat -ano -p tcp ^| findstr /r ":8001[ ]" 2^>nul') do (
    if "%%a" neq "0" (
        echo Freeing port 8001 (terminating PID %%a)...
        taskkill /F /PID %%a >nul 2>&1
    )
)

:: 4. Verify Bundled FFmpeg
set "ROOT_DIR=%~dp0"
if exist "%ROOT_DIR%backend\bin\ffmpeg.exe" (
    echo [OK] Bundled FFmpeg detected at backend\bin\ffmpeg.exe (no install needed).
) else (
    echo [NOTE] Bundled FFmpeg not found at backend\bin\ffmpeg.exe; falling back to system FFmpeg.
)

echo.
echo ========================================================
echo Starting Services:
echo  1. Backend API (FastAPI) on http://127.0.0.1:8001
echo  2. Frontend Studio (Next.js) on http://localhost:3000
echo.
echo Note:
echo  - Workers run inside the FastAPI process (no Celery/Redis needed).
echo  - No Docker container needed.
echo ========================================================
echo.

start "ViralReel AI - Backend (Port 8001)" cmd /k "cd /d "%ROOT_DIR%backend" && "%PYTHON_EXE%" -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload"

timeout /t 3 /nobreak >nul

start "ViralReel AI - Frontend (Port 3000)" cmd /k "cd /d "%ROOT_DIR%frontend" && "%NPM_CMD%" run dev"

echo.
echo Services launched in separate windows!
echo Once Next.js compiles, open: http://localhost:3000
echo.
pause
