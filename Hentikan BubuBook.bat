@echo off
rem Stops the BubuBook that was started from this folder, and only that one: the
rem minimized window of "Jalankan BubuBook.bat" and any bububook.exe of this .venv.
rem Closing the minimized "BubuBook" window does the same.
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
title Hentikan BubuBook
set "BUBU_ROOT=%CD%"

powershell -NoProfile -NonInteractive -Command "$exe = Join-Path $env:BUBU_ROOT '.venv\Scripts\bububook.exe'; $bat = Join-Path $env:BUBU_ROOT 'Jalankan BubuBook.bat'; $found = @(Get-CimInstance Win32_Process | Where-Object { ($_.ExecutablePath -eq $exe) -or ($_.Name -eq 'cmd.exe' -and $_.CommandLine -and $_.CommandLine.Contains($bat) -and $_.CommandLine.Contains('/serve')) }); foreach ($p in $found) { & taskkill.exe /PID $p.ProcessId /T /F 2>&1 | Out-Null }; if ($found.Count -gt 0) { exit 0 } else { exit 1 }"
if errorlevel 1 goto not_running

echo.
echo  BubuBook sudah dihentikan. Catatanmu tetap tersimpan.
goto finish

:not_running
echo.
echo  BubuBook dari folder ini memang sedang tidak berjalan.

:finish
echo.
if /i not "%~1"=="/quiet" pause
exit /b 0
