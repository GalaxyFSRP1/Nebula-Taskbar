@echo off
title NebulaMapper Taskbar
if not exist "%~dp0files\uninstall.ps1" (
  echo Please extract the whole zip first: right-click it and choose "Extract All".
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0files\uninstall.ps1" %*
echo.
pause
