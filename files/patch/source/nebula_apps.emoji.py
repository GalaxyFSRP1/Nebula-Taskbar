"""Faces, signs and arrows. Type what you look for, press Enter, and it is where you were writing."""

import logging
import unicodedata
from functools import lru_cache
from typing import Any

from PyQt6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QFont, QPainter
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import art, button, label, look, mark, paint_back, read_json, style, write_json

log = logging.getLogger("nebula")
RECENT = 32

GROUPS: dict[str, str] = {
    "Faces": "😀 😃 😄 😁 😆 😅 🤣 😂 🙂 🙃 😉 😊 😇 🥰 😍 🤩 😘 😗 😚 😙 😋 😛 😜 🤪 😝 🤑 🤗 🤭 🤫 🤔 🤐 🤨 😐 😑 😶 😏 😒 🙄 😬 🤥 😌 😔 😪 🤤 😴 😷 🤒 🤕 🤢 🤮 🤧 🥵 🥶 🥴 😵 🤯 🤠 🥳 😎 🤓 🧐 😕 😟 🙁 😮 😯 😲 😳 🥺 😦 😧 😨 😰 😥 😢 😭 😱 😖 😣 😞 😓 😩 😫 🥱 😤 😡 😠 🤬 😈 👿 💀 💩 🤡 👹 👺 👻 👽 👾 🤖 😺 😸 😹 😻 😼 😽 🙀 😿 😾",
    "People": "👋 🤚 ✋ 🖖 👌 🤏 ✌️ 🤞 🤟 🤘 🤙 👈 👉 👆 👇 ☝️ 👍 👎 ✊ 👊 🤛 🤜 👏 🙌 👐 🤲 🤝 🙏 ✍️ 💅 🤳 💪 🦾 🧠 👀 👁️ 👅 👄 👶 🧒 👦 👧 🧑 👨 👩 🧓 👴 👵 🙍 🙎 🙅 🙆 💁 🙋 🙇 🤦 🤷 👮 💂 👷 🤴 👸 🎅 🤶 🦸 🦹 🧙 🧚 🧛 🧜 🧝 🧞 🧟 💆 💇 🚶 🧍 🏃 💃 🕺 👯 🧘 👫 👪 👤 👥 👣",
    "Hearts": "❤️ 🧡 💛 💚 💙 💜 🖤 🤍 🤎 💔 ❣️ 💕 💞 💓 💗 💖 💘 💝 💟 💋 💌 💯 💢 💥 💫 💦 💨 💬 💭 💤 ✨ ⭐ 🌟 🔥 🎉 🎊 🎁 🎀 🏆 🥇 🥈 🥉",
    "Nature": "🐶 🐱 🐭 🐹 🐰 🦊 🐻 🐼 🐨 🐯 🦁 🐮 🐷 🐸 🐵 🙈 🙉 🙊 🐔 🐧 🐦 🐤 🦆 🦅 🦉 🦇 🐺 🐗 🐴 🦄 🐝 🐛 🦋 🐌 🐞 🐜 🦟 🕷️ 🦂 🐢 🐍 🦎 🦖 🦕 🐙 🦑 🦐 🦞 🦀 🐡 🐠 🐟 🐬 🐳 🐋 🦈 🐊 🐅 🐆 🦓 🦍 🐘 🦛 🦏 🐪 🦒 🦘 🐃 🐎 🐖 🐏 🐑 🦙 🐐 🦌 🐕 🐈 🐓 🦃 🦚 🦜 🦢 🐇 🦝 🦥 🦔 🐾 🌵 🎄 🌲 🌳 🌴 🌱 🌿 🍀 🍁 🍂 🍃 🍄 💐 🌷 🌹 🥀 🌺 🌸 🌼 🌻 🌞 🌝 🌛 🌚 🌕 🌙 🌎 🌍 🌏 🪐 ☄️ ⚡ 🌪️ 🌈 ☀️ ⛅ ☁️ 🌧️ ⛈️ ❄️ ☃️ ⛄ 💧 ☔ 🌊",
    "Food": "🍏 🍎 🍐 🍊 🍋 🍌 🍉 🍇 🍓 🍈 🍒 🍑 🥭 🍍 🥥 🥝 🍅 🍆 🥑 🥦 🥬 🥒 🌶️ 🌽 🥕 🧄 🧅 🥔 🍠 🥐 🥯 🍞 🥖 🥨 🧀 🥚 🍳 🥞 🧇 🥓 🥩 🍗 🍖 🌭 🍔 🍟 🍕 🥪 🌮 🌯 🥗 🍝 🍜 🍲 🍛 🍣 🍱 🥟 🍤 🍙 🍚 🍘 🍥 🍢 🍡 🍧 🍨 🍦 🥧 🧁 🍰 🎂 🍮 🍭 🍬 🍫 🍿 🍩 🍪 🌰 🥜 🍯 🥛 🍼 ☕ 🍵 🧃 🥤 🍶 🍺 🍻 🥂 🍷 🥃 🍸 🍹 🧉 🍾 🧊",
    "Play": "🎮 🕹️ 🎲 🧩 ♟️ 🎯 🎳 🎰 ⚽ 🏀 🏈 ⚾ 🥎 🎾 🏐 🏉 🥏 🎱 🏓 🏸 🏒 🏑 🥍 🏏 ⛳ 🏹 🎣 🤿 🥊 🥋 🛹 🛼 🛷 ⛸️ 🎿 ⛷️ 🏂 🏋️ 🤸 🏌️ 🏇 🏄 🏊 🚣 🧗 🚴 🎪 🎭 🎨 🎬 🎤 🎧 🎼 🎹 🥁 🎷 🎺 🎸 🪕 🎻 🎟️ 🎫",
    "Travel": "🚗 🚕 🚙 🚌 🏎️ 🚓 🚑 🚒 🚚 🚛 🚜 🛴 🚲 🛵 🏍️ 🚨 🚆 🚇 🚄 🚅 🚂 ✈️ 🛫 🛬 🚀 🛰️ 🛸 🚁 ⛵ 🚤 🛳️ 🚢 ⚓ ⛽ 🚧 🚦 🗺️ 🗿 🗽 🗼 🏰 🏟️ 🎡 🎢 🎠 ⛲ 🏖️ 🏝️ 🌋 ⛰️ 🏔️ 🏕️ ⛺ 🏠 🏡 🏢 🏭 🏥 🏦 🏨 🏪 🏫 ⛪ 🌃 🌆 🌇 🌉 🌌 🎆 🎇",
    "Things": "⌚ 📱 💻 ⌨️ 🖥️ 🖨️ 🖱️ 💾 💿 📷 📸 🎥 📞 📺 📻 ⏰ ⌛ ⏳ 🔋 🔌 💡 🔦 🕯️ 🗑️ 💸 💵 💶 💷 💰 💳 💎 ⚖️ 🧰 🔧 🔨 ⚒️ 🛠️ 🔩 ⚙️ 🧱 🧲 🔫 💣 🔪 🗡️ ⚔️ 🛡️ 🔮 🧿 🔭 🔬 💊 💉 🧬 🦠 🧪 🌡️ 🧹 🧺 🧻 🚿 🛁 🧼 🔑 🗝️ 🚪 🛋️ 🛏️ 🧸 🖼️ 🛒 🎈 ✉️ 📩 📦 📜 📄 📊 📈 📉 📅 📋 📁 📂 📰 📚 📖 🔖 🔗 📎 📐 📏 📌 📍 ✂️ 🖊️ ✏️ 🔍 🔒 🔓 👑 🎩 🧢 👓 🕶️ 👕 👖 👗 👟 🎒 💼 💍",
    "Marks": "✅ ☑️ ✔️ ❌ ❎ ➕ ➖ ➗ ✖️ ♾️ ❓ ❔ ❗ ❕ ‼️ ⁉️ ⚠️ 🚫 ⛔ 🛑 🔞 ♻️ 🔴 🟠 🟡 🟢 🔵 🟣 ⚫ ⚪ 🟤 🔺 🔻 🔸 🔹 🔶 🔷 🔳 🔲 🟥 🟧 🟨 🟩 🟦 🟪 ⬛ ⬜ 🔈 🔇 🔊 🔔 🔕 📣 ▶️ ⏸️ ⏹️ ⏺️ ⏭️ ⏮️ 🔀 🔁 🔄 🔙 🔜 🆗 🆕 🆒 🆓 🏁 🚩 🏳️ 🏴 ☮️ ☯️ ♈ ♉ ♊ ♋ ♌ ♍ ♎ ♏ ♐ ♑ ♒ ♓",
    "Signs": "← → ↑ ↓ ↔ ↕ ↖ ↗ ↘ ↙ ⇐ ⇒ ⇑ ⇓ ⇔ ↩ ↪ ↺ ↻ ➜ • · … – — ― ‹ › « » „ “ ” ‘ ’ ¡ ¿ § ¶ † ‡ © ® ™ ° № € £ ¥ ¢ ₹ ₽ ₩ ₿ ± × ÷ ≠ ≈ ≤ ≥ ∞ √ ∑ ∏ ∫ ∂ ∆ µ π Ω α β γ δ ε θ λ σ φ ω ¼ ½ ¾ ⅓ ⅔ ⅛ ¹ ² ³ ⁴ ⁿ ₀ ₁ ₂ ₃ ∈ ∉ ⊂ ∪ ∩ ∧ ∨ ¬ ∀ ∃ ∅ ■ □ ▪ ▫ ▲ △ ▼ ▽ ◆ ◇ ○ ● ◎ ★ ☆ ♠ ♣ ♥ ♦ ♪ ♫ ♀ ♂ ✓ ✗ ⌘ ⌥ ⇧ ⏎ ⌫ ä ö ü ß é è ê à â ç ñ å ø æ œ",
}
# Words people type that are not in the official names
WORDS = {
    "😂🤣😆😅😹": "lol haha laugh funny", "😀😃😄🙂😊": "happy smile", "😢😭😿😔🥺": "sad cry", "😡😠🤬😤": "angry mad", "❤️🧡💛💚💙💜🖤🤍🤎💕💖💗🥰😍😘": "love heart", "👍👌✅✔️☑️🆗": "yes ok good like done",
    "👎❌🚫⛔✗✖️": "no bad wrong stop dislike", "🔥💯✨🤩😎": "cool lit great awesome", "🎉🎊🥳🎂🎁🎈": "party birthday congrats celebrate", "🤔🧐🤨": "think hmm", "🤷": "dunno shrug whatever", "🤦": "facepalm fail",
    "🙏": "thanks please pray thank you", "👋": "hi hello bye wave", "💀☠️": "dead skull", "😴💤🥱": "sleep tired zzz", "😱😨😰": "scared fear", "🎮🕹️👾": "game gaming", "🌌🪐🚀🛸👽🌟⭐🌙☄️🛰️": "space nebula galaxy",
    "💩": "poop shit", "🤯": "mind blown wow", "👀": "look see eyes", "💪": "strong muscle", "🍺🍻🍷🥂🍸🍹": "drink alcohol cheers", "☕🍵": "coffee tea", "⚠️": "warning careful", "💰💵💶💸💳": "money cash", "€": "euro", "←→↑↓": "arrow",
    "💻🖥️⌨️🖱️": "pc computer", "•": "dot bullet point", "½¼¾⅓⅔": "fraction", "😘💋": "kiss", "🤮🤢": "sick puke", "🤡": "clown", "🐐": "goat best", "💔": "broken breakup",
}  # fmt: skip


