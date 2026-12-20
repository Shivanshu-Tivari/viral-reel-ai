@echo off
echo ====================================================
echo  Starting ViralReel AI (Local Dev Mode)
echo ====================================================

echo Starting FastAPI Backend on port 8001...
start "ViralReel Backend" cmd /k "cd /d "%~dp0backend" && "%USERPROFILE%\AppData\Roaming\uv\python\cpython-3.11.16-windows-x86_64-none\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload"

timeout /t 3 /nobreak >nul

echo Starting Next.js Frontend on port 3000...
start "ViralReel Frontend" cmd /k "cd /d "%~dp0frontend" && "%USERPROFILE%\.node20\node-v20.18.0-win-x64\npm.cmd" run dev"

echo.
echo ViralReel AI is launching!
echo  - Studio UI: http://localhost:3000
echo  - API Docs:  http://localhost:8001/docs
echo.
pause
