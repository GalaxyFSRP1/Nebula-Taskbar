"""NebulaMapper: our apps, our settings, quick commands and reminders in the search of the bar."""

import logging
import os
import subprocess
import sys
from datetime import date
from typing import Any

from core.widgets.services.quick_launch.base_provider import BaseProvider, ProviderResult

DEFAULT = ("#1ea0ff", "#8a54e8", "#ff2e5c")

# Title, what it does, sign, other words for it, what nebula.exe should do
COMMANDS: tuple[tuple[str, str, str, str, str], ...] = (
    ("Game mode", "On or off: quiet, fast and awake", "\ue7fc", "gaming performance fps do not disturb", "do game"),
    ("Screenshot", "A part, a window or everything", "\ue722", "snip capture screen print picture", "shot"),
    ("Copy text from the screen", "Reads the words in a picture or a video", "\ue8d2", "ocr read scan recognize", "shot text"),
    ("Record a GIF", "Of a part of the screen, up to a minute", "\ue768", "screen recording video capture clip", "shot gif"),
    ("Pin a part of the screen", "It stays above your windows", "\ue718", "float keep on top sticky", "shot pin"),
    ("Screenshot in 5 seconds", "Time to open a menu first", "\ue823", "delay timer countdown wait snip", "shot wait 5"),
    ("The same part again", "A screenshot of the same place as last time", "\ue72c", "repeat last screenshot region snip", "shot again"),
    ("Copy a color from the screen", "Click it, and it is copied", "\ue790", "eyedropper color picker hex pipette", "shot color"),
    ("Colors", "Mix one, find what goes with it, make it your theme", "\ue790", "color picker palette hex rgb hsl cmyk contrast eyedropper", "colors"),
    ("Games", "Chess, Solitaire, Reversi, Pairs, Word, Typing, Blocks, Bricks, Snake, 2048, Mines, Sudoku Four in a row, Checkers, Rocks and Tower", "\ue7fc", "play draughts stack asteroids space chess cards klondike othello memory wordle guess type speed wpm tetris snake 2048 minesweeper breakout sudoku connect four arcade solitaire bored", "games"),
    ("Habits", "What you want to do every day, and how many days in a row", "\ue73e", "streak daily tracker routine goals", "habits"),
    ("To-do", "What you still have to do", "\ue9d5", "todo list tasks remember shopping checklist", "todo"),
    ("Learn", "Cards for words, tests and names", "\ue7c3", "flashcards vocabulary study school language anki quizlet", "learn"),
    ("Wallpaper maker", "New pictures in your colors, one every day if you like", "\ue91b", "background desktop picture generate abstract space aurora planet", "walls"),
    ("Plans", "Boards with lists of cards you drag along", "\ue8a9", "kanban board trello project cards tasks", "plans"),
    ("Backup", "Copies of your folders on another drive", "\ue74e", "restore copy save usb external drive safe file history", "backup"),
    ("Make the backups now", "All of them, one after the other", "\ue74e", "backup copy save start", "do backup"),
    ("Birthdays", "Who has one next, and how old they get", "\ue77b", "anniversary gift age contacts wedding", "birthdays"),
    ("Contacts", "Names, numbers and emails in one book", "\ue8d4", "address book phone email vcf vcard csv people friends family", "contacts"),
    ("Links", "Bookmarks and a reading list, with folders", "\ue71d", "bookmark url website favorite browser reading list chrome firefox edge", "links"),
    ("Stash", "Where your things are, with receipts and warranties", "\ue74e", "inventory belongings items warranty receipt serial place storage", "stash"),
    ("Quick texts", "What you write again and again. A short word pastes it", "\ue8d2", "snippets template canned paste address", "quick"),
    ("Connection", "Why the internet is slow or gone, and who is in your network", "\ue839", "ping latency lag router wifi devices offline network", "connection"),
    ("Beats", "Make your own music", "\uec4f", "drum machine sequencer song melody bass compose", "beats"),
    ("PDF", "Join files, take pages out, turn them, make it smaller", "\uf16a", "merge combine split extract pages rotate compress shrink scan document", "pdf"),
    ("Tidy", "Puts a full folder, like Downloads, into folders", "\uec05", "sort organize clean downloads desktop files folders mess", "tidy"),
    ("Ideas", "Mind maps, made with the keyboard", "\uea80", "mindmap mind map brainstorm thoughts tree branches", "ideas"),
    ("Recipes", "From any website, for as many as you are", "\uec32", "cook cooking food kitchen meal dinner bake ingredients", "recipes"),
    ("Diary", "A page for every day, and how it was", "\ue70b", "journal mood write day log memory", "diary"),
    ("Mix calm sounds", "Rain, a campfire, wind, a train and more, with a timer", "\ue767", "ambient noise sleep focus relax mixer fire forest crickets", "sounds"),
    ("Change pictures", "Many at once: smaller, another format, or one PDF", "\ue895", "convert resize images photos jpg png webp pdf compress batch shrink", "convert"),
    ("Passwords", "Makes strong ones, and saves none", "\ue72e", "password generator random secure pin passphrase", "passwords"),
    ("Read copied text aloud", "Again to stop it", "\ue767", "speak voice tts listen narrator", "do read"),
    ("Share a bill", "With a tip, and what a loan costs", "\ue8ef", "tip split people loan interest mortgage monthly", "calculator pay"),
    ("Money", "What comes in and goes out, and a budget", "\ue94c", "budget spending expenses finance salary bank savings", "money"),
    ("What I pay every month", "And what it costs in a year", "\ue94c", "subscriptions netflix spotify rent bills recurring", "money subs"),
    ("Work", "A clock for each client, and what you earned", "\ue823", "freelance hours client job time tracker earn", "work"),
    ("Invoices", "As PDF, made from your hours", "\ue8a5", "invoice bill client pdf pay", "work bills"),
    ("Work clock on or off", "For the client you worked for last", "\ue768", "start stop timer track hours", "do work"),
    ("Prices", "Coins and currencies, and a message at your price", "\ue9d2", "crypto bitcoin ethereum btc eth exchange rate alert", "prices"),
    ("Compare texts", "What is different in two texts or files", "\ue8c8", "diff difference merge files", "compare"),
    ("Markdown lab", "Write Markdown and see the page as you type", "\ue8a5", "markdown md preview html readme editor notes", "markdown"),
    ("Typing test", "How fast and how accurate you type, with best scores", "\ue765", "typing wpm speed keyboard practice words challenge", "typing"),
    ("Cron lab", "Explain a cron schedule and show the next runs", "\ue823", "cron crontab schedule recurring job every weekday minutes hours timer", "cron"),
    ("Subnet lab", "IPv4 subnet mask, hosts and smaller networks", "\ue774", "subnet ipv4 ip cidr netmask broadcast network calculator split hosts", "subnet"),
    ("Readability lab", "Counts, reading time and readability scores for any text", "\ue8c8", "readability flesch kincaid grade reading time syllables sentences words text stats", "readability"),
    ("Contrast lab", "WCAG contrast ratio for text and background colors", "\ue790", "contrast wcag accessibility color ratio aa aaa text background dark light", "contrast"),
    ("Morse lab", "Text to Morse code and Morse back to text, with timing", "\ue8d2", "morse code dots dashes telegraph translate timing signal", "morse"),
    ("Cipher lab", "Caesar, ROT13, Atbash and Vigenere ciphers both ways", "\ue72e", "cipher caesar rot13 atbash vigenere encrypt decrypt secret code shift key", "cipher"),
    ("Pods", "AirPods battery, listening modes and ear detection through librepods", "\ue7f6", "pods airpods battery earbuds noise cancellation anc transparency adaptive librepods listening mode ear detection", "pods"),
    ("Number lab", "Bases, 32-bit bits and character codes", "\ue8ef", "number lab base converter binary octal decimal hex hexadecimal bitwise and or xor shift bits unicode ascii utf-8 character codes", "number"),
    ("Palette lab", "Color harmonies, tints, shades and CSS from one color", "\ue790", "palette lab color colours scheme harmony complementary analogous triadic tetradic split monochromatic tints shades css hex rgb hsl", "palette"),
    ("Date lab", "Differences, date maths, weekdays and timestamps", "\ue787", "date lab calculator days between difference add subtract business days weekday week number iso timestamp unix leap year age calendar", "datelab"),
    ("Gradient lab", "Multi-stop gradients, presets and CSS", "\ue8b9", "gradient lab css linear radial conic colors stops presets angle background generator fade", "gradient"),
    ("Lorem lab", "Placeholder text, lists and UUIDs", "\ue8e9", "lorem lab ipsum placeholder filler dummy text paragraphs sentences words bullet numbered list uuid guid random id", "lorem"),
    ("Chance lab", "Dice, coins, numbers, picks and shuffles", "\ue8ef", "chance lab dice roll d4 d6 d8 d10 d12 d20 d100 coin flip heads tails random number pick choose shuffle lines hex color", "chance"),
    ("Sample lab", "Fake people, companies, products and places for tests", "\ue8a5", "sample lab fake data mock test people names emails companies products places csv json sql seed generator", "samplelab"),
    ("Vision lab", "How colors look with color blindness and how text reads", "\ue7b3", "vision lab color blindness protanopia deuteranopia tritanopia achromatopsia accessibility contrast simulator", "visionlab"),
    ("Table lab", "Open CSV and TSV tables, sort, filter and sum columns", "\ue80a", "table lab csv tsv spreadsheet sort filter search column totals sum average min max rows columns data", "tablelab"),
    ("Chart lab", "Turn rows of labels and numbers into bar, line or pie charts", "\ue9d2", "chart lab bar line pie graph plot data numbers labels save png chart", "chartlab"),
    ("Weather", "Now, hour by hour, ten days, sun and air", "\ue706", "forecast rain temperature sun wind snow uv air quality", "weather"),
    ("News", "From the websites you pick", "\ue8a5", "rss headlines feed read articles", "news"),
    ("Window layouts", "Puts all windows next to each other", "\ue8a9", "snap tile split arrange side by side fancyzones grid", "layouts"),
    ("Windows as before", "Where they were before the layout", "\ue7a7", "undo layout restore windows", "do layout back"),
    ("Standby screen", "A big clock, the weather and your music", "\ue708", "screensaver screen saver idle clock ambient", "do standby"),
    ("Microphone off or on", "For every program at once", "\ue720", "mute mic unmute microphone discord teams zoom", "do mic"),
    ("Brighter", "Every screen that lets us", "\ue706", "brightness screen up light", "do bright up"),
    ("Darker", "Every screen that lets us", "\ue706", "brightness screen down dim", "do bright down"),
    ("Graphs", "Draws what you type, like x^2", "\ue9d9", "plot function graph math curve calculator", "calculator graph"),
    ("Convert money", "Dollars, euros and 28 more", "\ue8ef", "currency exchange rate euro dollar pound yen convert", "calculator money"),
    ("Duplicate files", "The same thing twice, and what it costs", "\ue8c8", "double copies clean space storage same", "twins"),
    ("Find my mouse", "Rings run to it", "\ue962", "cursor pointer lost where locate", "do mouse"),
    ("All screenshots", "Look, copy, edit, read or throw away", "\ue8b9", "gallery snips captures pictures folder", "gallery"),
    ("Speed test", "How fast your internet is", "\ue774", "internet speedtest mbit ping download upload network wifi slow", "speed"),
    ("Living wallpaper", "Stars, snow, rain, bubbles and more, on or off", "\ue706", "animated live background particles", "do sky"),
    ("Hot corners", "Put the mouse into a corner, and something happens", "\ue945", "screen edge corner mouse gesture", "settings hot corner"),
    ("Desktop cards", "On or off: clock, weather, music, your PC", "\ue7f9", "widgets gadgets", "do cards"),
    ("Clipboard", "What you copied before, to paste it again", "\ue8c8", "history copy paste clips", "clips"),
    ("Clock", "Other cities, timers, stopwatch, alarms", "\ue823", "world time zone timer alarm stopwatch countdown", "clock"),
    ("New timer", "Rings when the time is up", "\ue823", "countdown egg minutes alarm", "clock timers"),
    ("Shelf", "A place for files on their way somewhere else", "\ue8b7", "drop drag basket collect files", "shelf"),
    ("QR code", "Of the link you copied, for your phone", "\ue8ea", "scan phone link share", "qr"),
    ("Phone", "Send files and text to it, or get them from it", "\ue8ea", "send share transfer photos android iphone wifi airdrop upload", "phone"),
    ("Ruler", "Measures anything on the screen, in pixels", "\ue70f", "measure size pixel distance width height", "ruler"),
    ("Emoji and signs", "Find one, press Enter, pasted", "\ue734", "smiley face heart arrow symbol special character euro emoticon", "emoji"),
    ("Draw on the screen", "Circle something, or use it as a board", "\ue70f", "pen marker paint annotate arrow whiteboard present", "draw"),
    ("Zoom in", "The wheel makes the screen bigger", "\ue8a3", "magnifier magnify enlarge glass read small", "zoom"),
    ("Change copied text", "Capitals, sort, tidy JSON, links, Base64", "\ue8d2", "uppercase lowercase convert format json base64 url encode clean clipboard", "texts"),
    ("All our apps", "Everything in one window", "\ue71d", "apps list programs menu tools", "apps"),
    ("Calendar", "Your events, with a reminder", "\ue787", "date month event appointment birthday outlook google ics", "calendar"),
    ("Notes", "Stick them on the screen", "\ue718", "sticky notes post-it memo write", "notes"),
    ("New note", "Write something down", "\ue718", "sticky note post-it memo", "notes new"),
    ("Paint", "Draw and change pictures", "\ue790", "mspaint draw brush canvas edit image", "paint"),
    ("Music and films", "Plays your folders", "\ue767", "media player mp3 song video play groove vlc", "music"),
    ("Voice recorder", "The microphone, saved", "\ue720", "sound recorder microphone audio record voice", "recorder"),
    ("Terminal", "Commands, with tabs", "\ue756", "cmd command prompt powershell console bash shell", "terminal"),
    ("What fills the drive", "Every folder as a block", "\ue9d2", "disk usage space storage big files treemap windirstat", "space"),
    ("Fonts", "Your own words in every font", "\ue8d2", "typeface letters install ttf otf", "fonts"),
    ("Run", "A program, folder or website", "\ue768", "run dialog win+r execute start", "runbox"),
    ("New password", "A strong one, copied. Nobody keeps it", "\ue72e", "generate random secure passwort", "do password"),
    ("Rest your eyes", "A break every 20 minutes or every hour", "\ue708", "health pause remind stretch", "settings extras"),
    ("Calm sounds", "On or off: the one you had last", "\ue767", "white brown noise sleep focus relax ambient rain waves", "do calm"),
    ("Take my setup to another PC", "A file for Windows and Linux", "\ue8c8", "export import backup move sync settings", "settings setups"),
    ("Shortcuts", "All keys: change them, or add your own", "\ue765", "keyboard hotkeys keys hotkey", "settings shortcuts"),
    ("The wheel", "Eight things around your mouse", "\ue739", "radial menu quick launch circle", "wheel"),
    ("Pick one", "Choose fairly from a list: lunch, chores, ideas, who goes first", "\ue8a9", "random choose decide raffle draw lottery shuffle picker coin flip", "pick"),
    ("Checksums", "MD5, SHA-1, SHA-256 and SHA-512 of a file, and check one you were given", "\ue9d5", "hash checksum verify md5 sha1 sha256 sha512 integrity download file", "checksums"),
    ("Split files", "Cut a big file into parts, and put the parts back together", "\ue8a9", "split join parts chunk cut big file piece send usb email", "split"),
    ("Units", "Convert length, weight, temperature, data, time, area, volume and speed", "\ue70f", "convert converter measurement length weight mass kg pounds temperature celsius fahrenheit kelvin data bytes time area volume speed km mph knots", "units"),
    ("Rename files", "Change many file names at once, with a preview and undo", "\ue8ac", "rename batch files folder prefix suffix replace number names", "rename"),
    ("Focus timer", "Focus sessions with breaks between them, and how many you did today", "\ue916", "pomodoro focus timer work break study deep concentrate countdown minutes", "focus"),
    ("Shred files", "Overwrite files with random bytes, then delete them", "\ue74d", "shred wipe erase destroy secure delete overwrite privacy remove", "shred"),
    ("Speed reader", "Read text one word at a time at your own pace", "\ue736", "rsvp reading speed words minute focus read book article", "reader"),
    ("Your time", "Which programs you used today, and how long", "\ue9f9", "screen time usage hours limit", "settings screentime"),
    ("Numbers in the corner", "On or off: processor, graphics card, heat", "\uec4a", "overlay fps monitor temperature hud game", "do overlay"),
    ("New routine", "When something happens, your PC does the rest", "\ue916", "automation automatic schedule trigger", "settings routines"),
    ("Next wallpaper", "Another picture from your wallpaper folder", "\ue8b9", "change background random picture", "do wallpaper"),
    ("Surprise colors", "A theme nobody picked, on everything", "\ue790", "random theme color shuffle", "do colors"),
    ("Use the copied theme code", "From a friend. It starts with Nebula:", "\ue8c8", "paste import share theme", "do code"),
    ("Dark or light", "Switches your programs", "\ue708", "dark mode light mode theme night", "do dark"),
    ("Night light", "Less blue light, or not", "\ue793", "night light blue warm evening eyes f.lux", "do night"),
    ("Wi-Fi code", "Your phone scans it and is online", "\ue8ea", "wifi qr code password share phone guest", "do wificode"),
    ("Do not disturb", "On or off: messages wait", "\ue7ed", "quiet silent notifications focus", "do quiet"),
    ("Keep awake", "On or off: no sleep and no screen off", "\uec32", "caffeine sleep screen", "do awake"),
    ("Desktop icons", "Hides them, or shows them again", "\ue7f9", "hide show desktop", "do icons"),
    ("Restart the bar", "When something looks wrong", "\ue72c", "reload taskbar fix broken yasb", "do bar"),
    ("Files", "Your folders", "\ue8b7", "explorer folder", "files"),
    ("Downloads", "What you downloaded", "\ue896", "folder files", "files downloads"),
    ("Notepad", "Text and notes", "\ue70b", "text editor markdown", "notepad"),
    ("Calculator", "Also converts, dates and hex", "\ue8ef", "math sum convert units days hex binary", "calculator"),
    ("Picture viewer", "Look, draw, crop, hide a part", "\ue8b9", "photos pictures image edit blur", "pictures"),
    ("Task manager", "What is running", "\ue9d9", "processes kill performance cpu", "tasks"),
    ("Theme maker", "Your colors, how see-through it is", "\ue790", "color theme transparent opacity", "theme"),
    ("Clean up", "Temporary files, crash reports, recycle bin", "\ue74d", "junk disk space free storage", "settings care"),
    ("Check the taskbar", "Is everything all right?", "\ue90f", "health repair fix update version", "settings care"),
    ("My setups", "Save how it is, or go back", "\ue74e", "backup restore profile", "settings setups"),
)


