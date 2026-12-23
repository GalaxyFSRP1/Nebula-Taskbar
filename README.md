# NebulaMapper Taskbar

A custom taskbar for Windows 11 in deep blue, violet and crimson, with its own settings, files, notepad, calculator, task manager, search, app drawer and Alt+Tab menu. It updates itself.

![The desktop with the taskbar, status panel, settings and calculator](preview-desktop.jpg)

## Install

1. Click the green **Code** button above, then **Download ZIP**.
2. Right-click the zip in your Downloads and choose **Extract All**.
3. Open the folder and double-click **Install.bat**. If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**.
4. Click **Yes** when Windows asks for permission.

You need Windows 11. If you don't have it yet, the installer also downloads [YASB](https://github.com/amnweb/yasb) 2.0.9, the free program that draws the bar.

## Updates

You don't have to do anything. The taskbar looks here for a new version every 3 hours and after you sign in. It installs it right after you sign in, or when nobody has used the PC for 5 minutes, and never during a game or a full-screen video. Your settings stay.

Updates run on your PC without asking. If you don't want that, turn them off in **Settings > Nebula theme**, and run `Update.bat` when you do.

## Remove it

Go to **Windows Settings > Apps > Installed apps > NebulaMapper Taskbar > Uninstall**, or run `Uninstall.bat`. You get the Windows taskbar and your old settings back.

## What you get

- A bar with desktops 1 to 5, weather, live CPU, GPU, memory and disk rings, internet speed, music controls, to-do list, notes, focus timer and more
- Tap the Windows key to search apps, files and the web
- A status panel with everything about your PC in one place
- Its own Settings, Files, Notepad, Calculator and Task Manager
- A theme maker with 8 ready themes, or pick three colors yourself
- Matching themes for Terminal, VS Code, OBS and browsers

![The apps](preview-apps.jpg)

![All the popups](preview-popups.jpg)

[README.txt](README.txt) explains every button, all the shortcuts, and exactly what it changes on your PC. [CHANGELOG.txt](CHANGELOG.txt) lists what is new.

## Credits

The bar runs on [YASB](https://github.com/amnweb/yasb) by amnweb (MIT license), with some changed parts that you can read in [files/patch/source](files/patch/source). Fonts: Rubik, Montserrat and Nerd Fonts. Their licenses are in [files/licenses](files/licenses).
