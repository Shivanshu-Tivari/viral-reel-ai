# Viral Reel AI - PowerShell Launcher (Windows native, No Docker / No Redis)
$ErrorActionPreference = "Continue"

Write-Host "========================================================" -ForegroundColor Cyan
Write-Host "  Viral Reel AI - Windows Launcher (No Docker / No Redis)" -ForegroundColor Cyan
Write-Host "========================================================" -ForegroundColor Cyan
Write-Host ""

$rootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $rootDir) { $rootDir = (Get-Location).Path }

# 1. Locate Python (prefer official signed Python 3.11)
$pythonExe = $null
$signedPython = "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
$uvPython = "$env:USERPROFILE\AppData\Roaming\uv\python\cpython-3.11.16-windows-x86_64-none\python.exe"
if (Test-Path $signedPython) {
    $pythonExe = $signedPython
} elseif (Test-Path $uvPython) {
    $pythonExe = $uvPython
} else {
    $found = (Get-Command python -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
    if ($found -and $found -notmatch "WindowsApps") {
        $pythonExe = $found
    }
}

if (-not $pythonExe) {
    Write-Host "[ERROR] Python 3.10+ was not found!" -ForegroundColor Red
    Write-Host "Checked: $uvPython and system PATH." -ForegroundColor Yellow
    exit 1
}
Write-Host "[OK] Python: $pythonExe" -ForegroundColor Green

# 2. Locate Node / NPM
$npmCmd = $null
$node20Dir = "$env:USERPROFILE\.node20\node-v20.18.0-win-x64"
if (Test-Path "$node20Dir\npm.cmd") {
    $npmCmd = "$node20Dir\npm.cmd"
    $env:PATH = "$node20Dir;$env:PATH"
} else {
    $foundNpm = (Get-Command npm.cmd -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
    if ($foundNpm) { $npmCmd = $foundNpm }
}

if (-not $npmCmd) {
    Write-Host "[ERROR] Node.js / npm was not found!" -ForegroundColor Red
    Write-Host "Checked: $node20Dir and system PATH." -ForegroundColor Yellow
    exit 1
}
Write-Host "[OK] NPM: $npmCmd" -ForegroundColor Green

# 3. Clean up ports 3000 and 8001 to prevent EADDRINUSE
Write-Host ""
Write-Host "Checking ports 3000 and 8001..." -ForegroundColor Yellow
$busyPorts = Get-NetTCPConnection -LocalPort 3000, 8001 -ErrorAction SilentlyContinue
if ($busyPorts) {
    foreach ($conn in $busyPorts) {
        $pidToKill = $conn.OwningProcess
        if ($pidToKill -gt 0) {
            Write-Host "Freeing port $($conn.LocalPort) (terminating PID $pidToKill)..." -ForegroundColor Yellow
            Stop-Process -Id $pidToKill -Force -ErrorAction SilentlyContinue
        }
    }
}

# 4. Check bundled FFmpeg
$bundledFfmpeg = Join-Path $rootDir "backend\bin\ffmpeg.exe"
if (Test-Path $bundledFfmpeg) {
    Write-Host "[OK] Bundled FFmpeg found: $bundledFfmpeg (no external install needed)." -ForegroundColor Green
} else {
    Write-Host "[NOTE] Bundled FFmpeg not found at $bundledFfmpeg; system FFmpeg will be used." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Launching Services:" -ForegroundColor Cyan
Write-Host "  1. Backend API: http://127.0.0.1:8001 (FastAPI with in-process queue)" -ForegroundColor White
Write-Host "  2. Frontend Studio: http://localhost:3000 (Next.js)" -ForegroundColor White
Write-Host ""
Write-Host "Note: No Docker container, No Redis, and No external queue required." -ForegroundColor DarkGray
Write-Host ""

# Start Backend in new window
$backendDir = Join-Path $rootDir "backend"
Start-Process cmd.exe -ArgumentList "/k cd /d `"$backendDir`" && `"$pythonExe`" -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload" -WindowStyle Normal

Start-Sleep -Seconds 3

# Start Frontend in new window
$frontendDir = Join-Path $rootDir "frontend"
Start-Process cmd.exe -ArgumentList "/k cd /d `"$frontendDir`" && `"$npmCmd`" run dev" -WindowStyle Normal

Write-Host "Services started! Open http://localhost:3000 in your browser." -ForegroundColor Green
