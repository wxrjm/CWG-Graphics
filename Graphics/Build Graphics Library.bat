@echo off
rem Rebuilds the Graphics Library database, then opens the gallery page.
cd /d "%~dp0"
python tools\build_library.py %*
if errorlevel 1 (
  echo.
  echo Build failed - see the message above.
  pause
  exit /b 1
)
start "" "%~dp0Graphics Library.html"
