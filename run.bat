@echo off
setlocal
cd /d "%~dp0"
py -3 screenshot_qa.py
if errorlevel 1 (
  echo.
  echo Launch failed. Check Python and Pillow installation.
  pause
)
