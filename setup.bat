@echo off
setlocal
cd /d "%~dp0"

echo [1/3] Creating the Python virtual environment (.venv)...
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && py -3 -m venv .venv
) else (
    python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo ERROR: Python 3.10 or newer was not found.
    echo Install it from https://www.python.org/downloads/
    echo During setup, tick the "Add python.exe to PATH" box.
    pause
    exit /b 1
)

echo [2/3] Installing the required packages...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo ERROR: Could not install the packages. Check your internet connection.
    pause
    exit /b 1
)

echo [3/3] Preparing folders...
if not exist secrets mkdir secrets

echo.
echo Setup complete!
if exist config.json (
    echo Next: buildzipper.bat check
    pause
    exit /b 0
)
choice /C YN /M "Run the setup wizard now (GitHub repo, token, Google Drive)"
if errorlevel 2 (
    echo You can run it later with: buildzipper.bat init
) else (
    call buildzipper.bat init
)
pause