def _colors() -> tuple[str, str, str]:
    try:
        from nebula_apps.look import art, read_json

        found = read_json(art("icons.json"), {}).get("colors")
        if isinstance(found, list) and len(found) == 3:
            return found[0], found[1], found[2]
    except Exception:
        logging.debug("No theme colors for the search", exc_info=True)
    return DEFAULT


def picture(sign: str, colors: tuple[str, str, str]) -> str:
    a, b, c = colors
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{a}"/><stop offset=".5" stop-color="{b}"/><stop offset="1" stop-color="{c}"/></linearGradient></defs>'
        '<rect x="3" y="3" width="42" height="42" rx="11" fill="url(#g)"/>'
        f'<text x="24" y="35" font-family="Nebula UI" font-size="23" fill="#ffffff" text-anchor="middle">{sign}</text></svg>'
    )


def fits(query: list[str], title: str, more: str) -> int:
    """0 when it is not meant, more when it fits better. Every word has to be the start of a word in the title, or one
    of the other words. Those need four letters or all of it, so that they don't show up while you type something else."""
    here = title.lower().replace("-", " ").split()
    there = more.lower().replace("-", " ").split()
    score = 1
    for word in query:
        if any(w.startswith(word) for w in here):
            score += 3
        elif word not in there and (len(word) < 4 or not any(w.startswith(word) for w in there)):
            return 0
    return score + (4 if title.lower().startswith(" ".join(query)) else 0)


