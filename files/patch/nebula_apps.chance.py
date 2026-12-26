"""Chance lab: dice, coins, random numbers, fair picks, shuffles and colors."""

import random
from typing import Any

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QPlainTextEdit, QSpinBox, QStackedWidget, QVBoxLayout, QWidget

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "chance.json"
KINDS = ("Dice", "Coins", "Random number", "Pick one", "Shuffle lines", "Random color")
DICE = (4, 6, 8, 10, 12, 20, 100)
MONO = "QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; }"


def _picker(rng: random.Random | random.SystemRandom | None = None) -> random.Random | random.SystemRandom:
    return rng if rng is not None else random.SystemRandom()


def parse_sides(value: Any) -> int:
    """Reads 6, '6' or 'd6' and checks the die has between 2 and 1000 sides."""
    if isinstance(value, bool):
        raise ValueError("Choose a die like d6, d20 or d100.")
    text = str(value).strip().lower()
    if text.startswith("d"):
        text = text[1:]
    try:
        sides = int(text)
    except (TypeError, ValueError):
        raise ValueError("Choose a die like d6, d20 or d100.") from None
    if sides < 2 or sides > 1000:
        raise ValueError("A die needs between 2 and 1000 sides.")
    return sides


def parse_count(value: Any, what: str = "dice", most: int = 100) -> int:
    if isinstance(value, bool):
        raise ValueError(f"Use between 1 and {most} {what}.")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"Use between 1 and {most} {what}.") from None
    if number < 1 or number > most:
        raise ValueError(f"Use between 1 and {most} {what}.")
    return number


