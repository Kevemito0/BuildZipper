@echo off
rem Usage: buildzipper.bat upload --version 1.2.0 --windows "D:\Builds\Windows" --mac "D:\Builds\MyGame.app"
rem        buildzipper.bat godot --project "D:\Projects\MyGame"
rem        buildzipper.bat init ^| auth ^| check
setlocal
set "BZ_DIR=%~dp0"
if not exist "%BZ_DIR%.venv\Scripts\python.exe" (
    echo Run setup.bat first.
    exit /b 1
)
set "PYTHONPATH=%BZ_DIR%"
"%BZ_DIR%.venv\Scripts\python.exe" -m buildzipper %*
