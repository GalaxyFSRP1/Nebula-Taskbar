"""Everything we have, in one window."""

from typing import Any

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtWidgets import QFrame, QGridLayout, QLabel, QLineEdit, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from nebula_apps.look import NebulaWindow, app_badge, label

GROUPS: tuple[tuple[str, tuple[tuple[str, str, str, str], ...]], ...] = (
    ("Every day", (
        ("files", "Files", "Folders, tabs, a command line", "\ue8b7"), ("notepad", "Notepad", "Text and Markdown", "\ue70b"), ("notes", "Notes", "Stick them on the screen", "\ue718"),
        ("calendar", "Calendar", "Your events, with a reminder", "\ue787"), ("birthdays", "Birthdays", "Told in time for a gift", "\ue77b"), ("contacts", "Contacts", "Names, numbers, .vcf and .csv files", "\ue8d4"), ("clock", "Clock", "Timers, alarms, other cities", "\ue823"), ("calculator", "Calculator", "Also converts and does dates", "\ue8ef"),
        ("phone", "Phone", "Files to it and from it", "\ue8ea"), ("terminal", "Terminal", "Commands, with tabs", "\ue756"), ("habits", "Habits", "Every day, and your best run", "\ue73e"), ("todo", "To-do", "What you still have to do", "\ue9d5"), ("plans", "Plans", "Boards with cards to move", "\ue8a9"), ("diary", "Diary", "A page for every day", "\ue70b"), ("ideas", "Ideas", "Mind maps from the keyboard", "\uea80"), ("recipes", "Recipes", "Step by step, for everyone", "\uec32"), ("learn", "Learn", "Cards that come back in time", "\ue7c3"), ("money", "Money", "Spending, bills and goals", "\ue94c"), ("work", "Work", "A clock, and invoices as PDF", "\ue823"), ("prices", "Prices", "Coins and currencies", "\ue9d2"), ("weather", "Weather", "Hours, ten days, sun and air", "\ue706"), ("news", "News", "From the websites you pick", "\ue8a5"), ("games", "Games", "Sixteen, with your best scores", "\ue7fc"), ("settings", "Settings", "The bar and the whole PC", "\ue713"),
    )),
    ("Links and things", (
        ("links", "Links", "Bookmarks, folders and reading list", "\ue71d"), ("stash", "Stash", "Where things are, receipts and warranties", "\ue74e"),
    )),
    ("Pictures and sound", (
        ("walls", "Wallpaper maker", "Pictures in your colors", "\ue91b"), ("convert", "Change pictures", "Many at once, or as a PDF", "\ue895"), ("paint", "Paint", "Draw and change pictures", "\ue790"), ("pictures", "Picture viewer", "Look, crop, hide a part", "\ue8b9"), ("music", "Music and films", "Plays your folders", "\ue767"),
        ("beats", "Beats", "Make your own music", "\uec4f"), ("sounds", "Calm sounds", "Rain, a campfire, or your mix", "\ue767"), ("recorder", "Voice recorder", "The microphone, saved", "\ue720"), ("shot", "Screenshot", "A part, a window, everything", "\ue722"), ("shot gif", "Record a GIF", "Of a part of the screen", "\ue714"),
        ("gallery", "Screenshots", "All you took, in one place", "\ue8b9"),
        ("fonts", "Fonts", "Your words in every font", "\ue8d2"), ("theme", "Theme maker", "Colors for everything", "\ue793"),
        ("colors", "Colors", "Mix, pick and match them", "\ue790"), ("shot again", "The same part again", "Like your last screenshot", "\ue72c"), ("shot wait 5", "Screenshot in 5 seconds", "Time to open a menu", "\ue823"),
    )),
    ("Tools", (
        ("tasks", "Task manager", "What is running", "\ue9d9"), ("backup", "Backup", "Copies on another drive", "\ue74e"), ("pdf", "PDF", "Join, split and turn pages", "\uf16a"), ("tidy", "Tidy", "A full folder becomes neat", "\uec05"), ("connection", "Connection", "Why the internet is slow or gone", "\ue839"), ("speed", "Speed test", "How fast your internet is", "\ue774"), ("space", "What fills the drive", "Folders as blocks", "\ue9d2"), ("runbox", "Run", "A program, folder or website", "\ue768"),
        ("clips", "Clipboard", "What you copied before", "\ue8c8"), ("quick", "Quick texts", "What you write again and again", "\ue8d2"), ("emoji", "Emoji and signs", "Find one and paste it", "\ue734"), ("texts", "Change copied text", "Capitals, sort, tidy", "\ue8ab"),
        ("compare", "Compare", "Two texts, what is different", "\ue8c8"), ("passwords", "Passwords", "Makes strong ones, saves none", "\ue72e"), ("do read", "Read aloud", "The text you copied", "\ue767"), ("twins", "Duplicate files", "The same thing twice", "\ue8c8"), ("do mouse", "Find my mouse", "Rings run to it", "\ue962"), ("layouts", "Window layouts", "All windows next to each other", "\ue8a9"), ("do standby", "Standby screen", "A big clock on every screen", "\ue708"), ("do mic", "Microphone", "Off or on for everything", "\ue720"),
        ("shelf", "Shelf", "Files on their way", "\ue838"), ("ruler", "Ruler", "Measures in pixels", "\ue70f"), ("zoom", "Zoom in", "Makes the screen bigger", "\ue8a3"),
        ("draw", "Draw on the screen", "Circle something", "\ue70e"), ("qr", "QR code", "Of the link you copied", "\ue8ea"), ("wheel", "The wheel", "Eight things at the mouse", "\ue739"),
        ("pick", "Pick one", "Choose fairly from a list", "\ue8a9"), ("checksums", "Checksums", "MD5 and SHA of a file, and check one", "\ue9d5"), ("split", "Split files", "Big files into parts, and back", "\ue8a9"), ("units", "Units", "Length, weight, temperature and more", "\ue70f"), ("rename", "Rename files", "Many names at once, with preview and undo", "\ue8ac"),
        ("focus", "Focus timer", "Focus sessions with breaks, and today's count", "\ue916"), ("shred", "Shred files", "Overwrite files before deleting them", "\ue74d"), ("reader", "Speed reader", "One word at a time, at your pace", "\ue736"),
        ("regex", "Regex lab", "Test patterns, see every match, replace with groups", "\ue7bc"), ("data", "Data lab", "JSON, CSV, Base64, links and tokens", "\ue943"),
        ("markdown", "Markdown lab", "Write Markdown, see the page, copy HTML", "\ue8a5"), ("typing", "Typing test", "Words per minute and accuracy, with best scores", "\ue765"),
        ("cron", "Cron lab", "Read cron schedules and see the next runs", "\ue823"), ("subnet", "Subnet lab", "IPv4 networks, hosts and smaller subnets", "\ue774"),
        ("readability", "Readability lab", "Counts, reading time and readability scores", "\ue8c8"), ("contrast", "Contrast lab", "WCAG contrast checks for text and background colors", "\ue790"),
        ("morse", "Morse lab", "Text to Morse code and back, with timing", "\ue8d2"), ("cipher", "Cipher lab", "Caesar, ROT13, Atbash and Vigenere ciphers", "\ue72e"),
        ("pods", "Pods", "AirPods battery and listening modes through librepods", "\ue7f6"),
        ("number", "Number lab", "Bases, 32-bit bits and character codes", "\ue8ef"),
        ("palette", "Palette lab", "Harmonies, tints, shades and CSS from one color", "\ue790"),
        ("datelab", "Date lab", "Differences, date maths, weekdays and timestamps", "\ue787"),
        ("gradient", "Gradient lab", "Multi-stop gradients, presets and CSS", "\ue8b9"),
        ("lorem", "Lorem lab", "Placeholder text, lists and UUIDs", "\ue8e9"),
        ("chance", "Chance lab", "Dice, coins, numbers, picks and shuffles", "\ue8ef"),
        ("samplelab", "Sample lab", "Fake people, companies, products and places", "\ue8a5"),
        ("visionlab", "Vision lab", "See colors with color blindness and readable text", "\ue7b3"),
        ("tablelab", "Table lab", "Open CSV and TSV, sort, filter and sum columns", "\ue80a"),
        ("chartlab", "Chart lab", "Bar, line and pie charts from pasted rows", "\ue9d2"),
    )),
)  # fmt: skip


