@echo off
title Graphics Studio
REM Opens Graphics Studio in your browser (http://localhost:8772): view, re-time, edit and export the weather graphics.
REM Close this window to stop it.
cd /d "%~dp0"
call conda activate wxgfx 2>nul
python graphics_studio.py
if errorlevel 1 pause
