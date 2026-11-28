@echo off
rem BubuBook launcher for Windows: double-click to open BubuBook.
rem
rem If BubuBook already answers on its port, only the browser is opened. Otherwise the
rem app is started in a minimized window (closing that window stops BubuBook), and the
rem browser opens once /api/health answers. The port comes from the app's own settings
rem (BUBU_PORT in the environment or in .env, default 8787).
rem
rem BUBU_NO_BROWSER=1 skips opening the browser (for automated tests).
rem "/serve" is internal: it is what runs inside the minimized window.
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if /i "%~1"=="/serve" goto serve
title BubuBook

if not exist ".venv\Scripts\bububook.exe" goto not_installed

set "PORT="
for /f "usebackq delims=" %%p in (`call ".venv\Scripts\python.exe" -c "from bububook.core.settings import get_settings; print(get_settings().port)" 2^>nul`) do set "PORT=%%p"
if not defined PORT goto broken
set "BUBU_URL=http://127.0.0.1:%PORT%"
set "BUBU_CHECK_PORT=%PORT%"

call :healthy
if not errorlevel 1 goto open

rem Something else that listens on the port would make BubuBook fail to start.
".venv\Scripts\python.exe" -c "import os, socket, sys; s = socket.socket(); s.settimeout(2); sys.exit(0 if s.connect_ex(('127.0.0.1', int(os.environ['BUBU_CHECK_PORT']))) == 0 else 1)" >nul 2>&1
if not errorlevel 1 goto port_taken

echo.
echo  Membuka BubuBook, mohon tunggu sebentar...
start "BubuBook" /min cmd /c call "%~f0" /serve

set /a TRIES=0
:wait
call :healthy
if not errorlevel 1 goto open
set /a TRIES+=1
if %TRIES% geq 90 goto too_slow
ping -n 2 127.0.0.1 >nul
goto wait

:open
if not defined BUBU_NO_BROWSER start "" "%BUBU_URL%/"
echo  BubuBook terbuka di %BUBU_URL%
exit /b 0

rem ---- Problems ----------------------------------------------------------------------
:not_installed
echo.
echo  BubuBook belum dipasang di folder ini.
echo  Klik dua kali "Pasang BubuBook.bat" dulu, lalu coba lagi.
goto fail

:broken
echo.
echo  Pengaturan BubuBook tidak bisa dibaca.
echo  Jalankan "Pasang BubuBook.bat" sekali lagi untuk memperbaikinya. Kalau kamu
echo  mengubah berkas .env, periksa lagi isinya.
goto fail

:port_taken
echo.
echo  Port %PORT% di komputer ini sedang dipakai program lain, jadi BubuBook
echo  tidak bisa dibuka. Tutup program itu, atau pilih port lain: buat berkas
echo  bernama .env di folder ini berisi satu baris, misalnya BUBU_PORT=8790
goto fail

:too_slow
echo.
echo  BubuBook belum juga siap. Lihat jendela "BubuBook" yang dikecilkan di
echo  taskbar: pesan di sana menjelaskan penyebabnya.
goto fail

:fail
echo.
pause
exit /b 1

rem ---- The minimized window ----------------------------------------------------------
:serve
title BubuBook sedang berjalan - menutup jendela ini menghentikan BubuBook
echo.
echo  BubuBook sedang berjalan. Biarkan jendela ini (boleh dikecilkan).
echo  Menutup jendela ini menghentikan BubuBook.
echo.
"%~dp0.venv\Scripts\bububook.exe" start
echo.
echo  BubuBook berhenti. Kalau ini tidak disengaja, pesan di atas menjelaskan sebabnya.
pause
exit /b 0

rem ---- Helpers -----------------------------------------------------------------------
rem Errorlevel 0 when BubuBook itself answers on the port (not just any web server).
:healthy
".venv\Scripts\python.exe" -c "import json, os, sys, urllib.request as r; reply = r.build_opener(r.ProxyHandler({})).open(os.environ['BUBU_URL'] + '/api/health', timeout=3); sys.exit(0 if json.load(reply).get('app') == 'bububook' else 1)" >nul 2>&1
exit /b %errorlevel%
