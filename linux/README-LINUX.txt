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
  niri               The full bar and every bar popup are native Wayland layer-shell surfaces:
                     the bar anchors to the bottom of every screen, reserves its own space
                     (exclusive zone), follows monitor scale and hides over fullscreen windows.
                     Popups are painted into their own overlay layer surfaces above the bar,
                     never XWayland application windows, with pointer clicks, scrolling, hover,
                     hover window previews and keyboard input (typing, Tab, Escape, modifiers)
                     through libxkbcommon with a US fallback. Native popups close when you click
                     another window. Deleted Qt popups are cleaned up safely. The Wayland
                     connection serializes all requests, never destroys objects on a dead socket
                     or twice, records the compositor's refusal and reconnects automatically.
                     Windows, apps and popups are tracked through niri's IPC. Waybar is optional
                     and never has to run. Shortcuts with "nebula keys niri"
  Desktop cards are made for X11, KDE and GNOME. Elsewhere they are normal windows.
  niri 26.04 with Qt 6.12 and PyQt 6.12 has been checked with the 13.2 fixes; other Wayland
  desktops still need your reports, please open an issue if something is wrong.

WHICH DISTRIBUTIONS
  The installer knows apt, dnf, pacman, zypper, apk, xbps, emerge, eopkg and urpmi. On
  Bazzite, Silverblue, SteamOS and others whose system is locked, everything goes into a
  folder of its own. On NixOS it shows the command to use.
  On Arch and Manjaro the pacman line includes python-pip, python-pyqt6, qt6-svg, qt6-wayland
  and xcb-util-cursor. The installer also checks for missing Wayland packages on Arch and asks
  before adding them. If the fallback folder still says pip is missing, run:
  sudo pacman -S python-pip

WAYBAR
  Waybar is optional. Our own bar runs natively on niri and beside Waybar on the other
  desktops. The installer never changes Waybar's settings; "nebula waybar add" is only done
  when you ask for it, and copies your settings first to a file ending in .before-nebula.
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
    as .html or .json), Stash (things, prices and warranties as .csv), Pick one (a fair
    choice from a list), Checksums (MD5 to SHA-512, and check a download), Split files
    (cut a big file into parts and join them back), Units (length, weight, temperature,
    data, time, area, volume and speed), Rename files (many names at once, with a
    preview and undo), Focus timer (work in stretches with breaks), Shred files
    (overwrite files before deleting them), Speed reader (one word at a time at
    your pace), Regex lab (live regex matches, groups and replacements),
    Data lab (JSON, CSV, Base64, links and JWT decoding), Markdown lab (write
    Markdown, live preview, copy HTML, open and save .md files), Typing test
    (words per minute and accuracy for 15, 30 or 60 seconds, with best scores),
    Cron lab (plain-English cron schedules with the next runs), Subnet lab
    (IPv4 network facts and subnet splitting), Readability lab (counts, reading
    time and six readability scores for any text), Contrast lab (WCAG
    contrast checks, a live preview and a closest passing text color), Morse
    lab (text to Morse code and back, with timing) and Cipher lab (Caesar,
    ROT13, Atbash and Vigenere with your own key).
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

PODS AND AIRPODS
  The Pods widget on the bar shows AirPods or AirPods Max battery and listening controls
  through librepods, the daemon behind the Omarchy Omapods plugin. Install and run
  librepods separately; NebulaMapper reads its status file and calls librepods-ctl.
  Status file: $XDG_STATE_HOME/librepods/status.json, or
  ~/.local/state/librepods/status.json. Control tool: librepods-ctl on PATH, in
  ~/.local/bin, or set ctl_path in the pods widget options (for example wsl librepods-ctl
  on Windows). The Pods widget is in the default tray island. Left-click opens the popup,
  right-click cycles listening modes, the wheel steps the mode or adaptive level while
  Adaptive is on, middle-click refreshes, and the widget hides while librepods is not
  running. To keep it visible, start the bar with NEBULA_PODS_ALWAYS_SHOW=1 or set
  hide_when_disconnected: false in your Linux config (the default config.yaml omits it
  so YASB on Windows accepts the file). Run nebula bar pods to open it from a terminal.
  The Pods app is in the Tools group and the search (type pods or airpods) on Windows and
  Linux. Full notes: https://nebulataskbar.onyqos.com/pods
  Number lab, Palette lab, Date lab, Gradient lab and Lorem lab (added in 13.9, 13.10
  and 13.11) work the same on Linux and Windows and are in the Tools group and the
  search; the website Playground has browser versions. The full manual is at
  https://docs.nebulataskbar.onyqos.com/ (or https://nebulataskbar.onyqos.com/docs),
  the step-by-step guide at https://guide.nebulataskbar.onyqos.com/ and downloads at
  https://download.nebulataskbar.onyqos.com/

IN A TERMINAL
  nebula             starts the bar
  nebula settings    opens an app: files, notepad, calculator, clock, phone, tasks...
  nebula bar search  opens a part of the bar
  nebula press ctrl+alt+s     does what that shortcut does
  nebula keys        lines with all shortcuts for the settings of your desktop. Or say which:
                     nebula keys niri, river, labwc, wayfire, sxhkd, openbox, i3...
  nebula doctor      reports the compositor, Qt rendering backend, bar and popup renderers,
                     popup keyboard, native popup count, layer-shell state, Wayland connection
                     reason, last protocol refusal, reconnects and errors
  nebula --help      everything it knows

WHERE THINGS ARE
  ~/.config/nebula-taskbar          your settings: config.yaml, styles.css, my-style.css,
                                    shortcuts.txt
  ~/.local/share/nebula-taskbar     the program and its updates
  ~/.local/bin/nebula               the command
  ~/.config/autostart, ~/.local/share/applications     start at sign-in, and the menu
  ~/.local/share/gnome-shell/extensions                only on GNOME

SOMETHING IS WRONG?
  Settings > Updates and care has a check, with a report you can copy. For the bar itself run
  nebula doctor (or Settings > The bar > Check the bar): it shows the detected compositor, Qt
  platform and renderer, popup renderer, popup keyboard, native surfaces and popups, Wayland
  connection reason and reconnects, last protocol refusal, Wayland globals, niri outputs and
  protocol errors. Or stop the bar with nebula --quit and start it with NEBULA_LOUD=1 nebula to
  read what it says. On niri the log line "Wayland connection lost:" now carries the socket
  error or the compositor's wl_display.error message, and "Wayland connection restored" shows
  that the automatic reconnect worked.
