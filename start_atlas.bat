@echo off
title ATLAS Launcher
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_atlas.ps1"
if errorlevel 1 (
    echo.
    echo [ERROR] Failed to start ATLAS cleanly. Review the messages above.
    pause
)

