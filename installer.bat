@echo off
REM ==== NemiCLI einrichten und starten ====
REM Beim ersten Mal oeffnet sich ein Fenster und richtet alles ein
REM (installer/ersteinrichtung.py). Ist alles da, startet NemiCLI sofort.

chcp 65001 >nul
cd /d "%~dp0"
title NemiCLI
set PYTHONIOENCODING=utf-8
set "VENV_PY=%~dp0venv\Scripts\python.exe"

if not exist "%VENV_PY%" goto :einrichten
"%VENV_PY%" -c "import httpx, rich, prompt_toolkit, dotenv, textual" >nul 2>&1
if not errorlevel 1 goto :starten

:einrichten
REM Python 3.14 zuerst: dafuer gibt es alle Pakete fertig gebaut.
set "BOOT_PY="
py -3.14 -c "import sys" >nul 2>&1
if not errorlevel 1 set "BOOT_PY=py -3.14"
if defined BOOT_PY goto :fenster
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 set "BOOT_PY=py -3"
if defined BOOT_PY goto :fenster
python -c "import sys" >nul 2>&1
if not errorlevel 1 set "BOOT_PY=python"
if defined BOOT_PY goto :fenster

echo.
echo   Willkommen bei NemiCLI! Schön, dass du da bist.
echo.
echo   Mir fehlt nur noch Python, damit ich loslegen kann:
echo.
echo     1. Python 3.14 holen:  https://www.python.org/downloads/
echo     2. Beim Installieren "Add python.exe to PATH" ankreuzen.
echo     3. installer.bat noch einmal starten. Den Rest mache ich.
echo.
goto :ende

:fenster
echo.
echo   Willkommen bei NemiCLI! Gleich öffnet sich ein Fenster ...
%BOOT_PY% "%~dp0installer\ersteinrichtung.py"
if errorlevel 2 exit /b 0
if errorlevel 1 goto :ende

:starten
echo.
echo   NemiCLI startet ...  (Tippe "/" für das Menü, /exit zum Beenden)
echo.
"%VENV_PY%" "%~dp0main.py" %*

:ende
echo.
echo   Drücke eine Taste, dann schließt sich das Fenster.
pause >nul
