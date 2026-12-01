@echo off
title Autonomous AI Live Stream Clipping System
cd /d "%~dp0"
echo =====================================================================
echo           AUTONOMOUS AI LIVE STREAM CLIPPING SYSTEM
echo =====================================================================
echo.
.venv\Scripts\python.exe app\pipeline.py %*
pause
