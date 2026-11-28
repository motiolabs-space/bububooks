#!/usr/bin/env bash
# BubuBook installer for macOS and Linux: install, repair, or update.
#
#   bash pasang.sh
#
# It finds Python 3.12+, creates .venv in this folder, installs the locked dependencies
# with uv, and runs `bububook doctor`. It never touches data/ and can be run again.
# Written for bash 3.2 (macOS). The same steps as "Pasang BubuBook.bat".
set -u

cd "$(dirname "$0")" || exit 1

# The same version as the Dockerfile (a test compares them).
UV_VERSION="0.13.9"
PY_CHECK='import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)'

echo
echo " ===================================="
echo "   Pasang BubuBook"
echo " ===================================="
echo

if [ ! -f pyproject.toml ] || [ ! -d backend/bububook ]; then
  echo " Berkas BubuBook belum lengkap di folder ini."
  echo " Ekstrak dulu berkas zip-nya, lalu jalankan pasang.sh dari folder hasilnya."
  exit 1
fi

echo " Pemasangan butuh internet (sekali ini saja) dan beberapa menit."
echo " Catatan keuanganmu di folder \"data\" tidak diubah."
echo

# ---- 1. Python ---------------------------------------------------------------------
echo " [1/4] Mencari Python..."
PYTHON=""
for candidate in python3 python python3.14 python3.13 python3.12; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c "$PY_CHECK" >/dev/null 2>&1; then
    PYTHON="$candidate"
    break
  fi
done
if [ -z "$PYTHON" ]; then
  echo
  echo " BubuBook butuh Python 3.12 atau lebih baru, dan itu belum ada di komputer ini."
  echo " Cara memasangnya:"
  echo "   macOS : unduh dari https://www.python.org/downloads/ lalu jalankan pemasangnya."
  echo "   Linux : pakai pengelola paket, misalnya: sudo apt install python3 python3-venv"
  echo " Sesudah itu jalankan lagi: bash pasang.sh"
  exit 2
fi
echo "       Python ditemukan."

# ---- 2. The private environment (.venv) -------------------------------------------
echo " [2/4] Menyiapkan folder program (.venv)..."
venv_python() {
  if [ -x .venv/bin/python ]; then
    echo ".venv/bin/python"
  elif [ -x .venv/Scripts/python.exe ]; then
    echo ".venv/Scripts/python.exe" # Git Bash on Windows
  fi
}
VPY="$(venv_python)"
if [ -z "$VPY" ] || ! "$VPY" -c "$PY_CHECK" >/dev/null 2>&1; then
  if ! "$PYTHON" -m venv --clear .venv; then
    echo
    echo " Folder program (.venv) tidak bisa disiapkan."
    echo " Di Debian atau Ubuntu, pasang dulu: sudo apt install python3-venv"
    echo " Kalau BubuBook sedang berjalan, hentikan dulu (Ctrl+C di terminalnya)."
    exit 1
  fi
  VPY="$(venv_python)"
fi
BIN="$(dirname "$VPY")"

# ---- 3. Dependencies ----------------------------------------------------------------
echo " [3/4] Mengunduh dan memasang bahan-bahan BubuBook. Mohon tunggu..."
install_failed() {
  echo
  echo " Pemasangan belum berhasil. Dua penyebab yang paling sering:"
  echo "   1. Internet terputus atau lambat. Periksa sambungan internet."
  echo "   2. BubuBook sedang berjalan. Hentikan dulu (Ctrl+C di terminalnya)."
  echo " Sesudah itu jalankan lagi: bash pasang.sh (aman diulang)."
  exit 3
}
export PIP_DISABLE_PIP_VERSION_CHECK=1
"$VPY" -m pip install --quiet "uv==$UV_VERSION" || install_failed
# uv must use this folder's .venv and the Python found above, and download no other.
unset VIRTUAL_ENV
export UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_NO_PROGRESS=1
# --inexact: uv itself was installed with pip above and must stay.
"$BIN/uv" sync --locked --no-dev --inexact --quiet || install_failed
if [ ! -x "$BIN/bububook" ] && [ ! -x "$BIN/bububook.exe" ]; then
  install_failed
fi

# ---- 4. Check -----------------------------------------------------------------------
echo " [4/4] Memeriksa hasil pemasangan..."
if ! "$BIN/bububook" doctor >/dev/null 2>&1; then
  echo "       Ada yang perlu diperiksa:"
  echo
  "$BIN/bububook" doctor
  echo
  echo " Baris bertanda [!!] di atas perlu dibereskan (biasanya isi berkas .env)."
  exit 1
fi
if [ ! -f frontend/dist/index.html ]; then
  echo
  echo " Tampilan BubuBook (frontend/dist) tidak ada di folder ini."
  echo " Pakai berkas zip rilis BubuBook, bukan salinan kode sumbernya."
  exit 1
fi
echo "       Pemeriksaan: semua siap."

echo
echo " Selesai. BubuBook sudah terpasang."
echo
echo " Cara membuka, dari folder ini:"
echo "   bash jalankan.sh"
echo " Jangan pindahkan atau ganti nama folder ini. Kalau terpaksa, jalankan"
echo " lagi: bash pasang.sh"
