NEBULAMAPPER TASKBAR for Windows 10, 11 and Linux

This text is about Windows. The one for Linux is linux/README-LINUX.txt. What the parts of
the bar and the apps do is the same on both.

INSTALL     Open NebulaMapper-Taskbar.msi, or double-click Install.bat if you have the
            zip. Click Yes if Windows asks. It works on Windows 10 version 2004 (build
            19041) or newer, and on Windows 11.
UPDATE      Nothing to do. It looks for new versions on GitHub every 3 hours and after
            you sign in, and installs them by itself. Your settings stay. You can
            turn that off in Settings > Updates and care. More under UPDATES below.
            Coming from version 9.0 or older? Run Update.bat once.
UNDO        Windows Settings > Apps > NebulaMapper Taskbar > Uninstall. Or
            double-click Uninstall.bat.

If Windows shows "Windows protected your PC", click More info > Run anyway.

WHAT'S ON THE BAR, LEFT TO RIGHT
  Star             The apps below, your folders, sleep, restart, shut down
  Nine dots        All your apps, in folders like on a phone. It fills itself.
                   Drag to reorder, right-click for more. Also Ctrl+Alt+Space
  Magnifier        Search. Tap the Windows key to open it (see below)
  Two windows      Everything you have open, as live pictures. Also Alt+` (the key
                   under Esc)
  Heart            Status of your PC, all in one panel (see below). Also Ctrl+Alt+S.
                   Right-click shows all the shortcuts. Turns red when something
                   needs attention; hover over it to see what
  1 to 5           Desktops. Right-click one to rename it
  Weather          Click it once and pick your city
  CPU, GPU, RAM    Rings that fill up. Click for live graphs. The number turns red
                   under heavy load. Right-click opens the task manager
  DISK             How full your C drive is. Click to see all drives, then click one
                   to open it. Right-click shows the free space
  Down arrow       Internet speed. Click for today's totals, right-click to switch
                   between download and upload
  Apps             One icon per app, with a number when it has several windows.
                   Click or hover to pick a window. File Explorer groups too. For a
                   game with a debug console, a click goes to the game and hovering
                   shows both
  Now playing      Shows up while something plays and follows what plays now. Click it
                   for the player, then the cover or title to go to that app. Scroll
                   to pick another one
  Updates          Only there when some of your apps have an update. Click it to
                   install them all
  Checklist        To-do list with categories. Click a task for its details
  Note             Quick notes. The square button makes the window float
  Stopwatch        Focus timer: 25 minutes of work, 5 of break. Right-click starts
                   it straight away
  Scissors         Screenshot (see below). Middle-click copies text from the screen
  Picture          Scroll through your Pictures folder, double-click to set one
                   as your wallpaper
  Bin              Recycle bin. Click opens it, right-click empties it (asks first)
  Up arrow         Apps running in the background, in a small window above the bar.
                   Alt+click one to keep it on the bar
  Microphone       Click for the level and the device, right-click to mute. Red
                   means muted
  Wi-Fi, Bluetooth, volume, battery (laptops only), notifications, clock
  Pods             Linux: AirPods battery and listening modes through librepods.
                   Left-click opens the Pods popup, right-click cycles the mode,
                   the wheel steps the mode or adaptive level, middle-click
                   refreshes. Hides itself while librepods is not running. On
                   Windows the Pods button opens the Pods app
  Sliders          Control center: do not disturb, mute, screenshot, dark mode,
                   calculator, night light, second screen, brightness, volume,
                   microphone, power mode

  In a full-screen app the bar gets out of the way, so clicks reach the app even
  near the bottom edge. It comes back as soon as the window stops covering the
  whole screen. See FULL SCREEN AND THE BAR below.

THE APPS (star menu, Start menu, or the shortcut)
  Settings         Ctrl+Alt+,   Wi-Fi, Bluetooth, screen, night light, sound, power, printers,
                   VPN, users, privacy, updates and more, all in one place. Only your PIN,
                   face, Microsoft account and default programs open a window of Windows,
                   because it lets no other program change them
  Theme maker      Ctrl+Alt+.   Three colors, a ready-made theme, or the colors of your
                   wallpaper or a picture. How big the bar is, how see-through
                   everything is. "Copy as a code" is for sharing it. Changes save by
                   themselves. The website has more, and can send colors to here
  Picture viewer   Ctrl+Alt+6   Left and Right, scroll to zoom, R turns, H mirrors, D
                   draws, C crops, Space starts a slideshow, Ctrl+S saves a copy.
                   Also arrows, text, and hiding a part
  Files            Ctrl+Alt+7   Ctrl+T new tab, Ctrl+F search, Ctrl+P preview,
                   Ctrl+H hidden files, Alt+Up one folder up. Right-click for renaming
                   many, folder sizes and finding the same file twice.
                   Shift+F4 opens cmd in this folder, F4 a command line under the
                   files. Or type cmd, powershell or any command where the folder is
                   written. Space shows a file big, Ctrl+Z takes back a rename or a
                   move, Ctrl+Shift+F looks inside files, Ctrl+Shift+T opens the last
                   closed tab, Ctrl and the wheel makes the icons bigger
  Notepad          Ctrl+Alt+8   Ctrl+F find and replace, Ctrl+G go to a line,
                   Ctrl+D date and time. Unsaved text is still there next time.
                   The eye shows Markdown with its layout
  Calculator       Ctrl+Alt+9   Type or click. Also converts units, counts
                   days between dates, and does hex and binary
  Clock            Ctrl+Alt+Shift+T   Other cities, timers, stopwatch and alarms. Timers
                   and alarms go on when you close it. The PC has to be on
  Phone            Ctrl+Alt+Shift+P   Sends files and text to your phone, and gets them
                   from it. See PHONE below
  All our apps     Ctrl+Alt+Shift+A   Everything here in one window, with a search
  Paint            Ctrl+Alt+Shift+B   Draw, or change a picture. Shapes, text, fill, select
                   and move, crop, turn
  Calendar         Ctrl+Alt+Shift+Y   Your events with a reminder. Reads and saves .ics.
                   Or type event dentist friday 14:30 in the search
  Notes            Ctrl+Alt+Shift+N   Stick them on the screen. Ctrl+Enter makes
                   a box to tick, the pin keeps a note at the top
  Music and films  Ctrl+Alt+Shift+J   Plays your folders
  Terminal         Ctrl+Alt+Shift+H   Commands, with tabs
  Voice recorder   Saves what the microphone hears. It is in All our apps
  Fonts            Your own words in every font you have
  What fills the drive   The folders of a drive as blocks. The bigger, the more room
  Screenshots      All you took, in one place
  Speed test       How fast your internet is, and how it was before
  Weather          Hour by hour, ten days, rain, wind, sun and air, for up to six cities
  Money            What comes in and goes out. Type 12.50 lunch, or +800 salary. With a
                   budget, what you pay every month, goals, a year and your bank's CSV
  Work             A clock for each client, what you earned, and invoices as PDF. They
                   are saved in Documents > Invoices. Your times as a table for Excel
  Prices           Coins and currencies, with a message at the price you want
  Compare          What is different in two texts or files
  News             Headlines from the websites you pick. Add any that has a feed
  To-do            The list from the bar, with days, important ones and reminders.
                   Type "call Sam tomorrow !" (Ctrl+Alt+Shift+G), or "water the plants
                   every friday" for what comes again
  Plans            Boards with lists of cards to drag along. Ctrl and an arrow moves one
                   too, Ctrl+Z takes it back. Or type plan call Sam friday in the search
  Backup           Copies of your folders on another drive. See BACKUP below
  Birthdays        Who has one next. Tells you a week before and on the day. Takes them
                   from contacts (.vcf), or type birthday Sam 14 May 1990 in the search
  Contacts         Names, phone numbers and emails in one book. Takes people from a .vcf
                   or .csv file of your phone, Google, Outlook or Apple, and saves them
                   back as one. Ctrl+Alt+Shift+, or type contacts in the search of the bar
  Links            Bookmarks and a reading list with folders and notes. Takes in the
                   bookmark file of Chrome, Edge, Firefox, Brave or Safari (.html) or a
                   .json file, opens and copies links, and saves a bookmarks file back.
                   Type links in the search of the bar
  Stash            Where your things are, what they cost, serial numbers and when the
                   warranty ends. Warns when a warranty is near its end, and saves your
                   things as a spreadsheet (.csv) or takes one in. Type stash in the search
  Quick texts      What you write again and again. Type its short word in the search and
                   press Enter, and it is pasted where you were
  Pick one         Who decides when nobody wants to? Put one thing on each line, press
                   Pick one (or Ctrl+Enter) and it chooses fairly. Switch on "Take it out
                   after picking" for choosing without repeats, and it remembers your last
                   choices. Type pick one in the search of the bar
  Checksums        The MD5, SHA-1, SHA-256 and SHA-512 of a file, all in one read. Drop
                   a file on it or choose one, copy a line, and paste a checksum you were
                   given to see whether it matches. Type checksums or hash in the search
  Split files      Cuts a big file into parts that fit, like 25 MB each, and puts the
                   parts back together. Drop a file to split it, or a .part001 to join it.
                   Type split files in the search of the bar
  Units            Changes lengths, weights, temperatures, data, time, area, volume
                   and speed as you type. Pick the kind, type an amount, swap the
                   units, copy the result, and see the same amount in every other
                   unit at once. Type units or convert in the search of the bar
  Rename files     Changes many file names at once: replace text, add a prefix or
                   suffix, change letter case or extension, and number them. See the
                   preview first, and Undo puts the names back. Drop a folder or files
                   on it. Type rename files in the search of the bar
  Focus timer      Work in stretches with breaks between them. A ring fills as the
                   time goes by, today's focus sessions are counted, and a card and a
                   sound tell you when a stretch is over. Set how long each one is,
                   or let the next one start by itself. Space starts and pauses.
                   Type focus timer or pomodoro in the search of the bar
  Shred files      Overwrites the contents of files with random bytes, then removes
                   them, so they cannot be read back. Choose 1, 3 or 7 passes, drop
                   files or a folder, and stop any time. On an SSD or flash drive old
                   data can stay behind; full-disk encryption protects those. Type
                   shred files in the search of the bar
  Speed reader     Shows one word at a time in the same place, so your eyes do not
                   have to move, and colors the letter to catch first. Set the words
                   a minute, paste text or drop a text file, then Start. Back goes one
                   word back. Type speed reader or rsvp in the search of the bar
  Regex lab        Tries a regular expression on your own text and highlights every
                   match as you type. See each match with its position and groups,
                   pick a pattern idea for emails, links, dates, times, colours or
                   addresses, turn on flags, then Replace all with \1 or \g<name>.
                   Drop a text file on it, copy the pattern or the matches, and your
                   last pattern is kept. Type regex lab or pattern in the search
  Data lab         Tidy JSON, make it one line, turn a list of objects into CSV and
                   CSV back into JSON, encode or decode Base64 and links, and read
                   the header and payload of a JWT without checking its signature.
                   Copy the result, save it to a file, drop a text file on it, or
                   use the result as the next input. Type data lab or json in the search
  Markdown lab     Writes Markdown on the left and shows the page on the right as
                   you type: headings, bold and italic, lists, task lists, quotes,
                   tables, code blocks and links. Raw HTML stays as text and only
                   safe links become clickable. Open or save .md files, copy the
                   HTML or the plain text, drop a file on it, and it keeps what you
                   wrote. Type markdown lab or markdown in the search of the bar
  Typing test      Type the words on screen for 15, 30 or 60 seconds. Mistakes are
                   marked as you go, words per minute and accuracy update live, and
                   your best score for each length is kept. Type typing test or
                   typing in the search of the bar
  Cron lab         Reads a five-field cron schedule and explains it in plain words,
                   with steps, ranges, lists, month and weekday names, shortcuts
                   like @daily, the day-of-month or day-of-week rule and the next
                   five runs. Copy the expression or the times, drop a schedule
                   text file, and your last schedule is kept. Type cron lab or
                   cron in the search of the bar
  Subnet lab       Works out an IPv4 network from an address with a prefix or a
                   netmask: the network, netmask, wildcard, broadcast, first and
                   last host, usable hosts, class and type. Pick a smaller prefix
                   to split it into equal subnets, then copy the network, the
                   facts or the subnet list. Drop an address text file. Type
                   subnet lab or subnet in the search of the bar
  Readability lab  Counts words, sentences, reading and speaking time, syllables
                   and six readability scores: Flesch reading ease,
                   Flesch-Kincaid grade, Gunning fog, SMOG, Coleman-Liau and
                   Automated Readability. Also lists your most used words and
                   longest words. Open or drop a text file, copy the report, and
                   your text is kept. Type readability lab or readability in the
                   search of the bar
  Contrast lab     Checks a text color and a background color with the WCAG
                   contrast ratio, AA and AAA pass marks for normal and large
                   text, and a live preview. Fix text color finds the closest
                   passing shade, swap colors flips them, pick from examples,
                   copy the CSS, and your colors are kept. Type contrast lab or
                   contrast in the search of the bar
  Morse lab        Turns text into Morse code and Morse code back into text,
                   with dots, dashes, spaces and punctuation, and shows how
                   long a message takes to send at 15 words a minute. Open or
                   drop a text file, copy the result, and your text is kept.
                   Type morse lab or morse in the search of the bar
  Cipher lab       Encodes or decodes Caesar shifts, ROT13, Atbash and
                   Vigenere with your own key. It shows how many letters
                   changed, copies the result, and remembers the cipher, shift,
                   key, direction and text. Type cipher lab or cipher in the
                   search of the bar
  Pods             AirPods battery for each earbud, the case or a headset, with
                   listening modes, adaptive noise, conversational awareness,
                   one-bud ANC, ear detection and the lid state, through the
                   librepods status file and librepods-ctl. Choose a status file,
                   set the control command, and it remembers both. On Linux the
                   bar also has a live Pods widget and popup. Type pods or
                   airpods in the search of the bar
  Number lab       Types a number in binary, octal, decimal or hex and shows
                   every base, the 32-bit signed and unsigned value, bits set,
                   bit length and bytes. Does AND, OR, XOR and shifts with a
                   second number, puts the result back, and turns text into
                   Unicode, decimal, UTF-8 and HTML character codes. Copy
                   either table, and your number, base, operation and text are
                   kept. Type number lab or number in the search of the bar
  Palette lab      Starts from a hex color and makes complementary, analogous,
                   triadic, tetradic, split complementary or monochromatic
                   harmonies, plus nine tints and shades, a live preview,
                   contrast checks and CSS variables. Click a swatch to copy,
                   copy the palette, pick from a color wheel, and it remembers
                   your color and scheme. Type palette lab or palette in the
                   search of the bar
  Date lab         Picks a start and end date and counts the days, weeks,
                   weekdays and weekend days between them, the calendar gap,
                   and moves the start by days, weeks, months or business days.
                   Shows weekday, ISO week, quarter, day of the year, leap year
                   and Unix timestamps. Copies the report or just the dates and
                   remembers your dates and extras. Type date lab in the search
  Gradient lab     Makes a linear, radial or conic gradient from two to six
                   hex colors, with ten presets, an angle, a live preview and
                   ready CSS. Adds, removes and reverses stops, rolls random
                   colors, picks each stop from a color dialog, copies the CSS,
                   stops or colors, and remembers your last gradient. Type
                   gradient lab or gradient in the search
  Lorem lab        Makes placeholder text as paragraphs, sentences, words,
                   bullet lists or numbered lists, with an optional opening of
                   Lorem ipsum dolor sit amet. Copies the plain text or HTML,
                   and the UUID section makes up to 50 random v4 identifiers
                   with uppercase and brace options. Remembers every setting.
                   Type lorem lab, lorem or uuid in the search
  Chance lab       Dice, coins, random numbers, list picks, shuffles and random
                   colors. Roll one to twenty dice with 4 to 100 sides and a
                   modifier, flip up to 20 coins, draw a whole number in a range,
                   pick one line from a list, shuffle lines or make a hex color.
                   Copy the newest result or all history, and it keeps your
                   settings and last 40 results. Type chance lab, dice or coin
                   in the search
  Sample lab       Fake people, companies, products and places for tests and
                   mockups, as CSV, JSON, readable lines, SQL inserts, TSV, a
                   Markdown table or JSON Lines. Pick 1 to 200 rows and an
                   optional seed so the same data comes back. Copy it or save
                   it as a file. Type sample lab, fake data or mock in the search
  Vision lab       See any color through color blindness: protanopia,
                   deuteranopia, tritanopia and achromatopsia, with white and
                   dark text contrast on every version. Pick a color or roll a
                   random one, choose Full, Moderate or Mild strength, and copy
                   the original or all five colors. Type vision lab, color
                   blind or contrast in the search
  Table lab        Open or paste CSV and TSV tables, sort by any column, keep
                   only the rows that match words, and see filled, unique, sum,
                   average, minimum and maximum for every column. Copy or save
                   the rows you see as CSV. Type table lab, csv or tsv in the
                   search
  Chart lab        Turn rows of labels and numbers into bar, line or pie charts,
                   with a summary of total, average, largest and smallest. Open
                   a file, use the sample, copy the summary, save a PNG, and it
                   remembers your chart. Type chart lab, chart, graph or plot in
                   the search
  Beats            Your own music from drums, melody and bass. Space plays, A to D change
                   the part, a right-click on a name makes it louder or quieter
  Connection       Is it the Wi-Fi, the router or the line? See CONNECTION below
  PDF              Puts PDFs and pictures together, takes pages out, turns them, makes the
                   file smaller. Write which pages: 1-3, 7, last. Or right-click PDFs in
                   Files. A locked one has to be printed as a PDF first
  Tidy             Puts the files of a full folder into folders. You see it first, and
                   can take it back. See TIDY below
  Ideas            Mind maps. Just type. Tab makes a branch, Enter one more beside it,
                   arrows walk around, Space folds a branch, Ctrl+Enter marks it as done,
                   Del deletes, Ctrl+Z takes back. Drag one to another to move it there.
                   Or type idea summer trip in the search
  Recipes          From many recipe websites, or typed in. Counts for more or fewer
                   people, in cups or grams, and shows step by step with timers.
                   Or type recipe eggs milk in the search to see what you can make
  Diary            A page for every day, and how it was. Each one is a text file in
                   Documents > Diary. Or type diary met Sam in the search of the bar
  Calm sounds      Nine sounds to mix, with a timer. See RULER AND CALM SOUNDS
  Learn            Cards with a question and an answer: hola = hello. What you know comes
                   back later and later. There is a desktop card for it too
  Wallpaper maker  New wallpapers in your colors, one every day if you like. Space makes
                   another one, Left goes back, Ctrl+S saves it
  Change pictures  Many at once: smaller, another format, or one PDF. Yours stay as they are
  Passwords        Makes strong ones and saves none. A copied one is gone after 45 seconds
  Games            Blocks, Bricks, Snake, 2048, Mines, Sudoku, Four in a row, Reversi,
                   Chess, Solitaire, Pairs, Word, Typing, Rocks,
                   Checkers and Tower
  Read aloud       Copy a text and type read in the search of the bar. Again to stop it
  Colors           Mix one, take one from the screen, find what goes with it, or make it
                   your theme
  Habits           What you want to do every day, and how many days in a row you did it
  Duplicate files  The same file twice. You choose what goes to the bin
  Task manager     Ctrl+Alt+0   Delete ends the program you picked.
                   Right-click for priority and pause
  Screenshot       Ctrl+Alt+4   See SCREENSHOTS below

  Windows' own apps are all still there.

YOUR CHOICES (in Settings)
  The bar          Switch parts of the bar off and on, 24-hour clock, date, Celsius,
                   and on Windows hide the bar in full-screen apps and keep
                   maximized windows above it. What you switch off stays off,
                   also after an update
  My setups        Save everything you chose under a name and go back to it later. One is
                   made by itself before each update. Can also change with day and night
  Open windows     Every window and why it is on the bar or not. Is a game missing? Start
                   it, look here and set it to Always. "Copy this list" helps if you want
                   to report a problem
  Desktop cards    See below
  Routines         See below. Your reminders are there too
  The wheel        See below
  Shortcuts        Click the keys of one and press others. Add your own there too
  Your time        See below
  Extras           Game mode, screenshots, Alt+Tab, the Windows key. Win+E, Win+I, Win+R,
                   Win+dot and Ctrl+Shift+Esc open our own apps, and the
                   volume keys show our own display. Switch that off here if you want
                   the ones of Windows
  Updates and care Updates, a check with "Fix it" buttons, a clean-up, the biggest files

DESKTOP CARDS
  Clock, weather, music, your PC, calendar, to-do list, note, countdown, pictures,
  quick switches, internet speed, battery, drives, clocks of the world, screen time, last
  screenshots, time that is over, speed test, habits, the moon, the year in dots, news, rain and air, diary, calm sounds, plans, backup, on the
  desktop under your windows. Switch them on in Settings > Desktop cards. Drag to move, right-click for size and choices. Lock them there so that they can't move.

SCREENSHOTS
  Win+Shift+S      The Snipping Tool of Windows. While you choose, the edges of the screen
                   glow in your colors. Then a small card has buttons to edit the picture,
                   read the text in it, pin it over your windows or save it. You can also
                   drag it from there into another program
  Ctrl+Alt+4       The same, and so do the scissors on the bar
  Ctrl+Alt+5       Drag over text you can't select, and it is copied. Uses the text reader
                   of Windows, in the languages Windows has
  Our own tool from before is still there: Settings > Extras > Screenshot tool > Ours. The
  glow and the card have a switch there too. With ours you can change the part you chose,
  draw on it, and take the same part again (Ctrl+Alt+Shift+I). On Linux ours is the normal
  one, with Super+Shift+S, and you can pick another program there. All your screenshots are in one window: type
  screenshots in the search, or right-click the scissors. Scroll over a pinned picture to change its size,
  double-click closes it.

LIVING WALLPAPER AND HOT CORNERS
  Ctrl+Alt+Shift+K puts all open windows next to each other: pick one of eight layouts, and
  0 puts them back. Ctrl+Alt+Shift+F switches the microphone off for every program.
  Standby screen: a big clock, the weather and your music when you are away. Switch it on in
  Settings > Extras.
  Stars, snow, fireflies, rain, bubbles, embers, petals or shooting stars between your wallpaper and your windows: Settings > Desktop
  cards. It rests during games, on battery and when windows cover the desktop.
  Lost your mouse? Ctrl+Alt+Shift+U, and rings run to it.
  Hot corners are in Settings > Extras: pick what happens when the mouse waits in a corner.

CLIPBOARD
  Win+V or Ctrl+Alt+Shift+V shows everything you copied. Switch it on there, or in
  Settings > Extras. Type to find something. Enter pastes it, Shift+Enter without fonts and
  colors, Ctrl+P pins it, Delete takes it away. Right-click for more. It is gone when you
  sign out, only what you pin is saved. While it is off, Win+V opens the one of Windows.

THE WHEEL
  Hold Ctrl+Alt, press the key left of 1, move the mouse to one of the eight and let go.
  Or let go first and click it, or press 1 to 8. Right-click it to change what is on it.

SHELF
  Ctrl+Alt+Shift+S opens a small place for files, links and text. Drag them in, go to the
  other folder or program, drag them out one by one or all at once. The copy button puts
  what you copied on it. Files are only copied or moved when you drop them somewhere.

MINI WINDOW, SPOTLIGHT AND QR CODE
  Ctrl+Alt+Shift+M makes the window small, in a corner and above all others. Again puts it
  back. Ctrl+Alt+Shift+L makes everything dark but the window you use. Ctrl+Alt+Shift+Q
  makes a QR code of the link or text you copied, for your phone.

PHONE
  Ctrl+Alt+Shift+P shows a code. Scan it with the camera of your phone, and a page opens
  there. It needs no app and no account, for iPhone and Android. Pictures and files you pick
  on the phone land in Downloads, and text is copied, ready to paste. Drop files on the
  window to get them on the phone. In Files: right-click > Send to my phone.
  Both have to be on the same Wi-Fi. If Windows asks, allow it for private networks.
  Everything stays in your own network, but it is not encrypted, so don't use it on a Wi-Fi
  you share with strangers. The address is new each time and stops working when you close
  the window, or after half an hour without anybody.

RULER AND CALM SOUNDS
  Ctrl+Alt+Shift+R measures: hold the mouse over something and it finds the edges, or drag a
  box. A click copies the size. In real pixels.
  Ctrl+Alt+Shift+C plays a calm sound, and stops it again. Pick which one and how loud in
  Settings > Extras. The app Calm sounds mixes nine of them: rain, waves, campfire, stream,
  wind, summer night, train, space and fan. It can stop by itself while you fall asleep.

ANOTHER PC
  Settings > My setups > Save as a file. Open that file in the same place on the other PC,
  with Windows or Linux, and it has your theme, bar, shortcuts, routines and wheel. Between
  Windows and Linux, shortcuts that open a program are left out: those have other names.

YOUR TIME
  Settings > Your time counts which programs you use, once you switch it on. It counts the
  window you are using, and stops when you leave the PC for two minutes. A game or film
  that fills the screen counts on.

NUMBERS OVER GAMES
  Settings > Extras puts processor, graphics card, heat, memory and the time in a corner
  while you play. Ctrl+Alt+Shift+O shows them all the time. A game in exclusive full screen
  may cover them, so set it to borderless.

ROUTINES
  When something happens, your PC does what you want. Settings > Routines has a few to
  start with. Type the name of one in the search to start it yourself.
  "Only if" makes it wait for more: between two times, on some days, while a program is
  open, in a Wi-Fi, with the charger in. All of them have to be true. "Wait" makes a
  break between two things.

TIDY
  It looks at the single files of one folder, Downloads if you pick no other. Nothing is
  deleted and nothing is written over: a second photo.jpg becomes photo (2).jpg. Folders,
  shortcuts, hidden files, unfinished downloads and what changed in the last two minutes
  stay where they are, and it refuses folders of Windows and of programs. "Take it back"
  works for the last three times. By itself it only runs when you switch that on: once a
  day, with files older than a week.

CONNECTION
  As long as its window is open, it asks your router and the internet (1.1.1.1, or 8.8.8.8)
  once a second, and says in words what is wrong. With "Tell me when the internet is gone"
  it asks every ten seconds without the window too, and writes every break down. That is
  off until you turn it on. "Look" asks all addresses of your home network once, to show
  who is in it. Nothing about your network is sent anywhere.

BACKUP
  Click New backup, pick your folders and another drive, and how often. In the folder
  "Nebula backup" there, Now has the newest copies and Before has what you changed or
  deleted. They are normal files. Bring back finds one and puts it where it was, next to
  the one that is there now. Your own folders are only read.
  Is the drive not plugged in? Then it copies when you plug it in, and tells you when the
  copies are getting old. Files that are only in the cloud (OneDrive) are left out.
  A drive that is always in the PC can be lost together with it, so a USB drive that you
  keep somewhere else is better.

ALT+TAB
  Hold Alt and tap Tab. Shift goes back, arrow keys and the mouse work too, 1 to 9 goes
  straight to a window, the key above Tab to the next window of the same program, Delete
  closes a window, Esc cancels. It shows the windows of all desktops. Above a program that
  runs as administrator you get the menu of Windows. Turn it off in Settings > Extras.

SEARCH
  Tap the Windows key, type, press Enter. Esc or another tap closes it.
  Shortcuts like Win+E, Win+D and Win+L work as always. Alt+Space opens it too.
  Just type        apps, all settings, sums like 12*7.5, web, shut down
  Reminders        remind 10 min pizza, or: remind at 17:30 call Sam. "remind" shows them
                   Again and again: remind every day at 8 pills, every monday at 9
                   trash, every 2 hours drink
  Commands         game mode, next wallpaper, surprise colors, dark or light, keep awake,
                   desktop icons, restart the bar, clean up, screenshot, desktop cards,
                   clipboard, the wheel, your time, numbers in the corner,
                   clock, new timer, shelf, QR code, phone, ruler, calm sounds, shortcuts,
                   emoji, draw on the screen, zoom in, change copied text,
                   new password, and the names of your routines
  Start with one of these, then a space, for more:
    /  files          win  open windows     cb  clipboard history
    :  emoji          bm   bookmarks        !   close a stuck program
    $  currency       ~    units            tz  world clock      c:  colors
  Clipboard history has to be on in Windows (Settings > System > Clipboard).
  Want the Start menu back on the Windows key? Open a terminal in this folder:
    .\Install.bat -WindowsKey start       (-WindowsKey search turns it on again)

NUMBER AND PALETTE LABS
  Number lab works with one number at a time: type it in binary, octal, decimal or hex
  (0x, 0o and 0b prefixes and underscores are welcome) and it lists binary, octal,
  decimal and hex, the 32-bit signed and unsigned values, how many bits are set, the bit
  length and the byte size. With a second number in the same base it does AND, OR, XOR,
  Shift left and Shift right on 32-bit values; Use result puts the answer into the number
  box as decimal. The text box turns characters into Unicode code points, decimal values,
  UTF-8 bytes and HTML entities. Copy either table and it remembers your number, base,
  operation, second number and text. Type number lab or number in the search.
  Palette lab starts from a hex color like #2eb4ff, 2eb4ff or #2bf, or pick one with the
  color wheel. Pick Complementary, Analogous, Triadic, Tetradic, Split complementary or
  Monochromatic to see the harmony, nine tints and shades from dark to light, a live
  preview, WCAG contrast on the dark background and CSS variables. Click any swatch to
  copy its hex, copy the palette with contrast ratios or copy the CSS. It remembers your
  last color and scheme. Type palette lab or palette in the search. Both labs work on
  Windows and Linux, and the website has browser versions in the Playground.

DATE AND GRADIENT LABS
  Date lab compares any two dates, written as 2026-12-26, 26/12/2026, 26 Dec 2026,
  or the words today, tomorrow and yesterday. It shows the difference in days, weeks
  and remainder days, weekdays and weekend days, hours and minutes, plus the calendar
  gap in years, months and days. Each date gets its own facts: weekday, ISO week and
  year, quarter, day of the year, days left, leap year, days in the month and the
  Unix timestamps for the start and end of that day in UTC. Move the start by days,
  weeks, months or business days, and Use as end puts the answer in the end box.
  Swap the dates, copy the whole report, the date pair or the moved date; it remembers
  your dates, amount and unit. Type date lab in the search.
  Gradient lab takes two to six hex colors, comma, space or semicolon separated, and
  offers Linear, Radial and Conic styles with an angle. The preview and CSS update as
  you type. Choose from ten presets (Nebula, Sunset, Aurora, Ocean, Ember, Candy, Mint,
  Midnight, Tie-dye and Halo), reverse the stops, add a stop from a blend of the last
  two or remove one, roll random colors, or click a swatch to pick it from a color
  dialog. Copy the CSS rule, the list of stops or just the colors; it remembers your
  gradient, style and angle. Both labs work on Windows and Linux, and the website has
  browser versions in the Playground.

LOREM LAB
  Lorem lab makes placeholder text in the shape you need: paragraphs, sentences,
  words, a bullet list or a numbered list. Type how many, switch Start with Lorem
  ipsum on or off, and turn HTML output on when you want markup instead of plain
  text. Generate makes a fresh set, Copy text copies the plain version and Copy
  HTML copies the markup even while the preview shows plain text. It remembers
  your kind, count and toggles. The UUID section makes 1 to 50 random version 4
  identifiers at a time, with Uppercase and Braces switches, New UUIDs and Copy
  UUIDs. Nothing leaves your PC. Type lorem lab, lorem or uuid in the search.
  Lorem lab works on Windows and Linux, and the website has a browser version in
  the Playground.

CHANCE LAB
  Chance lab is a small, fair and offline roll of the dice for Windows and Linux.
  Pick what to do at the top: Dice, Coins, Random number, Pick one, Shuffle lines
  or Random color. For dice choose d4, d6, d8, d10, d12, d20 or d100, how many (1
  to 20) and a modifier from -50 to 50; the result shows every die, the modifier
  and the total. Coins flips 1 to 20 coins and counts heads and tails. Random
  number draws a whole number between the two numbers you type, both ends
  included. Pick one chooses a line from your list, and Shuffle lines returns your
  lines in a new order without dropping any. Random color shows the hex value,
  its rgb() parts and a swatch filled with the color. Press Roll or Enter to roll,
  Copy result copies the newest roll and Copy history copies every roll. It keeps
  your choices and the last 40 results, and nothing leaves your PC. Type chance
  lab, dice, coin or shuffle in the search, or use Ctrl+Alt+Shift+6. The website
  has a browser version in the Playground.

FULL SCREEN AND THE BAR
  While a game, video or any other window covers the whole screen, the bar hides
  itself so it never sits over the app or swallows clicks near the bottom edge.
  It checks the visible top-level windows a few times a second on Windows, so it
  works for F11 full screen, borderless games and full-screen browser videos even
  when Windows sends no full-screen notification. As soon as the covering window
  is closed, minimised or resized, the bar comes back on its own. The option is
  hide_on_fullscreen in the window_flags block of config.yaml and is on by
  default. On Windows you can also switch it in Settings > The bar > Full
  screen and windows > Hide the bar in full-screen apps. Next to it, Maximized
  windows stop above the bar writes windows_app_bar in config.yaml: on keeps
  a maximized window from covering the bar, off lets it use the whole screen.
  On Linux the bar already hides on a whole-screen window when the desktop uses
  loose or native mode.

SAMPLE LAB
  Sample lab makes test data that stays on your PC. Pick People, Companies,
  Products or Places, how many rows (1 to 200) and the format: CSV, JSON,
  readable lines, SQL INSERT statements, TSV, a Markdown table or one JSON
  object per line (JSON Lines). People get names, work email,
  phone, company, city, country and birth date; companies get industry, email,
  phone, city, country, employees and founded year; products get a name, SKU,
  category, price, stock and rating; places get a name, kind, street, city,
  country, postcode and coordinates. Leave Seed empty for fresh data every
  time, or type a word or number so Make new repeats the exact same rows.
  Copy puts everything on the clipboard and Save file writes it where you
  pick, with the right extension for the format. It remembers your choices and
  last data, and works on Windows and Linux. Type sample lab, fake data or mock
  in the search, or use Ctrl+Alt+Shift+7.

VISION LAB
  Vision lab shows how a color looks with four kinds of color blindness:
  protanopia, deuteranopia, tritanopia and achromatopsia. Type a hex color
  like #2eb4ff or 2bf; every row updates as you type, with the original first
  and a swatch, hex code and white and dark text contrast for each version.
  Pick color opens a color picker, Random color tries a new one, and Strength
  switches between Full, Moderate (75%) and Mild (50%) so you can see how the
  same color shifts part of the way. Copy original copies what you typed and
  Copy all copies the original plus all four simulated colors. Invalid colors
  show a clear message instead of guessing. It remembers your last color and
  strength, works on Windows and Linux, and nothing leaves your PC. Type vision
  lab, color blind or accessibility in the search, or use Ctrl+Alt+Shift+8. The
  website has a browser version in the Playground with the same strength
  choices.

TABLE LAB
  Table lab opens or takes pasted CSV and TSV tables. Commas, tabs, semicolons
  and pipes are detected by themselves, and First row is headers is on by
  default. Open file reads CSV, TSV or text files; Use sample puts a small
  sales table in the box. Sort by any column in A to Z or Z to A order, with
  numbers sorted as numbers so 2 comes before 10, and Keep only narrows the
  rows to those that contain every word you type. Column totals show how many
  cells are filled, how many are unique, and for number columns the sum,
  average, minimum and maximum. Copy CSV copies the rows you see, Save CSV
  writes them to a file, and it remembers your last table and settings. It
  works on Windows and Linux, and nothing leaves your PC. Type table lab, csv
  or tsv in the search, or use Ctrl+Alt+Shift+9.

CHART LAB
  Chart lab turns rows of labels and numbers into a bar, line or pie chart.
  Paste rows like Apples, 12 - commas, tabs, semicolons, pipes and spaces all
  work, plain numbers get line numbers as labels, and up to 24 rows fit. Open
  file reads a text, CSV or TSV file, Use sample fills a fruit basket, and the
  chart type and title can be changed at any time. The summary gives the row
  count, total, average, largest and smallest values, and Copy summary puts it
  on the clipboard. Save PNG writes a picture of the chart, and it remembers
  your rows, chart type, title and last file between visits. Pie charts need
  numbers above zero. It works on Windows and Linux, and nothing leaves your PC.
  Type chart lab, chart, graph, plot or pie in the search, or use
  Ctrl+Alt+Shift+minus.

PODS AND AIRPODS
  Pods shows your AirPods or AirPods Max battery and controls on the taskbar. It reads
  the status file and control tool of librepods, the daemon behind the Omarchy Omapods
  plugin (https://plugins.omarchy.org/plugin.html?id=io.github.thisisgm.omapods).
  NebulaMapper has its own Python implementation; install and run librepods separately.
  The status file is $XDG_STATE_HOME/librepods/status.json, or
  ~/.local/state/librepods/status.json when XDG_STATE_HOME is not set. The control tool
  is librepods-ctl on PATH or in ~/.local/bin. NebulaMapper never bundles the daemon.
  Linux bar: the Pods widget shows an earbuds or headphones glyph and the battery
  percentage. Left-click opens the popup, right-click cycles Off, Transparency, Adaptive
  and ANC (only the modes the device supports), the wheel steps the mode or changes the
  adaptive level while Adaptive is on, and middle-click refreshes the status file. The
  widget hides while librepods is not running; start the bar with NEBULA_PODS_ALWAYS_SHOW=1
  to keep it visible, or set hide_when_disconnected: false in a Linux-only copy of the
  widget options (the default config.yaml stays valid for YASB on Windows). Run
  nebula bar pods to open the popup from a
  terminal. In the popup, O, T, A and N choose a listening mode, C toggles conversational
  awareness, B toggles one-bud ANC, E cycles ear detection, R refreshes, Left and Right
  change the adaptive level and Escape closes it.
  Pods app (Windows and Linux): open Pods from the star menu, All our apps, the search
  or the Pods button on the Windows bar. Choose a status file with the file picker or
  drop a status.json on the window, and type a control command if librepods-ctl is
  somewhere else (for example wsl librepods-ctl). The app can also read NEBULA_PODS_STATUS
  and NEBULA_PODS_CTL from the environment and saves the paths you pick. A missing file
  means librepods is not running; an unknown or newer schema, empty file or invalid JSON
  shows a clear message instead of guessing.
  Reading the status: left, right, case and headset each report level, charging and
  in-ear state; the case shows the lid state when librepods provides it. Older daemons
  that leave out capability keys fall back to the model (Pro series gets Adaptive,
  conversational awareness and one-bud ANC; other models get Off). Controls apply at once
  and fall back to the daemon's report with an error message if the command fails.
  Windows needs a status source of its own (for example librepods under WSL, with
  NEBULA_PODS_STATUS pointing at its status.json). The live bar widget and popup are
  Linux features; on Windows the Pods button opens the Pods app. The website has an
  interactive Pods panel and setup notes at https://nebulataskbar.onyqos.com/pods.

STATUS PANEL
  Status       Processor, graphics card, memory, disks, internet and ping, the
               busiest apps, sound, weather, to-do, updates and more. The line on
               top tells you when something needs attention. "Test speed" measures
               your internet and uses up to 100 MB for that. The switches are for
               how clear everything is, game mode, glowing borders and keeping the PC awake
  History      Graphs of the last 5 minutes
  This PC      Your parts, screens and Windows version. The copy button copies them
  Shortcuts    All of them
  What's new   The same list as CHANGELOG.txt

SHORTCUTS, with Ctrl+Alt (press Ctrl+Alt+/ to see them on screen)
  S  status           T  history graphs    H  star menu        Space  all apps
  O  weather          M  now playing       L  to-do list       N  notes
  F  focus timer      U  wallpapers        W  Wi-Fi            B  Bluetooth
  V  volume           K  mute microphone   I  notifications    D  calendar
  C  control center
  X  copy the color under the mouse        E  paste as plain text
  1, 2, 3  window to a third of the screen  Z  center the window
  Y  see-through window, again for more    P  keep this window on top
  Q  remember where all windows are        R  put them back, also after a restart
  G  glowing window borders                A  keep the PC awake
  Glowing borders need Windows 11. On Windows 10 the shortcut says so, and the rest
  of the bar works as usual.
  Enter  Terminal     J  Downloads folder  ,  settings         .  theme maker
  4  screenshot       5  copy text on the screen
  6  picture viewer   7  files             8  notepad          9  calculator
  0  task manager     key left of 1  the wheel
  With Shift too:
  V  clipboard        O  numbers           M  mini window      L  spotlight
  T  clock            S  shelf             Q  QR code          P  phone
  R  ruler            C  calm sounds       E  emoji and signs  D  draw on the screen
  Z  zoom in          X  change copied text  W  desktop icons on or off
  Space  maximize or restore the window   \  minimize the window
  ,  contacts
  Change any of them in Settings > Shortcuts, or add your own for apps, folders, websites,
  or a text to type for you. They work at once.

THE THEME, INSIDE YOUR APPS
  Real themes are added to these when they are on your PC:
    Terminal, VS Code   nothing to do
    OBS 30.2 or newer   nothing to do if OBS was closed. Otherwise pick
                        NebulaMapper in Settings > Appearance > Style
    Discord             only with Vencord or Vesktop, which are not made by
                        Discord and are against its rules. Not installed for you
    Brave, Chrome, Edge  double-click Browser-Theme.bat and follow the four steps
  Installed one of these later? Run Update.bat.
  Other apps keep their own colors inside, because they can't load a theme.

  App icons on the bar, in search and in the tray are blue, violet and crimson.
  Windows goes to dark mode with violet highlights and title bars. Some apps notice
  this only after you sign out and in again.

  To turn parts off, open a terminal in this folder:
    .\Install.bat -AppThemes off          (-AppThemes on turns it on again)
    .\Install.bat -Icons original         (-Icons nebula turns it on again)
    .\Install.bat -Colors keep            (-Colors theme turns it on again)
  Other colors? Use the theme maker.

UPDATES
- They come from github.com/GalaxyFSRP1/Nebula-Taskbar. Only install this if you trust
  the owner of that page, because updates run on your PC without asking.
- They are installed right after you sign in, or when nobody has used the PC for 5
  minutes. The bar goes away for a moment. Never during a game, a full-screen video, or
  while one of the NebulaMapper apps is open.
- Every file is checked before it is used. If the new version does not start, the one you
  had comes back.
- If Windows has to give permission, you see a message above the bar. Click it to install.
- To do it now: Settings > Updates and care > Check now, or double-click Update.bat.
- To turn it off: the switch right below that button.
- What happened is in %LOCALAPPDATA%\VioletTaskbar\update\update.log

SMALLER SCREENS
On smaller screens the installer leaves out some widgets so everything fits.
To choose yourself, open a terminal in this folder and run one of these:
  .\Install.bat -Size full
  .\Install.bat -Size large
  .\Install.bat -Size medium
  .\Install.bat -Size small
Updates remember the size you picked.

GOOD TO KNOW
- A shortcut does nothing? Look in Settings > Shortcuts. One with a warning sign has the
  same keys as another one: click them and press others. While a program that runs as
  administrator is in front, keys that another program uses too don't reach the taskbar.
- Wi-Fi list empty? Windows needs Location turned on to list networks.
- Bar too small or too big? Change it in the theme maker.
- An app or game is missing on the bar? See Settings > Open windows.
- The bar rests while a game or video fills the screen. Turn that off in Settings > Nebula
  theme.
- A part of the bar is missing? When it is full, some parts make room for your apps:
  internet speed first, then the bin, wallpapers and disk. They come back by themselves.
- A game stands still and only its debug console moves or shows? A click inside a console
  pauses the game. Click the console and press Esc.
- No nine dots, heart or new apps? They need the permission that Windows asks for
  during the install. Run Update.bat again and click Yes.
- Celsius: Settings > The bar.

SETTINGS FILES, in  %USERPROFILE%\.config\yasb
  config.yaml   What is on the bar
  styles.css    How it looks. --opacity near the top sets how see-through the bar
                is: 0.25 is 75% see-through, 1 is solid. The theme maker sets
                this for the popups and apps too
  my-style.css  Your own look. Updates never touch this file
  shortcuts.txt Your own shortcuts. Updates only add the ones that are new

Updates replace config.yaml and styles.css. They carry over your theme, your star menu, the
parts you took out and every single value you changed in config.yaml. Widgets you added
yourself and changes in styles.css are not carried over (use my-style.css for those). Your
old files are in %LOCALAPPDATA%\VioletTaskbar\previous.
To start again with fresh settings: .\Install.bat -Reset

WHAT IT CHANGES ON YOUR PC
- Installs YASB 2.1.0, a free open-source bar for Windows (github.com/amnweb/yasb)
- Replaces your YASB settings, if you had any (they are backed up)
- Changes one file of YASB (lib\library.zip) for the colored icons, app drawer,
  status panel and the apps, and adds nebula.exe, which is a copy of yasb.exe that
  starts the apps. This needs permission once. The original is kept next to it. What
  changed is readable in files\patch\source
- Opens a page for your phone in your own network, only while the Phone window is open
- Adds the apps to your Start menu. They keep running in the background for Alt+Tab,
  which takes roughly 200 MB of memory
- Lets your account change those files (library.zip, its original and nebula.exe), so that
  updates don't need permission each time. The rest of YASB stays protected
- Keeps a copy of itself in %LOCALAPPDATA%\VioletTaskbar\app, for updates. The .msi also
  keeps its files in %LOCALAPPDATA%\NebulaMapper Setup
- Asks GitHub every 3 hours for the newest version number. Nothing about you or your PC is
  sent along
- Sets dark mode, the accent color and title bar colors. The old values are saved
- Adds a theme to Terminal, VS Code, OBS and Vencord if you have them, and picks it
  there. Uninstall puts your old choice back
- Adds 3 fonts for your user account
- Adds virtual desktops until you have 5 (.\Install.bat -NoDesktops skips this)
- Hides the Windows taskbar while the new bar is running. If the bar ever
  closes, the Windows taskbar comes back by itself after a few seconds.
- Listens for the Windows key so that a tap opens search, and for Alt+Tab. No keys
  are saved or sent anywhere.
- While the status panel is open, checks the internet by connecting to 1.1.1.1. The
  speed test downloads from Cloudflare, only when you click it
- Labels File Explorer windows so the bar can group them. Because of that, right-
  clicking File Explorer on the bar shows the normal menu, without pinned folders.
- Starts both when you sign in
