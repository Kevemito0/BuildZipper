@echo off
setlocal
cd /d "%~dp0"

echo [1/3] Python sanal ortami olusturuluyor (.venv)...
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m venv .venv
) else (
    python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo HATA: Python bulunamadi.
    echo https://www.python.org/downloads/ adresinden Python 3 kurun.
    echo Kurulumda "Add python.exe to PATH" kutusunu isaretlemeyi unutmayin.
    pause
    exit /b 1
)

echo [2/3] Gerekli paketler yukleniyor...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo HATA: Paketler yuklenemedi. Internet baglantinizi kontrol edin.
    pause
    exit /b 1
)

echo [3/3] Ayar dosyalari hazirlaniyor...
if not exist config.json copy config.example.json config.json >nul
if not exist secrets mkdir secrets

echo.
echo Kurulum tamam!
echo Simdi README'deki "Google Drive baglantisi" ve "GitHub token" adimlarini yapin.
pause
