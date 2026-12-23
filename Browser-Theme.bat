@echo off
title NebulaMapper browser theme
set "THEME=%USERPROFILE%\.config\yasb\nebula\browser-theme"
if not exist "%THEME%\manifest.json" (
  echo The theme is not there yet. Run Install.bat or Update.bat first.
  pause
  exit /b 1
)
powershell.exe -NoProfile -Command "Set-Clipboard -Value $env:THEME"
echo.
echo   Put the NebulaMapper theme in Brave, Chrome or Edge
echo.
echo   1. Open the browser and go to   brave://extensions
echo      In Chrome that is chrome://extensions, in Edge edge://extensions
echo   2. Turn on "Developer mode"
echo   3. Click "Load unpacked"
echo   4. Click the address bar of the window that opens, press Ctrl+V, press Enter,
echo      then click "Select Folder"
echo.
echo   The place of the theme is copied already:
echo   %THEME%
echo.
echo   To undo it: browser settings, Appearance, Reset to default.
echo.
pause
