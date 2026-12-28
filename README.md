# NebulaMapper Taskbar

A custom taskbar for **Windows 10, Windows 11 and Linux** in deep blue, violet and crimson, with its own settings, files, notepad, calculator, picture viewer, clock, task manager, search, app drawer and Alt+Tab menu. It updates itself.

**[Website, with every app, a theme maker and wallpapers](https://nebulataskbar.onyqos.com/)** - [Docs](https://docs.nebulataskbar.onyqos.com/) - [Guide](https://guide.nebulataskbar.onyqos.com/) - [Download](https://download.nebulataskbar.onyqos.com/) - [Playground](https://nebulataskbar.onyqos.com/playground) - [What's new](https://nebulataskbar.onyqos.com/changes)

![The desktop with the taskbar, cards, status panel, routines and task manager](preview-desktop.jpg)



## Install on Windows

1. **[Download NebulaMapper-Taskbar.msi](https://github.com/GalaxyFSRP1/Nebula-Taskbar/releases/latest/download/NebulaMapper-Taskbar.msi)**
2. Open it. If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**.
3. A window shows what it does. Click **Yes** when Windows asks for permission.

You need Windows 10 version 2004 (build 19041) or newer, or Windows 11. The installer also downloads [YASB](https://github.com/amnweb/yasb) 2.1.0, the free program that draws the bar, if you don't have that yet. On Windows 10 the bar works too; glowing window borders are a Windows 11 feature.

No .msi? Click **Code** > **Download ZIP** above, extract it and double-click **Install.bat**.

## Install on Linux

Paste this in a terminal and press Enter:

```
curl -fL https://github.com/GalaxyFSRP1/Nebula-Taskbar/releases/latest/download/NebulaMapper-Taskbar-Linux.tar.gz | tar xz && bash nebula-taskbar/linux/install.sh
```

It is the same bar with the same apps, and only for your own account. You need Python 3.10 or newer (Ubuntu 22.04, Mint 21, Debian 12, Fedora, Arch and newer). If something is missing, it shows the command that adds it and asks first.

| Desktop | |
| --- | --- |
| Any desktop on X11: Xfce, Cinnamon, MATE, KDE, GNOME on Xorg | Everything works |
| KDE Plasma on Wayland, GNOME 45 to 49 on Wayland | Almost everything. On GNOME, sign out and in once after installing |
| Hyprland, Sway | Almost everything, shortcuts too |
| labwc, river, Wayfire, COSMIC | The bar, windows, apps and popups. For the shortcuts, `nebula keys` shows lines for the settings of your desktop |
| niri | Everything. The full bar and its popups are native Wayland layer-shell surfaces: anchored above the bar, with pointer and keyboard input, native hover previews, automatic Wayland reconnect and fullscreen hiding. Waybar is optional and never changed by the installer |

Version 13.16 adds Chart lab as a real desktop app on Windows and Linux: turn rows of labels and numbers into bar, line or pie charts, with a title, total, average, largest and smallest, a summary to copy, PNG saving and remembered rows and settings. The Playground gains Table lab and Chart lab as the 27th and 28th demos plus a Find a demo box, ten new text tools bring Text tools to 90, and six new themes (Tidal Glass, Copper Sky, Candy Pop, Forest Night, Golden Hour, Blueberry Milk) bring Themes to 90. Version 13.15 added Table lab, Sample lab formats, Vision lab strength and picker, Picture lab demo, clean addresses and 301 redirects. Full documentation lives at [docs.nebulataskbar.onyqos.com](https://docs.nebulataskbar.onyqos.com/).

Since version 13.2 the niri bar popups are no longer XWayland application windows: they are anchored layer-shell surfaces painted from the same Qt widgets, with text input, Tab focus and Escape, plus deleted-popup and broken-Wayland-connection fixes. Other Wayland desktops still need your reports, please [say so](https://github.com/GalaxyFSRP1/Nebula-Taskbar/issues) if something is wrong. See the [Linux & niri page](https://nebulataskbar.onyqos.com/linux).

**Waybar is optional:** our own bar runs beside it without lying over it, and on niri it is a native layer-shell bar that starts without Waybar at all. The installer never changes Waybar's settings. If you want our star menu, music, weather, focus timer and messages on Waybar, `nebula waybar add` puts them there after making a copy of your settings, and `nebula waybar remove` takes them away. In **Settings > The bar** you can also use only Waybar, with our apps and popups behind it, or run `nebula doctor` to see the compositor, renderer and layer-shell state.

The installer knows Ubuntu, Debian, Mint, Fedora, Arch, openSUSE, Alpine, Void, Gentoo, Solus and Mageia, and all that are made from those, like Pop!_OS, Zorin, Nobara, Manjaro, EndeavourOS and CachyOS. Bazzite, Silverblue and SteamOS get everything in a folder of their own. On NixOS it shows the command to use.

More about it: [README-LINUX.txt](linux/README-LINUX.txt)

![The same bar on Linux](preview-linux.jpg)

## Updates

You don't have to do anything. Windows and Linux get new versions at the same moment. The taskbar looks here for a new version every 3 hours and after you sign in. It installs it right after you sign in, or when nobody has used the PC for 5 minutes, and never during a game or a full-screen video. Your settings stay.

Updates run on your PC without asking. If you don't want that, turn them off in **Settings > Updates and care**, and click **Check now** there when you do.

## Remove it

On Linux: `nebula --uninstall`. On Windows, go to **Windows Settings > Apps > Installed apps > NebulaMapper Taskbar > Uninstall**. You get the Windows taskbar and your old settings back.

## What you get

- A bar with desktops 1 to 5, weather, live CPU, GPU, memory and disk rings, internet speed, music controls, to-do list, notes, focus timer and more
- A brighter bar: glowing glass islands, gradient desktop and app buttons, and 90 colour themes (6 new in 13.16: Tidal Glass, Copper Sky, Candy Pop, Forest Night, Golden Hour and Blueberry Milk)
- Tap the Windows key to search apps, files, every setting and the web, or type `remind 10 min pizza` or `remind every day at 8 pills`
- Game mode: quiet, fast and awake, with one click or by itself
- Desktop cards: clock, weather, music, your PC, calendar, to-do list, notes, countdown, pictures, quick switches, internet speed, battery, drives, clocks of the world, screen time, last screenshots, time that is over, speed test, habits, the moon, the year in dots, news, rain and air, diary, calm sounds, plans, backup, birthdays and quick texts
- Settings of its own for Wi-Fi, Bluetooth, printers, VPN, hotspot, night light, updates, users and more
- `Win+Shift+S` is the Snipping Tool of Windows, with a glow in your colors and a card to edit, read, pin or drag the picture. All screenshots in one window
- On Linux `Super+Shift+S` is our own screenshot tool: draw, hide, pin and read text while you choose. Or pick Flameshot, Spectacle or any other program
- Weather for up to six cities: hour by hour, ten days, rain, sun and air
- Money: type `12.50 lunch` and it sorts it, with a budget, what you pay every month, goals and a year in one picture
- Work: a clock for each client, and invoices as PDF
- Prices of coins and currencies, with a message when one is where you want it
- Compare two texts or files
- PDF: joins, splits, turns and shrinks PDFs on your own PC, pictures too
- Tidy: puts a full Downloads folder into folders, shows it first, and can take it back
- Ideas: mind maps you make with the keyboard, saved as a picture or a list
- Recipes: takes only the recipe from a website, counts it for as many as you are, and shows it step by step
- Beats: make your own music from drums, melody and bass, and save it
- Connection: shows whether the Wi-Fi, the router or the line is slow or gone, writes breaks down, and lists who is in your network
- Birthdays: tells you a week before, with room for gift ideas, from your contacts too
- Contacts: a simple address book that imports and exports .vcf cards and .csv files, with groups, notes and one-click copy for phone or email
- Links: bookmarks and a reading list with folders, notes, browser bookmark import (.html or .json), open and copy, and a bookmarks file to save back
- Stash: where your things are, what they cost, serial numbers and warranty dates, with a countdown and .csv import/export
- Quick texts: a short word in the search pastes your address or any text you use a lot
- Pick one: put choices on separate lines and it picks fairly, with an optional "take it out after picking" mode for no repeats and a short history of what you picked before
- Checksums: drop a file on it for its MD5, SHA-1, SHA-256 and SHA-512, copy a line, or paste the checksum you were given to see whether it matches
- Split files: cut a big file into parts that fit and put the parts back together, with progress and a stop button
- Units: convert length, weight, temperature, data, time, area, volume and speed as you type, with the same amount shown in every other unit
- Rename files: drop a folder or files and batch rename with find and replace, prefix, suffix, letter case, extension and numbering, with a live preview, safety checks and undo
- Focus timer: focus sessions with breaks between them, a filling ring, today's count, adjustable lengths and an option to start the next stretch by itself
- Shred files: overwrites files with random bytes before deleting them, with 1, 3 or 7 passes, progress, a stop button and an honest word about SSDs
- Speed reader: shows one word at a time with the pivot letter in your theme colors, adjustable words per minute, paste or drop a text file, back and restart
- Regex lab: test a regular expression on your own text with live highlighted matches, a match list with positions and groups, pattern ideas for emails, links, dates, times, hex colours and addresses, flags for case, lines and dot, replace all with groups, drop a text file, copy patterns or matches, and saved history
- Data lab: tidy or compact JSON, convert JSON lists of objects to CSV and CSV back to JSON, encode and decode Base64 and links, decode a JWT header and payload without verifying it, copy or save the result, use it as the next input, and drop a text file
- Markdown lab: write Markdown on the left and see the page on the right as you type, with headings, bold and italic, lists, task lists, quotes, tables, code blocks and safe links; raw HTML stays as text, open and save .md files, copy the rendered HTML or plain text, drop a file on it, and it remembers what you wrote
- Typing test: type the words on screen for 15, 30 or 60 seconds with mistakes marked as you go, live words per minute and accuracy, and your best score for each length saved
- Cron lab: type a five-field cron schedule and read it in plain words, with steps, ranges, lists, month and weekday names, shortcuts, the day-of-month or day-of-week rule and the next five run times; copy the expression or the times, drop a schedule text file, and it remembers your last schedule
- Subnet lab: type an IPv4 address with a prefix or netmask and see the network, mask, wildcard, broadcast, host range, usable hosts, class and type; split the network into equal smaller subnets, copy the facts, network or subnet list, drop an address text file, and it remembers what you typed
- Readability lab: counts, reading and speaking time, six readability scores (Flesch reading ease, Flesch-Kincaid grade, Gunning fog, SMOG, Coleman-Liau and Automated Readability), most used words and longest words; open or drop a text file, copy the report, and it remembers your text
- Contrast lab: check a text color and background color with the WCAG contrast ratio and AA or AAA pass marks for normal and large text, see a live preview, pick from examples, fix the text color to the closest passing shade, swap colors, copy the CSS, and it remembers your colors
- Morse lab: turn text into Morse code and Morse code back into text, with letters, numbers and punctuation, and see how long a message takes to send at 15 words a minute; open or drop a text file, copy the result, and it remembers what you typed
- Cipher lab: encode or decode Caesar shifts, ROT13, Atbash and Vigenere with your own key, see how many letters changed, copy the result, and it remembers the cipher, shift, key, direction and text
- Pods: AirPods battery for each earbud, the case or a headset, listening modes, adaptive noise, conversational awareness, one-bud ANC, ear detection and lid state through librepods (the daemon behind the Omarchy Omapods plugin). Linux adds a live bar widget and popup; Windows and Linux share the Pods app. [Try the live panel and read the setup notes](https://nebulataskbar.onyqos.com/pods)
- Number lab: bases, 32-bit bitwise maths and character codes in one window, with saved input and copy buttons
- Palette lab: color harmonies, tints, shades, contrast checks and CSS variables from one hex color, with a color wheel and saved scheme
- Date lab: days, weeks, weekdays and business days between dates, calendar gap, moving a date by days, weeks, months or business days, ISO weeks, quarters, leap years and Unix timestamps, with saved dates and copy buttons
- Gradient lab: two to six stop linear, radial and conic gradients with ten presets, angle control, live preview, random colors, add and remove stops, copy-ready CSS and saved colors
- Lorem lab: lorem ipsum paragraphs, sentences, words, bullet and numbered lists, plain text or HTML output, up to 50 random v4 UUIDs with uppercase and brace options, saved settings and copy buttons
- Chance lab: dice (d4 to d100, 1 to 20 dice with a modifier), coins, random numbers in a range, list picks, line shuffles and random hex colors with a live swatch, history, copy result or history, and saved settings
- Sample lab: fake people, companies, products and places as CSV, JSON, readable lines, SQL inserts, TSV, Markdown table or JSON Lines, 1 to 200 rows, an optional seed for repeatable data, copy and save file, and saved choices
- Vision lab: see any hex color with protanopia, deuteranopia, tritanopia and achromatopsia, with white and dark text contrast for each version, Full, Moderate and Mild strength, a color picker, random color, copy original or all, and saved last color and strength
- Table lab: open or paste CSV and TSV tables, detect the separator, sort numbers as numbers, filter rows, see per-column totals and copy or save the visible rows as CSV
- Chart lab: paste rows of labels and numbers or open a file, switch bar, line and pie charts, add a title, read total, average, largest and smallest, copy the summary, save a PNG and keep your last chart
- Backup: copies of your folders on another drive, by themselves, with what you changed or deleted kept for a while
- Plans: boards with lists of cards you drag along, with days, colors and steps
- Diary: a page for every day and how it was, saved as text files in your Documents
- Learn: cards for words and tests that come back when it is time, also on your desktop
- A wallpaper maker: nebulas, auroras, hills and planets in your colors, a new one every day if you like
- Change many pictures at once: smaller, another format, or one PDF
- Passwords nobody can guess, and a voice that reads copied text to you
- Share a bill, or see what a loan costs in the end
- News from the websites you pick, and a to-do list that understands `call Sam tomorrow !` and `water the plants every friday`
- Window layouts: `Ctrl+Alt+Shift+K` puts all open windows next to each other, eight ways
- A standby screen with a big clock, the weather and your music
- The microphone off for every program with `Ctrl+Alt+Shift+F`
- A calculator that also draws graphs and converts money
- Games (Blocks, Bricks, Snake, 2048, Mines, Sudoku, Four in a row, Reversi, Chess, Checkers, Solitaire, Pairs, Word, Typing, Rocks and Tower), Colors, Habits and a finder for duplicate files
- Living wallpaper with stars, snow, rain, bubbles and more, hot corners, and an internet speed test
- Clipboard history for text, links, pictures and files. Find it, press Enter, pasted
- Settings > Shortcuts: every shortcut in one list. Click it, press other keys, or add your own. New: `Ctrl+Alt+Shift+W` desktop icons on or off, `Ctrl+Alt+Shift+Space` maximize or restore, `Ctrl+Alt+Shift+\` minimize
- Phone: scan a code and send files, photos and text both ways, with no app and no account
- Take your whole setup to another PC, also between Windows and Linux
- Its own Paint, Calendar, Notes, Music and films, Voice Recorder, Terminal, Fonts and a map of what fills your drive
- A new wallpaper changes the colors of everything, and the bar gets darker by itself over white windows
- Emoji and signs: type a word, press Enter, pasted
- Draw on the screen, or use it as a board
- Files with `cmd` in the folder you are in, a command line under the files, quick look with Space, and undo
- Zoom into the screen, and change copied text: capitals, sorting, tidy JSON and more
- Ruler, and nine calm sounds to mix: rain, a campfire, waves, a train and more, with a timer
- Clock with other cities, timers, stopwatch and alarms
- A shelf for files, links and text on their way to somewhere else
- Mini window, spotlight, and QR codes for your phone
- The wheel: eight things of your choice around your mouse
- Your time: which programs you used, hour by hour, with limits if you want
- Numbers over games: processor, graphics card, heat and memory in a corner
- Routines: when OBS starts, at 23:00 or when you walk away, your PC does what you want, and only when your conditions are true
- A status panel with everything about your PC in one place
- Its own Settings, Files, Notepad, Calculator, Picture Viewer and Task Manager
- Alt+Tab with live pictures of every window, on all desktops
- Switch any part of the bar on or off, and save whole setups to go back to
- Rests while a game fills the screen
- A theme maker with 78 ready themes. Pick three colors yourself, or take them from your wallpaper
- Matching themes for Terminal, VS Code, OBS and browsers

![Ideas, PDF, Recipes and Tidy](preview-ideas.jpg)

![Beats, Connection, Birthdays and Checkers](preview-beats.jpg)

![Plans, Backup, Rocks and Notes](preview-plans.jpg)

![Chess, Diary, Calm sounds and To-do](preview-chess.jpg)

![Wallpaper maker, Change pictures and the word game](preview-walls.jpg)

![Learn, Passwords, Reversi and Pairs](preview-learn.jpg)

![Money, work, an invoice and prices](preview-money.jpg)

![New in 10.0: phone, ruler, calm sounds and setups for another PC](preview-new.jpg)

![Clipboard, the wheel, your time and numbers over games](preview-tools.jpg)

![Desktop cards, screenshots and routines](preview-cards.jpg)

![The apps](preview-apps.jpg)

![All the popups](preview-popups.jpg)

[README.txt](README.txt) explains every button, all the shortcuts, and exactly what it changes on your PC. [CHANGELOG.txt](CHANGELOG.txt) lists what is new. The website has a [Docs hub](https://docs.nebulataskbar.onyqos.com/), a [Guide](https://guide.nebulataskbar.onyqos.com/), a [Download page](https://download.nebulataskbar.onyqos.com/), a [26-demo Playground](https://nebulataskbar.onyqos.com/playground), [90 text tools](https://nebulataskbar.onyqos.com/tools) and [90 themes](https://nebulataskbar.onyqos.com/themes).

## Credits

On Windows the bar runs on [YASB](https://github.com/amnweb/yasb) by amnweb (MIT license), with some changed parts that you can read in [files/patch/source](files/patch/source). The Linux version has its own bar, and uses [jeepney](https://gitlab.com/takluyver/jeepney), [python-xlib](https://github.com/python-xlib/python-xlib) and [PyQt6](https://www.riverbankcomputing.com/software/pyqt/). Fonts: Rubik, Montserrat and Nerd Fonts. Their licenses are in [files/licenses](files/licenses).
