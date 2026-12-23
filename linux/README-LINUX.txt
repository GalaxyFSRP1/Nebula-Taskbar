NEBULAMAPPER TASKBAR for Linux

INSTALL     Open a terminal, paste this and press Enter:

            curl -fL https://github.com/GalaxyFSRP1/Nebula-Taskbar/releases/latest/download/NebulaMapper-Taskbar-Linux.tar.gz | tar xz && bash nebula-taskbar/linux/install.sh

            It is only for you, not for the whole PC. If Python or PyQt6 is missing, it
            shows the command that adds them and asks first. Only that needs your password.
            On GNOME with Wayland, sign out and in again once after it.
UPDATE      Nothing to do. It looks on GitHub every 3 hours and installs new versions right
            after you sign in, or when nobody has used the PC for 5 minutes. Turn that off
            in Settings > Updates and care. To do it now:   nebula --update
UNDO        nebula --uninstall     (add --all to remove your settings too)

WHERE IT WORKS
  You need Python 3.10 or newer, like in Ubuntu 22.04, Debian 12, Fedora, Mint 21, Arch,
  openSUSE Tumbleweed or anything newer than those.
  Everything works   Any desktop on X11: Xfce, Cinnamon, MATE, KDE Plasma, GNOME on Xorg
  Almost all of it   KDE Plasma on Wayland. There are no live pictures of windows, and
                     screenshots need Spectacle, which most have already
                     GNOME 45 to 49 on Wayland, with our small extension, which the
                     installer adds. There is no Alt+Tab menu of ours, GNOME keeps its own
  Only a part        Hyprland, Sway and other Wayland desktops. They don't tell other
                     programs which windows are open, so the bar only shows some of them,
                     and shortcuts have to be set there (see below)

WHAT IS DIFFERENT FROM WINDOWS
  - It is the same bar with the same apps, themes, routines, cards and shortcuts. The bar
    itself is our own here, because YASB only exists for Windows.
  - The panel of your desktop at the bottom hides while our bar runs, and comes back when it
    stops. Switch that off in Settings > The bar.
  - Most desktops use Alt+Space for something else. The search then gets Super+Space,
    Alt+Shift+Space or Ctrl+Alt+Enter, whichever is free. Settings > Shortcuts shows it.
  - Our own Alt+Tab menu is off at first. On X11 you can switch it on in Settings > Extras,
    after you switched off the one of your desktop.
  - Copying text from the screen needs the program tesseract-ocr.
  - No themes for OBS, VS Code and browsers yet.

IN A TERMINAL
  nebula             starts the bar
  nebula settings    opens an app: files, notepad, calculator, clock, phone, tasks...
  nebula bar search  opens a part of the bar
  nebula press ctrl+alt+s     does what that shortcut does. Put such lines in the settings
                     of Hyprland or Sway, to have the shortcuts there too
  nebula --help      everything it knows

WHERE THINGS ARE
  ~/.config/nebula-taskbar          your settings: config.yaml, styles.css, my-style.css,
                                    shortcuts.txt
  ~/.local/share/nebula-taskbar     the program and its updates
  ~/.local/bin/nebula               the command
  ~/.config/autostart, ~/.local/share/applications     start at sign-in, and the menu
  ~/.local/share/gnome-shell/extensions                only on GNOME

SOMETHING IS WRONG?
  Settings > Updates and care has a check, with a report you can copy. Or stop the bar with
  nebula --quit and start it with   NEBULA_LOUD=1 nebula   to read what it says.
