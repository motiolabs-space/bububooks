@echo off
rem BubuBook installer for Windows: double-click to install, repair, or update.
rem
rem It finds Python 3.12+, creates .venv in this folder, installs the locked
rem dependencies with uv, runs `bububook doctor`, and creates the shortcuts.
rem It never touches data\ and can be run again at any time.
rem
rem Flags (for automated tests): /quiet (no questions, no pause), /noshortcut.
rem BUBU_SHORTCUT_DIR: write the shortcut into that folder instead of the Desktop and
rem the Start Menu.
rem
rem All paths are relative to this folder (after the cd below), so a folder name with
rem spaces or brackets is safe. Keep this file ASCII and free of delayed expansion.
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
title Pasang BubuBook

rem The same version as the Dockerfile (a test compares them).
set "UV_VERSION=0.13.9"
set "PY_CHECK=import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)"

set "QUIET="
set "NOSHORTCUT="
:read_args
if "%~1"=="" goto args_done
if /i "%~1"=="/quiet" set "QUIET=1"
if /i "%~1"=="/noshortcut" set "NOSHORTCUT=1"
shift
goto read_args
:args_done

echo.
echo  ====================================
echo    Pasang BubuBook
echo  ====================================
echo.

if not exist "pyproject.toml" goto not_unpacked
if not exist "backend\bububook" goto not_unpacked

echo  Pemasangan butuh internet (sekali ini saja) dan beberapa menit.
echo  Catatan keuanganmu di folder "data" tidak diubah.
echo.

rem ---- 1. Python ------------------------------------------------------------------
echo  [1/4] Mencari Python...
set "PYCMD="
call :find_python
if defined PYCMD goto have_python

echo.
echo  BubuBook butuh Python 3.12 atau lebih baru, dan itu belum ada di komputer ini.
echo  Python adalah program gratis yang dipakai BubuBook untuk berjalan.
echo.
if defined QUIET goto python_help
where winget >nul 2>&1
if errorlevel 1 goto python_help

set "ANSWER="
set /p "ANSWER=  Pasang Python sekarang secara otomatis? Ketik Y lalu Enter (atau T untuk batal): "
if /i "%ANSWER%"=="y" goto winget_python
if /i "%ANSWER%"=="ya" goto winget_python
goto python_help

:winget_python
echo.
echo  Memasang Python lewat winget (bawaan Windows). Kalau ada pertanyaan
echo  persetujuan, ketik Y lalu Enter.
echo.
winget install --id Python.Python.3.12 -e
echo.
call :find_python
if defined PYCMD goto have_python
echo  Python sudah dicoba dipasang, tetapi jendela ini belum bisa melihatnya.
echo  Tutup jendela ini, lalu klik dua kali "Pasang BubuBook.bat" sekali lagi.
set "CODE=2"
goto finish

:python_help
echo  Cara memasang Python sendiri:
echo    1. Buka https://www.python.org/downloads/ lalu unduh Python untuk Windows.
echo    2. Jalankan berkas unduhannya, centang "Add python.exe to PATH", klik Install Now.
echo    3. Setelah selesai, klik dua kali "Pasang BubuBook.bat" sekali lagi.
set "CODE=2"
goto finish

:have_python
echo        Python ditemukan.

rem ---- 2. The private environment (.venv) ----------------------------------------
echo  [2/4] Menyiapkan folder program (.venv)...
if not exist ".venv\Scripts\python.exe" goto make_venv
".venv\Scripts\python.exe" -c "%PY_CHECK%" >nul 2>&1
if not errorlevel 1 goto venv_ok
rem The old environment no longer works (Python was removed or replaced): rebuild it.
%PYCMD% -m venv --clear .venv
if errorlevel 1 goto venv_fail
goto venv_ok
:make_venv
%PYCMD% -m venv .venv
if errorlevel 1 goto venv_fail
:venv_ok

rem ---- 3. Dependencies -------------------------------------------------------------
echo  [3/4] Mengunduh dan memasang bahan-bahan BubuBook. Mohon tunggu...
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
".venv\Scripts\python.exe" -m pip install --quiet "uv==%UV_VERSION%"
if errorlevel 1 goto install_fail
rem uv must use this folder's .venv and the Python found above, and download no other.
set "VIRTUAL_ENV="
set "UV_PYTHON_DOWNLOADS=never"
set "UV_LINK_MODE=copy"
set "UV_NO_PROGRESS=1"
rem --inexact: uv itself was installed with pip above and must stay.
".venv\Scripts\uv.exe" sync --locked --no-dev --inexact --quiet
if errorlevel 1 goto install_fail
if not exist ".venv\Scripts\bububook.exe" goto install_fail

rem ---- 4. Check --------------------------------------------------------------------
echo  [4/4] Memeriksa hasil pemasangan...
".venv\Scripts\bububook.exe" doctor >nul 2>&1
if errorlevel 1 goto doctor_fail
if not exist "frontend\dist\index.html" goto no_frontend
echo        Pemeriksaan: semua siap.