def start(what: str) -> None:
    exe = os.path.join(os.path.dirname(sys.executable), "nebula.exe")
    if os.path.exists(exe):
        subprocess.Popen([exe, *what.split(" ")])
    elif not what.startswith("do "):
        os.startfile("nebula:" + what)


class NebulaProvider(BaseProvider):
    name = "nebula"
    display_name = "NebulaMapper"
    input_placeholder = "Search NebulaMapper..."
    icon = picture("\ue734", DEFAULT)

    _pages: list[tuple[str, str, str, str, str]] | None = None

    def match(self, text: str) -> bool:
        return len(text.strip()) >= 2

    def _settings(self) -> list[tuple[str, str, str, str, str]]:
        """Every setting we have: title, hint, other words, page, sign."""
        if NebulaProvider._pages is None:
            found = []
            try:
                from nebula_apps import pages

                for page in pages.pages():
                    if page.key != "home":
                        found.append((page.title, "Settings", "", page.key, page.icon))
                    for row in page.rows:
                        # The search has the programs of Windows already, so links stay out
                        if row.kind not in ("head", "home", "note", "link"):
                            found.append((row.title, row.hint, row.words, page.title, page.icon))
            except Exception:
                logging.warning("Our settings are not in the search", exc_info=True)
            NebulaProvider._pages = found
        return NebulaProvider._pages

    def _reminder(self, text: str) -> list[ProviderResult]:
        from nebula_apps import extras
        from nebula_apps.look import when

        sign = picture("\ue823", _colors())
        found = extras.parse_reminder(text)
        if found:
            due, words, again = found
            return [ProviderResult(title=f"Remind me: {words}", description=when(due) + (f", then {extras.again_words(again)}" if again else ""), icon_char=sign, provider=self.name, action_data={"add": [due, words, again]})]
        first, _, rest = text.partition(" ")
        if first.lower() in ("spent", "earned") and rest.strip():
            from nebula_apps import money

            if got := money.understand(rest if first.lower() == "spent" else "+" + rest.strip().lstrip("+")):
                return [ProviderResult(title=f"{money.show(abs(got[0]))}   {got[1]}", description=f"{first.capitalize()}, {got[2]}. Enter puts it in Money", icon_char=picture("\ue94c", _colors()), provider=self.name, action_data={"do": f"do {first.lower()} {rest}"})]
        if first.lower() == "diary" and rest.strip():
            return [ProviderResult(title=rest.strip(), description="Enter writes it in your diary, with the time", icon_char=picture("\ue70b", _colors()), provider=self.name, action_data={"do": "do diary " + rest.strip()})]
        if first.lower() == "idea" and rest.strip():
            return [ProviderResult(title=rest.strip(), description="Enter starts a mind map with it", icon_char=picture("\uea80", _colors()), provider=self.name, action_data={"do": "ideas " + rest.strip()})]
        if first.lower() in ("event", "birthday") and rest.strip():
            from nebula_apps import birthdays, days

            if first.lower() == "event":
                title, day, clock = days.understand(rest)
                hint = f"{days.spoken(date.fromisoformat(day))}{', ' + clock if clock else ''}.  Enter puts it in your calendar"
            else:
                got = birthdays.understand(rest)
                title = birthdays.words(new := birthdays.make(*got), birthdays.next_day(new)) if got else ""
                hint = f"{days.spoken(birthdays.next_day(new))}.  Enter remembers it" if got else ""
            if title:
                return [ProviderResult(title=title, description=hint, icon_char=picture("\ue787" if first.lower() == "event" else "\ue77b", _colors()), provider=self.name, action_data={"do": f"do {first.lower()} {rest.strip()}"})]
        if first.lower() == "plan" and rest.strip():
            from nebula_apps import todos

            title, day, _star = todos.understand(rest)
            return [ProviderResult(title=title, description="Enter puts it on your plan" + (f", for {todos.day_words(day)[0]}" if day else ""), icon_char=picture("\ue8a9", _colors()), provider=self.name, action_data={"do": "do plan " + rest.strip()})]
        if first.lower() == "todo" and rest.strip():
            from nebula_apps import todos

            title, day, _star = todos.understand(rest)
            return [ProviderResult(title=title, description="Enter puts it on your to-do list" + (f", for {todos.day_words(day)[0]}" if day else "") + (f", {often.lower()}" if (often := todos.repeat_words(todos.repeat_of(rest)[1])) else ""), icon_char=picture("\ue9d5", _colors()), provider=self.name, action_data={"do": "do todo " + rest})]
        if text.split(" ")[0].lower() not in ("remind", "reminder", "reminders", "timer", "alarm"):
            return []
        results = [ProviderResult(title="Remind me", description="Type when and what, like: remind 10 min tea, or: remind every day at 17:30 call Sam", icon_char=sign, provider=self.name)]
        for one in extras.reminders()[:8]:
            words = str(one.get("text", ""))
            results.append(ProviderResult(title=words, description=when(one["when"]) + (f", {often}" if (often := extras.again_words(one.get("again", ""))) else "") + "   Enter deletes it", icon_char=sign, provider=self.name, action_data={"drop": [one["when"], words]}))
        return results

    def _routines(self, query: list[str], colors: tuple[str, str, str]) -> list[tuple[int, ProviderResult]]:
        """Your own routines, to start one by hand."""
        try:
            from nebula_apps import routines

            return [
                (score + 2, ProviderResult(title=one["name"], description="Routine:  " + ", ".join(routines.do_words(*d) for d in one["do"]), icon_char=picture("\ue916", colors), provider=self.name, action_data={"do": "do routine " + one["name"]}))
                for one in routines.every()
                if (score := fits(query, one["name"], "routine"))
            ]
        except Exception:
            logging.warning("Routines are not in the search", exc_info=True)
            return []

    def _texts(self, query: list[str], colors: tuple[str, str, str]) -> list[tuple[int, ProviderResult]]:
        """Your quick texts. The short word alone brings one to the top."""
        try:
            from nebula_apps import quick

            found = []
            for one in quick.read():
                exact = one["short"] and " ".join(query) == one["short"].lower()
                if score := 1000 if exact else fits(query, quick.title(one), one["short"]):
                    found.append((score + 2, ProviderResult(title=quick.title(one), description="Enter pastes:  " + " ".join(one["text"].split())[:90], icon_char=picture("\ue8d2", colors), provider=self.name, action_data={"do": f"do text {one['id']}"})))
            return found
        except Exception:
            logging.warning("The quick texts are not in the search", exc_info=True)
            return []

    def _recipes(self, query: list[str], colors: tuple[str, str, str]) -> list[tuple[int, ProviderResult]]:
        """By name. After "recipe" also by what is in them."""
        try:
            from nebula_apps import recipes

            rows = recipes.read()
            if len(query) > 1 and query[0] in ("recipe", "recipes", "cook"):
                return [(900 - i, self._recipe(one, colors)) for i, one in enumerate(recipes.look_for(" ".join(query[1:]), rows)[:5])]
            return [(score + 1, self._recipe(one, colors)) for one in rows if (score := fits(query, one["name"], "recipe"))]
        except Exception:
            logging.warning("The recipes are not in the search", exc_info=True)
            return []

    def _recipe(self, one: dict[str, Any], colors: tuple[str, str, str]) -> ProviderResult:
        return ProviderResult(title=one["name"], description="Recipe" + (f", {one['minutes']} minutes" if one["minutes"] else ""), icon_char=picture("\uec32", colors), provider=self.name, action_data={"do": f"recipes {one['id']}"})

    def get_results(self, text: str, **kwargs: Any) -> list[ProviderResult]:
        text = self.get_query_text(text)
        query = text.lower().split()
        if not query:
            return []
        try:
            results = self._reminder(text)
        except Exception:
            logging.warning("Reminders are not in the search", exc_info=True)
            results = []
        if results and results[0].action_data:
            return results
        colors = _colors()
        ranked = []
        for title, hint, sign, words, action in COMMANDS:
            if score := fits(query, title, words):
                ranked.append((score + 1, ProviderResult(title=title, description=hint, icon_char=picture(sign, colors), provider=self.name, action_data={"do": action})))
        ranked += [(score, result) for score, result in self._routines(query, colors)]
        ranked += self._texts(query, colors)
        ranked += self._recipes(query, colors)
        taken = {result.title.lower() for _, result in ranked}
        for title, hint, words, page, sign in self._settings():
            if title.lower() in taken:
                continue
            if score := fits(query, title, words):
                taken.add(title.lower())
                about = "Settings" if hint == "Settings" else f"Settings > {page}" + (f".  {hint}" if hint else "")
                action = {"do": "settings " + (page if hint == "Settings" else title)}
                ranked.append((score, ProviderResult(title=title, description=about, icon_char=picture(sign, colors), provider=self.name, action_data=action)))
        ranked.sort(key=lambda item: -item[0])
        return results + [result for _, result in ranked[:5]]

    def execute(self, result: ProviderResult) -> bool | None:
        data = result.action_data
        if "add" in data or "drop" in data:
            from nebula_apps import extras

            if "add" in data:
                extras.add_reminder(*data["add"])
                return True
            extras.drop_reminder(*data["drop"])
            return False
        if "do" in data:
            start(data["do"])
            return True
        return None
