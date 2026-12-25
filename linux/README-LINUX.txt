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
                     Hyprland and Sway, shortcuts too. Minimized windows wait on a hidden
                     desktop. Install grim and slurp for screenshots and wtype for pasting
  Most of it         labwc, river, Wayfire, COSMIC: the bar, windows, apps and popups. The
                     shortcuts have to be in the settings there, see "nebula keys" below
  With Waybar        niri has no place for our own bar. Our apps, popups and buttons work
                     with Waybar, and the shortcuts with "nebula keys"
  Desktop cards are made for X11, KDE and GNOME. Elsewhere they are normal windows.
  Hyprland, Sway, niri, labwc, river, Wayfire and COSMIC are new in 10.1 and have not been
  tried on real PCs yet.

WHICH DISTRIBUTIONS
  The installer knows apt, dnf, pacman, zypper, apk, xbps, emerge, eopkg and urpmi. On
  Bazzite, Silverblue, SteamOS and others whose system is locked, everything goes into a
  folder of its own. On NixOS it shows the command to use.
  On Arch and Manjaro the pacman line already includes python-pip. If the fallback folder
  still says pip is missing, run: sudo pacman -S python-pip

WAYBAR
  Both bars live together. Ours never lies over it. On niri, where Waybar is the bar, the
  installer runs "nebula waybar add" for you while you can see it.
  nebula waybar add      our star menu, music, weather, focus timer and messages on it. Your
                         settings are copied first, to a file that ends in .before-nebula
  nebula waybar remove   takes them away
  nebula waybar show     only shows the lines, to put them in yourself
  Settings > The bar     the same with switches, and "Only Waybar", which leaves our bar out

SCREENSHOTS
  Super+Shift+S, Ctrl+Alt+4 or the scissors on the bar start our own tool. Drag over a part,
  pull its edges, draw on it, then copy, save, pin or read the text in it. Right-click the
  scissors for the rest: the same part again, in 5 seconds, a color, a GIF.
  Do you like another program more? Settings > Extras > Screenshot tool > My own program. It
  lists the ones you have (Flameshot, Spectacle, grim and slurp, maim...) or takes any
  command. Put {file} where the name of the picture belongs.
  From a terminal: nebula shot, nebula shot again, nebula shot wait 5, nebula shot text
  Does the desktop keep Super+Shift+S for itself? Put "nebula shot" on a key there.

START AT SIGN-IN
  Hyprland, Sway, i3, niri, river, labwc, bspwm and others like that don't start anything by
  themselves. The installer shows the line for their settings, for example for Hyprland:
      exec-once = ~/.local/bin/nebula --stay

WHAT IS DIFFERENT FROM WINDOWS
  - It is the same bar with the same apps, themes, routines, cards and shortcuts. The bar
    itself is our own here, because YASB only exists for Windows.
  - New apps work here too: Contacts (with .vcf and .csv files), Links (browser bookmarks
    as .html or .json) and Stash (things, prices and warranties as .csv).
  - The panel of your desktop at the bottom hides while our bar runs, and comes back when it
    stops. Switch that off in Settings > The bar.
  - Most desktops use Alt+Space for something else. The search then gets Super+Space,
    Alt+Shift+Space or Ctrl+Alt+Enter, whichever is free. Settings > Shortcuts shows it.
  - Our own Alt+Tab menu is off at first. On X11 you can switch it on in Settings > Extras,
    after you switched off the one of your desktop.
  - Find my mouse, the living wallpaper and hot corners need X11.
  - Window layouts work with X11, GNOME, KDE, Hyprland and Sway. niri places windows itself.
  - Copying text from the screen needs the program tesseract-ocr.
  - Music and films needs the program mpv, or python3-pyqt6.qtmultimedia. The voice recorder
    uses pw-record, parecord or arecord, which most have already.
  - Super+E, Super+R and the others open our apps when you switch it on in Settings > Extras.
  - A new wallpaper changes the colors of the bar and our apps. The colors of your desktop
    itself stay.
  - Wayland does not say what color a window has, so the bar gets darker over every window
    that is behind it.
  - No themes for OBS, VS Code and browsers yet.

IN A TERMINAL
  nebula             starts the bar
  nebula settings    opens an app: files, notepad, calculator, clock, phone, tasks...
  nebula bar search  opens a part of the bar
  nebula press ctrl+alt+s     does what that shortcut does
  nebula keys        lines with all shortcuts for the settings of your desktop. Or say which:
                     nebula keys niri, river, labwc, wayfire, sxhkd, openbox, i3...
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
