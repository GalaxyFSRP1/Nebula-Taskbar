@echo off
title NebulaMapper Taskbar
if not exist "%~dp0files\update.ps1" (
  echo Please extract the whole zip first: right-click it and choose "Extract All".
  pause
  exit /b 1
)
rem All on one line, because the update can replace this file while it runs.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0files\update.ps1" %* & echo. & pause & exit /b
