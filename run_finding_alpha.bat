@echo off
title Finding Alpha - Professional Financial Research Terminal
color 0B
cd /d "%~dp0"

echo ===============================================================================
echo                FINDING ALPHA - PROFESSIONAL TERMINAL LAUNCHER
echo                         v2.0 — WITH BUFFET SCREENER
echo ===============================================================================
echo.

set "PATH=C:\Program Files\nodejs;%PATH%"

REM Detect Local IP for Mobile LAN Access
set LOCAL_IP=localhost
for /f "tokens=4" %%a in ('route print ^| findstr 0.0.0.0 ^| findstr /v "255.255.255.255"') do (
    if not "%%a"=="" set LOCAL_IP=%%a
)

echo [1/3] Python environment check...
set PYTHON_EXE=C:\Users\DELL\Desktop\stock-dashboard\pyenv\python.exe

if not exist "%PYTHON_EXE%" (
    echo Error: Python not found at %PYTHON_EXE%
    pause
    exit /b 1
)

echo [2/3] Starting FastAPI Backend on port 8000...
start "Finding Alpha - Backend" /min cmd /c "cd /d "%~dp0backend" && "%PYTHON_EXE%" -m uvicorn main:app --host 0.0.0.0 --port 8000"

echo [3/3] Starting Vite Frontend on port 5173...
start "Finding Alpha - Frontend" /min cmd /c "cd /d "%~dp0frontend" && set "PATH=C:\Program Files\nodejs;%PATH%" && node ".\node_modules\vite\bin\vite.js" --host 0.0.0.0 --port 5173"

echo.
echo ===============================================================================
echo   FINDING ALPHA IS NOW RUNNING!
echo ===============================================================================
echo.
echo   [LAPTOP ACCESS]
echo   - Web Terminal:          http://localhost:5173
echo   - Buffet Screener:       http://localhost:5173/buffet
echo   - Backtest Agent:        http://localhost:5173/backtest
echo   - Unified Server:        http://localhost:8000
echo   - Backend API Docs:      http://localhost:8000/docs
echo.
echo   [MOBILE / LAN ACCESS (Same Wi-Fi)]
echo   - Open your phone browser and go to:
echo     http://%LOCAL_IP%:5173
echo   - Buffet Screener:       http://%LOCAL_IP%:5173/buffet
echo   - Backtest Agent:        http://%LOCAL_IP%:5173/backtest
echo.
echo   NEW MODULES:
echo   - /buffet   : Buffet Screener (Whole US 10k+ & India 2.6k+ NSE/BSE + 3-Stmt DCF)
echo   - /news     : Global Wire + Market Brief "In a Nutshell" (Daily 24h | Weekly 7d)
echo   - /backtest : Historical SEC + Yahoo Split-Aware Backtesting Agent
echo   - /stock/X  : Stock Detail -> 3-Stmt DCF & Audit Tab (SEC XBRL + Ind-AS)
echo.
echo   Tip: On your phone, tap "Add to Home Screen" to install it as an app!
echo   Tip: APK build command is in finding-alpha/README.md
echo ===============================================================================
echo.

timeout /t 3 >nul
start http://localhost:5173

echo Press any key to stop all Finding Alpha services...
pause >nul

echo Stopping services...
taskkill /f /im uvicorn.exe >nul 2>&1
taskkill /f /im node.exe >nul 2>&1
echo Done!