def parse_modifier(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("Use a modifier between -1000 and 1000.")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError("Use a modifier between -1000 and 1000.") from None
    if number < -1000 or number > 1000:
        raise ValueError("Use a modifier between -1000 and 1000.")
    return number


def roll_dice(sides: Any = 6, count: Any = 1, modifier: Any = 0, rng: Any = None) -> dict[str, Any]:
    """Rolls count dice of the chosen sides and adds the modifier to the total."""
    face_count = parse_sides(sides)
    die_count = parse_count(count, "dice", 100)
    bonus = parse_modifier(modifier)
    picker = _picker(rng)
    rolls = [int(picker.randint(1, face_count)) for _ in range(die_count)]
    return {"sides": face_count, "rolls": rolls, "modifier": bonus, "total": sum(rolls) + bonus}


def flip_coins(count: Any = 1, rng: Any = None) -> list[str]:
    """Flips count coins and returns Heads or Tails for each one."""
    total = parse_count(count, "coins", 100)
    picker = _picker(rng)
    return ["Heads" if picker.randrange(2) == 0 else "Tails" for _ in range(total)]


def random_number(low: Any, high: Any, rng: Any = None) -> int:
    """A whole number between low and high, both included."""
    if isinstance(low, bool) or isinstance(high, bool):
        raise ValueError("Type whole numbers for the range.")
    try:
        first, last = int(low), int(high)
    except (TypeError, ValueError):
        raise ValueError("Type whole numbers for the range.") from None
    if first > last:
        raise ValueError("The first number must not be bigger than the last one.")
    if last - first > 1_000_000_000:
        raise ValueError("Use a range of at most 1,000,000,000.")
    return int(_picker(rng).randint(first, last))


def parse_options(text: str) -> list[str]:
    """One choice on each line, empty lines left out."""
    return [line.strip() for line in str(text or "").splitlines() if line.strip()]


def pick_option(options: Any, rng: Any = None) -> str:
    """Picks one option fairly from a string or list of options."""
    choices = parse_options(options) if isinstance(options, str) else [str(item).strip() for item in options if str(item).strip()]
    if not choices:
        raise ValueError("Add at least one choice, one on each line.")
    return choices[_picker(rng).randrange(len(choices))]


def shuffle_lines(text: str, rng: Any = None) -> list[str]:
    """Returns the lines in a random order, without changing or dropping any."""
    lines = parse_options(text)
    if len(lines) < 2:
        raise ValueError("Add at least two lines to shuffle.")
    picker = _picker(rng)
    for index in range(len(lines) - 1, 0, -1):
        swap = picker.randrange(index + 1)
        lines[index], lines[swap] = lines[swap], lines[index]
    return lines


def random_color(rng: Any = None) -> str:
    """A random #rrggbb color."""
    return f"#{_picker(rng).randrange(0x1000000):06x}"


def color_parts(color: str) -> tuple[int, int, int]:
    value = color.strip().lstrip("#")
    if len(value) != 6:
        raise ValueError("A color is six hex digits, like #2eb4ff.")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def color_text(color: str) -> str:
    red, green, blue = color_parts(color)
    return f"{color}  rgb({red}, {green}, {blue})"


class ChanceLab(NebulaWindow):
    app_name, app_code = "Chance lab", "\ue8ef"

    def __init__(self, _: str = ""):
        super().__init__("Chance lab", (900, 720), (680, 540))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.quiet = True
        self.result = ""
        history = saved.get("history")
        self.history: list[str] = [str(item) for item in history if isinstance(item, str) and item.strip()][:40] if isinstance(history, list) else []
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Chance lab", "h2"))
        top.addWidget(label("Dice, coins, numbers, picks and shuffles - fair and offline", "dim"))
        room.addLayout(top)

        kind_row = QHBoxLayout()
        kind_row.setSpacing(8)
        kind_row.addWidget(label("What to do", "dim"))
        self.kind_box = Combo()
        self.kind_box.setAccessibleName("What kind of roll")
        for name in KINDS:
            self.kind_box.addItem(name)
        self.kind_box.setMinimumWidth(170)
        kind_row.addWidget(self.kind_box)
        kind_row.addStretch(1)
        room.addLayout(kind_row)

        self.stack = QStackedWidget()
        self.stack.setMinimumHeight(112)

        dice_page = QWidget()
        dice_row = QHBoxLayout(dice_page)
        dice_row.setContentsMargins(0, 0, 0, 0)
        dice_row.setSpacing(8)
        dice_row.addWidget(label("Die", "dim"))
        self.sides = Combo()
        self.sides.setAccessibleName("Number of sides on the die")
        for sides in DICE:
            self.sides.addItem(f"d{sides}")
        dice_row.addWidget(self.sides)
        dice_row.addWidget(label("How many", "dim"))
        self.dice_count = QSpinBox()
        self.dice_count.setAccessibleName("How many dice")
        self.dice_count.setRange(1, 20)
        self.dice_count.setValue(1)
        self.dice_count.setMinimumHeight(36)
        dice_row.addWidget(self.dice_count)
        dice_row.addWidget(label("Modifier", "dim"))
        self.modifier = QSpinBox()
        self.modifier.setAccessibleName("Number added to the dice total")
        self.modifier.setRange(-50, 50)
        self.modifier.setValue(0)
        self.modifier.setMinimumHeight(36)
        dice_row.addWidget(self.modifier)
        dice_row.addStretch(1)
        self.stack.addWidget(dice_page)

        coins_page = QWidget()
        coins_row = QHBoxLayout(coins_page)
        coins_row.setContentsMargins(0, 0, 0, 0)
        coins_row.setSpacing(8)
        coins_row.addWidget(label("How many coins", "dim"))
        self.coin_count = QSpinBox()
        self.coin_count.setAccessibleName("How many coins")
        self.coin_count.setRange(1, 20)
        self.coin_count.setValue(1)
        self.coin_count.setMinimumHeight(36)
        coins_row.addWidget(self.coin_count)
        coins_row.addStretch(1)
        self.stack.addWidget(coins_page)

        number_page = QWidget()
        number_row = QHBoxLayout(number_page)
        number_row.setContentsMargins(0, 0, 0, 0)
        number_row.setSpacing(8)
        number_row.addWidget(label("From", "dim"))
        self.num_low = QLineEdit("1")
        self.num_low.setAccessibleName("First number in the range")
        self.num_low.setMaximumWidth(170)
        self.num_low.setMinimumHeight(36)
        number_row.addWidget(self.num_low)
        number_row.addWidget(label("To", "dim"))
        self.num_high = QLineEdit("100")
        self.num_high.setAccessibleName("Last number in the range")
        self.num_high.setMaximumWidth(170)
        self.num_high.setMinimumHeight(36)
        number_row.addWidget(self.num_high)
        number_row.addWidget(label("Whole numbers, both ends included", "dim"))
        number_row.addStretch(1)
        self.stack.addWidget(number_page)

        pick_page = QWidget()
        pick_row = QHBoxLayout(pick_page)
        pick_row.setContentsMargins(0, 0, 0, 0)
        pick_row.setSpacing(8)
        self.pick_text = QPlainTextEdit()
        self.pick_text.setAccessibleName("Choices, one on each line")
        self.pick_text.setPlaceholderText("One choice on each line")
        self.pick_text.setPlainText("Pizza\nTacos\nSushi")
        self.pick_text.setMaximumHeight(92)
        pick_row.addWidget(self.pick_text)
        self.stack.addWidget(pick_page)

        shuffle_page = QWidget()
        shuffle_row = QHBoxLayout(shuffle_page)
        shuffle_row.setContentsMargins(0, 0, 0, 0)
        shuffle_row.setSpacing(8)
        self.shuffle_text = QPlainTextEdit()
        self.shuffle_text.setAccessibleName("Lines to shuffle")
        self.shuffle_text.setPlaceholderText("One line for each thing to shuffle")
        self.shuffle_text.setPlainText("First\nSecond\nThird\nFourth")
        self.shuffle_text.setMaximumHeight(92)
        shuffle_row.addWidget(self.shuffle_text)
        self.stack.addWidget(shuffle_page)

        color_page = QWidget()
        color_row = QHBoxLayout(color_page)
        color_row.setContentsMargins(0, 0, 0, 0)
        color_row.setSpacing(8)
        self.swatch = QLineEdit()
        self.swatch.setReadOnly(True)
        self.swatch.setAccessibleName("Latest random color")
        self.swatch.setPlaceholderText("Press Roll for a random hex color")
        self.swatch.setMaximumWidth(280)
        self.swatch.setMinimumHeight(36)
        color_row.addWidget(self.swatch)
        color_row.addWidget(label("One random #rrggbb color, redrawn every roll", "dim"))
        color_row.addStretch(1)
        self.stack.addWidget(color_page)

        room.addWidget(self.stack)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(8)
        actions_row.addWidget(button("Roll", self._run, "main", "Roll, flip, pick or shuffle"))
        actions_row.addWidget(button("Copy result", self._copy_result, "", "Copy the newest result"))
        actions_row.addWidget(button("Copy history", self._copy_history, "", "Copy every result in the list"))
        actions_row.addWidget(button("Clear", self._clear, "", "Clear the history"))
        actions_row.addStretch(1)
        room.addLayout(actions_row)

        room.addWidget(label("History", "h2"))
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setStyleSheet(MONO)
        self.output.setAccessibleName("Roll history")
        room.addWidget(self.output, 1)

        self.said = label("", "dim", True)
        room.addWidget(self.said)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(250)
        self.wait.timeout.connect(self._save)
        self.kind_box.currentIndexChanged.connect(self._kind_changed)
        for spin in (self.sides, self.dice_count, self.modifier, self.coin_count):
            spin.valueChanged.connect(self._changed) if isinstance(spin, QSpinBox) else spin.currentIndexChanged.connect(self._changed)
        for field in (self.num_low, self.num_high):
            field.textChanged.connect(self._changed)
        for area in (self.pick_text, self.shuffle_text):
            area.textChanged.connect(self._changed)

        kind = str(saved.get("kind") or "Dice")
        self.kind_box.setCurrentIndex(KINDS.index(kind) if kind in KINDS else 0)
        try:
            sides = parse_sides(saved.get("sides", 6))
            self.sides.setCurrentIndex(DICE.index(sides) if sides in DICE else DICE.index(6))
        except ValueError:
            self.sides.setCurrentIndex(DICE.index(6))
        try:
            self.dice_count.setValue(parse_count(saved.get("dice_count", 1), "dice", 20))
        except ValueError:
            self.dice_count.setValue(1)
        try:
            self.modifier.setValue(max(-50, min(50, parse_modifier(saved.get("modifier", 0)))))
        except ValueError:
            self.modifier.setValue(0)
        try:
            self.coin_count.setValue(parse_count(saved.get("coin_count", 1), "coins", 20))
        except ValueError:
            self.coin_count.setValue(1)
        self.num_low.setText(str(saved.get("num_low", "1")))
        self.num_high.setText(str(saved.get("num_high", "100")))
        if isinstance(saved.get("pick_text"), str) and saved["pick_text"].strip():
            self.pick_text.setPlainText(saved["pick_text"])
        if isinstance(saved.get("shuffle_text"), str) and saved["shuffle_text"].strip():
            self.shuffle_text.setPlainText(saved["shuffle_text"])
        self.quiet = False
        self._kind_changed()
        self._show_history()
        if self.history:
            self.result = self.history[0]
        self._update_swatch(self.result if self.result.startswith("#") else "")

    def _changed(self, _: Any = None) -> None:
        if not self.quiet:
            self.wait.start()

    def _kind_changed(self, _: Any = None) -> None:
        self.stack.setCurrentIndex(self.kind_box.currentIndex())
        if not self.quiet:
            self.wait.start()

    def _update_swatch(self, result: str) -> None:
        color = ""
        if result.startswith("#"):
            color = result.split()[0].split(":")[0]
        if not color or len(color) != 7:
            self.swatch.setText("")
            self.swatch.setStyleSheet("")
            return
        try:
            red, green, blue = color_parts(color)
        except ValueError:
            self.swatch.setText("")
            self.swatch.setStyleSheet("")
            return
        dark = red * 299 + green * 587 + blue * 114 < 128000
        self.swatch.setText(color)
        self.swatch.setStyleSheet(
            f"background: {color}; color: {'#ffffff' if dark else '#101318'}; "
            f"border: 1px solid {color}; border-radius: 8px; padding: 4px 10px; font-weight: 700;"
        )

    def _run(self) -> None:
        kind = KINDS[self.kind_box.currentIndex()]
        try:
            if kind == "Dice":
                result = roll_dice(DICE[self.sides.currentIndex()], self.dice_count.value(), self.modifier.value())
                bonus = result["modifier"]
                pieces = " + ".join(str(value) for value in result["rolls"])
                if bonus:
                    pieces += f" {'+' if bonus > 0 else '-'} {abs(bonus)}"
                result_text = f"d{result['sides']} x{len(result['rolls'])}: {pieces} = {result['total']}"
            elif kind == "Coins":
                flips = flip_coins(self.coin_count.value())
                heads, tails = flips.count("Heads"), flips.count("Tails")
                result_text = f"Coins x{len(flips)}: {', '.join(flips)}  ({heads} heads, {tails} tails)"
            elif kind == "Random number":
                low, high = int(self.num_low.text().strip() or "0"), int(self.num_high.text().strip() or "0")
                value = random_number(low, high)
                result_text = f"{low} to {high}: {value}"
            elif kind == "Pick one":
                result_text = f"Picked: {pick_option(self.pick_text.toPlainText())}"
            elif kind == "Shuffle lines":
                lines = shuffle_lines(self.shuffle_text.toPlainText())
                result_text = f"Shuffled {len(lines)} lines:\n" + "\n".join(lines)
            else:
                color = random_color()
                self._update_swatch(color)
                result_text = color_text(color)
        except ValueError as error:
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText(str(error))
            return
        except Exception:
            self.said.setStyleSheet("color: #ff8da1;")
            self.said.setText("Type whole numbers for the range.")
            return
        self.result = result_text
        self.history.insert(0, result_text)
        self.history = self.history[:40]
        self._show_history()
        self.said.setStyleSheet("")
        self.said.setText("Done. Nothing leaves this PC.")
        self.wait.start()

    def _show_history(self) -> None:
        self.output.setPlainText("\n\n".join(self.history) if self.history else "Nothing yet. Press Roll.")

    def _copy_result(self) -> None:
        if not self.result:
            toast(self, "Roll something first.")
            return
        QApplication.clipboard().setText(self.result)
        toast(self, "Copied the result.")

    def _copy_history(self) -> None:
        if not self.history:
            toast(self, "There is no history yet.")
            return
        QApplication.clipboard().setText("\n\n".join(self.history))
        toast(self, f"Copied {len(self.history)} results.")

    def _clear(self) -> None:
        self.history.clear()
        self.result = ""
        self._show_history()
        self._update_swatch("")
        self.said.setStyleSheet("")
        self.said.setText("Cleared.")
        self.wait.start()

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(
            art(DATA),
            {
                "kind": KINDS[self.kind_box.currentIndex()],
                "sides": DICE[self.sides.currentIndex()],
                "dice_count": int(self.dice_count.value()),
                "modifier": int(self.modifier.value()),
                "coin_count": int(self.coin_count.value()),
                "num_low": self.num_low.text().strip(),
                "num_high": self.num_high.text().strip(),
                "pick_text": self.pick_text.toPlainText(),
                "shuffle_text": self.shuffle_text.toPlainText(),
                "history": self.history[:40],
            },
        )

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._save()
        super().closeEvent(a0)