class Tile(QFrame):
    def __init__(self, what: str, name: str, hint: str, sign: str, open_: Any):
        super().__init__()
        self.setObjectName("tile")
        self.what, self.open_ = what, open_
        self.words = f"{name} {hint} {what}".lower()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(name)
        inside = QGridLayout(self)
        inside.setContentsMargins(13, 11, 12, 11)
        inside.setHorizontalSpacing(12)
        inside.setVerticalSpacing(0)
        sign_ = QLabel()
        sign_.setPixmap(app_badge(sign, 114).pixmap(QSize(38, 38)))
        inside.addWidget(sign_, 0, 0, 2, 1)
        inside.addWidget(label(name, "title"), 0, 1)
        inside.addWidget(label(hint, "dim"), 1, 1)
        inside.setColumnStretch(1, 1)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)  # all as wide as each other

    def mouseReleaseEvent(self, a0: Any) -> None:
        self.open_(self.what)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() in (Qt.Key.Key_Return, Qt.Key.Key_Space):
            self.open_(self.what)
        else:
            super().keyPressEvent(a0)


class Apps(NebulaWindow):
    app_name, app_code = "Apps", "\ue71d"

    def __init__(self, _: str = ""):
        super().__init__("All our apps", (900, 720), (620, 420))
        room = QVBoxLayout()
        room.setContentsMargins(16, 4, 8, 12)
        room.setSpacing(8)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find one, and press Enter")
        self.find.textChanged.connect(self._show)
        self.find.returnPressed.connect(self._first)
        room.addWidget(self.find)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 8, 0)
        self.list.setSpacing(6)
        self.groups = []
        self.columns = max(1, min(4, (self.width() - 40) // 262))
        for title, apps in GROUPS:
            head = label(title, "h2")
            head.setContentsMargins(4, 10, 0, 2)
            grid = QGridLayout()
            grid.setSpacing(8)
            tiles = [Tile(*app, self._open) for app in apps]
            self.list.addWidget(head)
            self.list.addLayout(grid)
            self.groups.append((head, grid, tiles))
        self.list.addStretch(1)
        area.setWidget(holder)
        room.addWidget(area, 1)
        self.body.addLayout(room, 1)
        self._show()
        QTimer.singleShot(0, self.find.setFocus)

    def _show(self) -> None:
        words = self.find.text().lower().split()
        for head, grid, tiles in self.groups:
            fits = [t for t in tiles if all(w in t.words for w in words)]
            for tile in tiles:
                grid.removeWidget(tile)
                tile.setVisible(tile in fits)
            for index, tile in enumerate(fits):
                grid.addWidget(tile, index // self.columns, index % self.columns)
            for column in range(4):
                grid.setColumnStretch(column, int(column < self.columns))
                grid.setColumnMinimumWidth(column, 1 if column < self.columns else 0)
            head.setVisible(bool(fits))

    def resizeEvent(self, a0: Any) -> None:
        super().resizeEvent(a0)
        fits = max(1, min(4, (self.width() - 40) // 262))
        if hasattr(self, "groups") and fits != self.columns:
            self.columns = fits
            self._show()

    def _first(self) -> None:
        if tile := next((t for _, _, tiles in self.groups for t in tiles if not t.isHidden()), None):
            self._open(tile.what)

    def _open(self, what: str) -> None:
        from nebula_apps.hub import open_app

        open_app(what)
