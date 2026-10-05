#!/usr/bin/env bash
# macOS / Linux kurulum: bash setup.sh
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "HATA: python3 bulunamadı. https://www.python.org/downloads/ adresinden Python 3 kurun." >&2
    exit 1
fi

echo "[1/3] Python sanal ortamı oluşturuluyor (.venv)..."
"$PYTHON" -m venv .venv

echo "[2/3] Gerekli paketler yükleniyor..."
.venv/bin/python -m pip install --upgrade pip >/dev/null
.venv/bin/python -m pip install -r requirements.txt

echo "[3/3] Ayar dosyaları hazırlanıyor..."
[ -f config.json ] || cp config.example.json config.json
mkdir -p secrets
chmod +x buildzipper.sh

echo
echo "Kurulum tamam!"
echo "Şimdi README'deki 'Google Drive bağlantısı' ve 'GitHub token' adımlarını yapın."
