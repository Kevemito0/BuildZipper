@echo off
rem Kullanim: buildzipper.bat upload --version 1.2.0 --windows "D:\Builds\Windows" --mac "D:\Builds\Oyun.app"
setlocal
set "BZ_DIR=%~dp0"
if not exist "%BZ_DIR%.venv\Scripts\python.exe" (
    echo Once setup.bat dosyasini calistirin.
    exit /b 1
)
set "PYTHONPATH=%BZ_DIR%"
"%BZ_DIR%.venv\Scripts\python.exe" -m buildzipper %*
