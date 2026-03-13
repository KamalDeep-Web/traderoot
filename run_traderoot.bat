@echo off
REM Launcher for TradeRoot LiveEngine (entrypoint)
cd /d "D:\P. Dict\Mrket\Trade"
where python >nul 2>&1
if errorlevel 1 (
  echo Python not found. Please install Python and ensure it is on PATH.
  pause
  exit /b 1
)
python run_traderoot.py %*
if errorlevel 1 (
  echo TradeRoot exited with errors.
)
pause