@lru_cache(maxsize=1)
def words() -> dict[str, str]:
    """Everything that finds a sign."""
    found = {}
    for group, text in GROUPS.items():
        for sign in text.split():
            found[sign] = (unicodedata.name(sign[0], "") + " " + group).lower()
    for signs, more in WORDS.items():
        for sign in found:
            if sign[0] in signs:
                found[sign] += " " + more
    return found


def find(text: str) -> list[str]:
    asked = text.lower().split()
    if not asked:
        return []
    best, good, rest = [], [], []
    for sign, about in words().items():
        if all(w in about for w in asked):
            (best if asked[0] in about.split() else good if any(p.startswith(asked[0]) for p in about.split()) else rest).append(sign)
    return best + good + rest


def recent() -> list[str]:
    known = words()
    return [s for s in read_json(art("emoji.json"), []) if isinstance(s, str) and s in known][:RECENT]


def used(sign: str) -> None:
    write_json(art("emoji.json"), [sign, *(s for s in recent() if s != sign)][:RECENT])


class Grid(QWidget):
    CELL = 42

    def __init__(self, panel: "Panel"):
        super().__init__()
        self.panel = panel
        self.setMouseTracking(True)
        self.signs: list[str] = []
        self.at = 0

    def across(self) -> int:
        return max(1, self.width() // self.CELL)

    def fill(self, signs: list[str]) -> None:
        self.signs, self.at = signs, 0
        self._high()

    def _high(self) -> None:
        self.setFixedHeight(max(self.CELL, -(-len(self.signs) // self.across()) * self.CELL))
        self.update()

    def resizeEvent(self, a0: Any) -> None:
        super().resizeEvent(a0)
        if a0.oldSize().width() != a0.size().width():
            self._high()

    def room(self, number: int) -> QRect:
        row, column = divmod(number, self.across())
        return QRect(column * self.CELL, row * self.CELL, self.CELL, self.CELL)

    def _under(self, spot: QPoint) -> int:
        column, row = spot.x() // self.CELL, spot.y() // self.CELL
        number = row * self.across() + column
        return number if 0 <= column < self.across() and 0 <= number < len(self.signs) else -1

    def mouseMoveEvent(self, a0: Any) -> None:
        if (number := self._under(a0.position().toPoint())) >= 0 and number != self.at:
            self.at = number
            self.panel.tell()
            self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        number = self._under(a0.position().toPoint())
        if number >= 0:
            self.at = number
            self.panel.pick(stay=a0.button() == Qt.MouseButton.RightButton or bool(a0.modifiers() & Qt.KeyboardModifier.ShiftModifier))

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        letters = QFont()
        letters.setFamilies(["Segoe UI Emoji", "Noto Color Emoji", "Twemoji", "Nebula UI", "Segoe UI Symbol", "DejaVu Sans"])
        letters.setPixelSize(23)
        paint.setFont(letters)
        paint.setPen(QColor("#ffffff"))
        part = a0.rect()
        first = max(0, part.top() // self.CELL * self.across())
        for number in range(first, min(len(self.signs), (part.bottom() // self.CELL + 1) * self.across())):
            room = self.room(number)
            if number == self.at:
                shade = QColor(look.colors[1])
                shade.setAlpha(120)
                paint.save()
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(shade)
                paint.drawRoundedRect(QRectF(room).adjusted(2, 2, -2, -2), 9, 9)
                paint.restore()
            paint.drawText(room, Qt.AlignmentFlag.AlignCenter, self.signs[number])


class Panel(QWidget):
    """Next to the mouse. Gone again when you pick one or click elsewhere."""

    now: "Panel | None" = None

    def __init__(self) -> None:
        self.back = win.active_window()
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        Panel.now = self
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Emoji and signs")
        self.setStyleSheet(style())
        self.setFixedSize(474, 480)
        self.picked = ""
        whole = QVBoxLayout(self)
        whole.setContentsMargins(14, 12, 14, 12)
        whole.setSpacing(8)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find: heart, laugh, arrow, euro...")
        self.find.textChanged.connect(lambda _: self.fill())
        self.find.installEventFilter(self)
        whole.addWidget(self.find)
        self.tabs: dict[str, Any] = {}
        names = ["Recent", *GROUPS]
        for half in (names[:6], names[6:]):
            line = QHBoxLayout()
            line.setSpacing(3)
            for name in half:
                self.tabs[name] = button(name, lambda name=name: self.show_group(name), "nav")
                self.tabs[name].setFocusPolicy(Qt.FocusPolicy.NoFocus)
                line.addWidget(self.tabs[name])
            line.addStretch(1)
            whole.addLayout(line)
        self.grid = Grid(self)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setWidget(self.grid)
        whole.addWidget(self.area, 1)
        self.foot = label("", "dim")
        whole.addWidget(self.foot)
        self.group = "Recent" if recent() else "Faces"
        self.show_group(self.group)
        spot = QCursor.pos()
        screen = QApplication.screenAt(spot) or QApplication.primaryScreen()
        room = screen.availableGeometry().adjusted(12, 12, -12, -12) if screen else QRect(0, 0, 1900, 1000)
        self.move(max(room.left(), min(spot.x() - self.width() // 2, room.right() - self.width())), max(room.top(), min(spot.y() - 60, room.bottom() - self.height())))

    def come(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        win.to_front(int(self.winId()))
        self.find.setFocus()

    def show_group(self, name: str) -> None:
        self.group = name
        self.find.clear()
        self.fill()

    def fill(self) -> None:
        text = self.find.text().strip()
        for name, part in self.tabs.items():
            mark(part, not text and name == self.group)
        self.grid.fill(find(text) if text else recent() if self.group == "Recent" else GROUPS[self.group].split())
        if bar := self.area.verticalScrollBar():
            bar.setValue(0)
        self.tell()

    def tell(self) -> None:
        if 0 <= self.grid.at < len(self.grid.signs):
            sign = self.grid.signs[self.grid.at]
            self.foot.setText(f"{unicodedata.name(sign[0], '').capitalize()[:34]}   Enter pastes, with Shift you can pick more")
        else:
            self.foot.setText("Nothing like that. Try another word." if self.find.text() else "What you use comes here.")

    def pick(self, stay: bool = False) -> None:
        if not 0 <= self.grid.at < len(self.grid.signs):
            return
        sign = self.grid.signs[self.grid.at]
        used(sign)
        self.picked += sign
        if board := QApplication.clipboard():
            board.setText(self.picked)
        if stay:
            self.foot.setText(f"{self.picked[-24:]}   Pick more, Enter ends")
            return
        back = self.back
        self.close()
        if back:
            from nebula_apps.clips import _paste

            QTimer.singleShot(60, lambda: _paste(back))

    def eventFilter(self, a0: Any, a1: Any) -> bool:
        if a0 is self.find and a1.type() == QEvent.Type.KeyPress:
            across = self.grid.across()
            steps = {Qt.Key.Key_Down: across, Qt.Key.Key_Up: -across, Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1, Qt.Key.Key_PageDown: across * 5, Qt.Key.Key_PageUp: -across * 5}
            if a1.key() in steps and self.grid.signs:
                self.grid.at = max(0, min(len(self.grid.signs) - 1, self.grid.at + steps[a1.key()]))
                room = self.grid.room(self.grid.at)
                self.area.ensureVisible(room.center().x(), room.bottom(), 0, 8)
                self.area.ensureVisible(room.center().x(), room.top(), 0, 8)
                self.grid.update()
                self.tell()
                return True
            if a1.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.pick(stay=bool(a1.modifiers() & Qt.KeyboardModifier.ShiftModifier))
                return True
            if a1.key() == Qt.Key.Key_Tab:
                names = list(self.tabs)
                self.show_group(names[(names.index(self.group) + 1) % len(names)])
                return True
        return super().eventFilter(a0, a1)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Escape:
            self.close()

    def changeEvent(self, a0: Any) -> None:
        super().changeEvent(a0)
        if a0.type() == QEvent.Type.ActivationChange and self.isVisible() and not self.isActiveWindow():
            QTimer.singleShot(0, self._gone)

    def _gone(self) -> None:
        try:
            if not self.isActiveWindow():
                self.close()
        except RuntimeError:
            pass

    def closeEvent(self, a0: Any) -> None:
        if Panel.now is self:
            Panel.now = None
        super().closeEvent(a0)

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, max(0.86, look.popups), 12, "panel-tall.png")


def toggle() -> None:
    if Panel.now:
        Panel.now.close()
    else:
        Panel().come()
