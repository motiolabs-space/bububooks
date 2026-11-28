#!/usr/bin/env bash
# BubuBook launcher for macOS and Linux.
#
#   bash jalankan.sh
#
# If BubuBook already answers on its port, only the browser is opened. Otherwise the app
# is started here, the browser opens once /api/health answers, and Ctrl+C stops it.
# The port comes from the app's own settings (BUBU_PORT in the environment or in .env,
# default 8787). BUBU_NO_BROWSER=1 skips opening the browser (for automated tests).
# Written for bash 3.2 (macOS). The same steps as "Jalankan BubuBook.bat".
set -u

cd "$(dirname "$0")" || exit 1

if [ -x .venv/bin/python ]; then
  BIN=".venv/bin"
elif [ -x .venv/Scripts/python.exe ]; then
  BIN=".venv/Scripts" # Git Bash on Windows
else
  BIN=""
fi
if [ -z "$BIN" ] || { [ ! -x "$BIN/bububook" ] && [ ! -x "$BIN/bububook.exe" ]; }; then
  echo
  echo " BubuBook belum dipasang di folder ini."
  echo " Jalankan dulu: bash pasang.sh"
  exit 1
fi

PORT="$("$BIN/python" -c "from bububook.core.settings import get_settings; print(get_settings().port)" 2>/dev/null | tr -d '\r')"
if [ -z "$PORT" ]; then
  echo
  echo " Pengaturan BubuBook tidak bisa dibaca."
  echo " Jalankan lagi: bash pasang.sh. Kalau kamu mengubah berkas .env, periksa lagi isinya."
  exit 1
fi
export BUBU_URL="http://127.0.0.1:$PORT"
export BUBU_CHECK_PORT="$PORT"

# Success when BubuBook itself answers on the port (not just any web server).
healthy() {
  "$BIN/python" -c "import json, os, sys, urllib.request as r; reply = r.build_opener(r.ProxyHandler({})).open(os.environ['BUBU_URL'] + '/api/health', timeout=3); sys.exit(0 if json.load(reply).get('app') == 'bububook' else 1)" >/dev/null 2>&1
}

open_browser() {
  echo " BubuBook terbuka di $BUBU_URL"
  if [ -n "${BUBU_NO_BROWSER:-}" ]; then
    return 0
  fi
  if command -v open >/dev/null 2>&1; then
    open "$BUBU_URL/" >/dev/null 2>&1 # macOS
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$BUBU_URL/" >/dev/null 2>&1 # Linux desktop
  else
    echo " Buka alamat itu di peramban."
  fi
  return 0
}

if healthy; then
  open_browser
  exit 0
fi

# Something else that listens on the port would make BubuBook fail to start.
if "$BIN/python" -c "import os, socket, sys; s = socket.socket(); s.settimeout(2); sys.exit(0 if s.connect_ex(('127.0.0.1', int(os.environ['BUBU_CHECK_PORT']))) == 0 else 1)" >/dev/null 2>&1; then
  echo
  echo " Port $PORT di komputer ini sedang dipakai program lain, jadi BubuBook"
  echo " tidak bisa dibuka. Tutup program itu, atau pilih port lain: buat berkas"
  echo " bernama .env di folder ini berisi satu baris, misalnya BUBU_PORT=8790"
  exit 1
fi

echo
echo " Membuka BubuBook, mohon tunggu sebentar..."
"$BIN/bububook" start &
APP_PID=$!
trap 'kill "$APP_PID" 2>/dev/null' INT TERM

TRIES=0
until healthy; do
  TRIES=$((TRIES + 1))
  if ! kill -0 "$APP_PID" 2>/dev/null; then
    echo
    echo " BubuBook berhenti sebelum siap. Pesan di atas menjelaskan sebabnya."
    exit 1
  fi
  if [ "$TRIES" -ge 90 ]; then
    echo
    echo " BubuBook belum juga siap. Pesan di atas menjelaskan sebabnya."
    kill "$APP_PID" 2>/dev/null
    exit 1
  fi
  sleep 1
done

open_browser
echo " Biarkan terminal ini terbuka. Tekan Ctrl+C untuk menghentikan BubuBook."
wait "$APP_PID"
echo
echo " BubuBook berhenti. Catatanmu tetap tersimpan."