rem ---- Shortcuts -------------------------------------------------------------------
if defined NOSHORTCUT goto done
set "BUBU_ROOT=%CD%"
set "BUBU_ICON=%CD%\.venv\bububook.ico"
set "BUBU_ICON_SRC=%CD%\mascots\bubu\bubu-avatar.webp"
rem The icon is the avatar of the default pack, converted with Pillow (already a
rem dependency). Without it the shortcut keeps the default icon.
if exist "mascots\bubu\bubu-avatar.webp" ".venv\Scripts\python.exe" -c "import os; from PIL import Image; im = Image.open(os.environ['BUBU_ICON_SRC']).convert('RGBA'); side = max(im.size); canvas = Image.new('RGBA', (side, side), (0, 0, 0, 0)); canvas.paste(im, ((side - im.width) // 2, (side - im.height) // 2)); canvas.save(os.environ['BUBU_ICON'], format='ICO', sizes=[(256, 256), (64, 64), (48, 48), (32, 32), (16, 16)])" >nul 2>&1
powershell -NoProfile -NonInteractive -Command "$ErrorActionPreference = 'Stop'; if ($env:BUBU_SHORTCUT_DIR) { $dirs = @($env:BUBU_SHORTCUT_DIR) } else { $dirs = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) }; $shell = New-Object -ComObject WScript.Shell; foreach ($dir in $dirs) { $link = $shell.CreateShortcut((Join-Path $dir 'BubuBook.lnk')); $link.TargetPath = (Join-Path $env:BUBU_ROOT 'Jalankan BubuBook.bat'); $link.WorkingDirectory = $env:BUBU_ROOT; $link.Description = 'Buka BubuBook'; if (Test-Path -LiteralPath $env:BUBU_ICON) { $link.IconLocation = $env:BUBU_ICON }; $link.Save() }" >nul 2>&1
if errorlevel 1 goto shortcut_fail
echo        Ikon "BubuBook" dibuat di Desktop dan di menu Start.
goto done

:shortcut_fail
echo        Ikon di Desktop tidak bisa dibuat. Tidak apa-apa: pakai
echo        "Jalankan BubuBook.bat" di folder ini.

:done
echo.
echo  Selesai. BubuBook sudah terpasang.
echo.
if defined NOSHORTCUT goto done_no_icon
echo  Cara membuka: klik dua kali ikon "BubuBook" di Desktop,
echo  atau "Jalankan BubuBook.bat" di folder ini.
goto done_end
:done_no_icon
echo  Cara membuka: klik dua kali "Jalankan BubuBook.bat" di folder ini.
:done_end
echo  Jangan pindahkan atau ganti nama folder ini. Kalau terpaksa, jalankan
echo  "Pasang BubuBook.bat" sekali lagi sesudahnya.
set "CODE=0"
goto finish

rem ---- Problems ----------------------------------------------------------------------
:not_unpacked
echo  Berkas BubuBook belum lengkap di folder ini.
echo  Kalau kamu membuka berkas zip-nya langsung: tutup dulu, klik kanan berkas zip,
echo  pilih "Extract All" (Ekstrak Semua), lalu jalankan "Pasang BubuBook.bat" dari
echo  folder hasil ekstraknya.
set "CODE=1"
goto finish

:venv_fail
echo.
echo  Folder program (.venv) tidak bisa disiapkan.
echo  Kalau BubuBook sedang terbuka, tutup dulu dengan "Hentikan BubuBook.bat",
echo  lalu jalankan "Pasang BubuBook.bat" sekali lagi.
set "CODE=1"
goto finish

:install_fail
echo.
echo  Pemasangan belum berhasil. Dua penyebab yang paling sering:
echo    1. Internet terputus atau lambat. Periksa sambungan internet.
echo    2. BubuBook sedang terbuka. Tutup dulu dengan "Hentikan BubuBook.bat".
echo  Sesudah itu jalankan "Pasang BubuBook.bat" sekali lagi. Aman diulang.
set "CODE=3"
goto finish

:doctor_fail
echo        Ada yang perlu diperiksa:
echo.
".venv\Scripts\bububook.exe" doctor
echo.
echo  Baris bertanda [!!] di atas perlu dibereskan (biasanya isi berkas .env).
set "CODE=1"
goto finish

:no_frontend
echo.
echo  Tampilan BubuBook (frontend\dist) tidak ada di folder ini.
echo  Pakai berkas zip rilis BubuBook, bukan salinan kode sumbernya.
set "CODE=1"
goto finish

:finish
echo.
if not defined QUIET pause
exit /b %CODE%

rem ---- Helpers -----------------------------------------------------------------------
rem Sets PYCMD to a command that runs Python 3.12+. The Microsoft Store stub named
rem python.exe exits with an error when given arguments, so it fails this test too.
:find_python
call :try_python py -3
if not defined PYCMD call :try_python python
if not defined PYCMD call :try_python python3
if not defined PYCMD if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" call :try_python "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
exit /b 0

:try_python
call %* -c "%PY_CHECK%" >nul 2>&1
if not errorlevel 1 set "PYCMD=%*"
exit /b 0
