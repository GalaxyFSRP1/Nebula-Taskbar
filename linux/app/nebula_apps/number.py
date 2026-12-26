"""Number lab: bases, 32-bit bits and character codes, all on your own PC."""

from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QPlainTextEdit, QSplitter, QVBoxLayout, QWidget

from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "numberlab.json"
MOST = 20_000
MASK32 = 0xFFFFFFFF
SIGN32 = 0x80000000
MODES = ("Binary (2)", "Octal (8)", "Decimal (10)", "Hex (16)")
BASES = (2, 8, 10, 16)
OPS = ("AND", "OR", "XOR", "Shift left", "Shift right")
SAMPLE_NUMBER = "172"
SAMPLE_OTHER = "12"
SAMPLE_TEXT = "Hi λ 🌌"
DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
PREFIXES = {2: ("0b",), 8: ("0o",), 16: ("0x",)}
MONO = "QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 14px; }"


def parse_value(text: str, base: int) -> int:
    """Reads a signed number in base 2 to 36. Allows spaces, underscores and 0x/0o/0b prefixes."""
    base = int(base)
    if base < 2 or base > 36:
        raise ValueError("Use a base between 2 and 36.")
    raw = str(text or "").strip().replace("_", "").replace(" ", "")
    if not raw:
        raise ValueError("Type a number to convert.")
    sign = 1
    if raw[0] in "+-":
        if raw[0] == "-":
            sign = -1
        raw = raw[1:]
    if not raw or raw[0] in "+-":
        raise ValueError("Type digits after the sign.")
    if base in PREFIXES:
        for prefix in PREFIXES[base]:
            if raw.lower().startswith(prefix):
                raw = raw[len(prefix):]
                break
    if base == 16 and raw.lower().endswith("h") and len(raw) > 1:
        raw = raw[:-1]
    if not raw:
        raise ValueError(f"Type digits for a base-{base} number.")
    try:
        value = int(raw, base)
    except ValueError as error:
        raise ValueError(f"'{str(text).strip()}' is not a valid base-{base} number.") from error
    return sign * value


def format_value(value: int, base: int) -> str:
    """Writes a whole number in any base from 2 to 36, in capitals."""
    base = int(base)
    if base < 2 or base > 36:
        raise ValueError("Use a base between 2 and 36.")
    value = int(value)
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    left = abs(value)
    out = []
    while left:
        left, digit = divmod(left, base)
        out.append(DIGITS[digit])
    return sign + "".join(reversed(out))


def bases(value: int) -> dict[str, str]:
    """The same value in binary, octal, decimal and hexadecimal."""
    return {
        "Binary": format_value(value, 2),
        "Octal": format_value(value, 8),
        "Decimal": format_value(value, 10),
        "Hex": format_value(value, 16),
    }


def unsigned32(value: int) -> int:
    return int(value) & MASK32


def signed32(value: int) -> int:
    u = unsigned32(value)
    return u - 0x100000000 if u >= SIGN32 else u


def bit_stats(value: int) -> dict[str, int]:
    """Bit count and bytes for a value, using its 32-bit form when it fits there."""
    number = int(value)
    if -(2**31) <= number <= MASK32:
        used = unsigned32(number)
    else:
        used = abs(number)
    bits = max(1, used.bit_length())
    return {
        "unsigned32": unsigned32(number),
        "signed32": signed32(number),
        "ones": bin(used).count("1"),
        "bits": bits,
        "bytes": max(1, (bits + 7) // 8),
    }


def bitwise(a: int, b: int, op: str) -> int:
    """32-bit bitwise result. Shifts take a count from 0 to 31 and wrap at 32 bits."""
    name = str(op or "").strip()
    left = unsigned32(a)
    if name in ("Shift left", "Shift right"):
        count = int(b)
        if count < 0 or count > 31:
            raise ValueError("Use a shift count from 0 to 31.")
        return (left << count) & MASK32 if name == "Shift left" else left >> count
    right = unsigned32(b)
    if name == "AND":
        return left & right
    if name == "OR":
        return left | right
    if name == "XOR":
        return left ^ right
    raise ValueError("Pick AND, OR, XOR, Shift left or Shift right.")


def _safe_char(ch: str) -> str:
    if ch == "\n":
        return "\\n"
    if ch == "\r":
        return "\\r"
    if ch == "\t":
        return "\\t"
    if ch == " ":
        return "space"
    return ch if ch.isprintable() else f"U+{ord(ch):04X}"


def char_codes(text: str, limit: int = 200) -> list[dict[str, str]]:
    """One row per character: code point, decimal, UTF-8 bytes and HTML entity."""
    rows: list[dict[str, str]] = []
    for ch in (text or "")[:limit]:
        point = ord(ch)
        try:
            raw = ch.encode("utf-8")
        except UnicodeEncodeError:
            raw = ch.encode("utf-8", "backslashreplace")
        rows.append(
            {
                "char": ch,
                "display": _safe_char(ch),
                "code": f"U+{point:04X}",
                "decimal": str(point),
                "utf8": " ".join(f"{byte:02X}" for byte in raw),
                "html": f"&#x{point:X};",
            }
        )
    return rows


def codes_report(text: str, limit: int = 200) -> str:
    """A plain text table of the character codes in text."""
    rows = char_codes(text, limit)
    if not rows:
        return ""
    lines = [f"{'Char':<6} {'Code':<8} {'Dec':>7}  {'UTF-8':<16} HTML", "-" * 52]
    for row in rows:
        lines.append(f"{row['display']:<6} {row['code']:<8} {row['decimal']:>7}  {row['utf8']:<16} {row['html']}")
    if len(text) > limit:
        lines.append(f"... and {len(text) - limit} more character{'s' if len(text) - limit != 1 else ''} (showing the first {limit}).")
    return "\n".join(lines)


class NumberLab(NebulaWindow):
    app_name, app_code = "Number lab", "\ue8ef"

    def __init__(self, _: str = ""):
        super().__init__("Number lab", (980, 720), (700, 540))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.quiet = True
        self.valid = False
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Number lab", "h2"))
        top.addStretch(1)
        top.addWidget(label("Bases, 32-bit bits and character codes", "dim"))
        room.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label("Number", "dim"))
        self.entry = QLineEdit()
        self.entry.setAccessibleName("Number to convert")
        self.entry.setPlaceholderText("Like 172 or 0xAC")
        self.entry.setMinimumHeight(38)
        self.entry.setStyleSheet("QLineEdit { font-family: Consolas, 'Courier New', monospace; font-size: 15px; }")
        row.addWidget(self.entry, 1)
        row.addWidget(label("Base", "dim"))
        self.base = Combo()
        self.base.setAccessibleName("Base of the number")
        for name in MODES:
            self.base.addItem(name)
        self.base.setMinimumWidth(134)
        row.addWidget(self.base)
        row.addWidget(button("Sample", self._sample, "", "Fill in a sample number and text"))
        row.addWidget(button("Clear", self._clear, "", "Clear the number"))
        room.addLayout(row)

        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setAccessibleName("Number in every base")
        self.summary.setStyleSheet(MONO)
        self.summary.setMinimumHeight(142)
        self.summary.setMaximumHeight(166)
        self.summary.setPlaceholderText("Type a number to see it in every base.")
        room.addWidget(self.summary)

        bit_row = QHBoxLayout()
        bit_row.setSpacing(8)
        bit_row.addWidget(label("With", "dim"))
        self.other = QLineEdit()
        self.other.setAccessibleName("Second number for a bit operation")
        self.other.setPlaceholderText("Second number, same base")
        self.other.setMinimumHeight(38)
        self.other.setStyleSheet("QLineEdit { font-family: Consolas, 'Courier New', monospace; font-size: 15px; }")
        self.other.setMaximumWidth(210)
        bit_row.addWidget(self.other)
        self.op = Combo()
        self.op.setAccessibleName("Bit operation")
        for name in OPS:
            self.op.addItem(name)
        self.op.setMinimumWidth(118)
        bit_row.addWidget(self.op)
        bit_row.addWidget(button("Use result", self._use_result, "", "Copy the bit result into the number box"))
        bit_row.addWidget(label("Result", "dim"))
        self.bit_out = QLineEdit()
        self.bit_out.setReadOnly(True)
        self.bit_out.setAccessibleName("Bit operation result")
        self.bit_out.setStyleSheet("QLineEdit { font-family: Consolas, 'Courier New', monospace; font-size: 15px; }")
        self.bit_out.setMinimumHeight(38)
        bit_row.addWidget(self.bit_out, 1)
        room.addLayout(bit_row)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        left = QWidget()
        left_box = QVBoxLayout(left)
        left_box.setContentsMargins(0, 0, 0, 0)
        left_box.setSpacing(5)
        left_box.addWidget(label("Text to character codes", "dim"))
        self.text_box = QPlainTextEdit()
        self.text_box.setPlaceholderText("Type text to see Unicode, decimal, UTF-8 and HTML codes...")
        self.text_box.setAccessibleName("Text to inspect")
        left_box.addWidget(self.text_box, 1)
        split.addWidget(left)

        right = QWidget()
        right_box = QVBoxLayout(right)
        right_box.setContentsMargins(0, 0, 0, 0)
        right_box.setSpacing(5)
        right_box.addWidget(label("Character codes", "dim"))
        self.codes = QPlainTextEdit()
        self.codes.setReadOnly(True)
        self.codes.setAccessibleName("Character code table")
        self.codes.setStyleSheet(MONO)
        self.codes.setPlaceholderText("Character codes appear here.")
        right_box.addWidget(self.codes, 1)
        split.addWidget(right)
        split.setSizes([460, 480])
        room.addWidget(split, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(button("Copy results", self._copy, "main", "Copy everything in the number box"))
        actions.addWidget(button("Copy character codes", self._copy_codes, "", "Copy the character code table"))
        self.said = label("", "dim", True)
        actions.addWidget(self.said, 1)
        room.addLayout(actions)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(120)
        self.wait.timeout.connect(self._update)
        self.base.setCurrentIndex(max(0, min(len(BASES) - 1, int(saved.get("base", 2) or 0))))
        self.op.setCurrentIndex(max(0, min(len(OPS) - 1, int(saved.get("op", 0) or 0))))
        self.entry.setText(str(saved.get("entry") or SAMPLE_NUMBER))
        self.other.setText(str(saved.get("other") or SAMPLE_OTHER))
        self.text_box.setPlainText(str(saved.get("text") or SAMPLE_TEXT))
        self.entry.textChanged.connect(self._soon)
        self.other.textChanged.connect(self._soon)
        self.base.currentIndexChanged.connect(self._changed)
        self.op.currentIndexChanged.connect(self._changed)
        self.text_box.textChanged.connect(self._soon)
        self.quiet = False
        self._update()

    def _changed(self, _: Any = None) -> None:
        self._soon()

    def _soon(self) -> None:
        self.wait.start()

    def _update(self) -> None:
        base = BASES[self.base.currentIndex()]
        text = self.entry.text()
        if not text.strip():
            self.summary.clear()
            self.bit_out.clear()
            self.valid = False
            self.said.setStyleSheet("")
            self.said.setText("Type a number to convert. Nothing leaves this PC.")
        else:
            try:
                value = parse_value(text, base)
            except ValueError as error:
                self.summary.clear()
                self.bit_out.clear()
                self.valid = False
                self.said.setStyleSheet("color: #ff8da1;")
                self.said.setText(str(error))
            else:
                self.valid = True
                forms = bases(value)
                stats = bit_stats(value)
                lines = [f"{name:<9} {forms[name]}" for name in ("Binary", "Octal", "Decimal", "Hex")]
                lines += [
                    "",
                    f"32-bit unsigned  {stats['unsigned32']}",
                    f"32-bit signed    {stats['signed32']}",
                    f"Bits set         {stats['ones']} of {stats['bits']}  ·  {stats['bytes']} byte{'s' if stats['bytes'] != 1 else ''}",
                ]
                if value < 0 or value > MASK32:
                    lines.append("Bit operations use the low 32 bits.")
                self.summary.setPlainText("\n".join(lines))
                self.said.setStyleSheet("")
                if self.valid:
                    self.said.setText(f"Base {base}: {format_value(value, 10)} in decimal. Nothing leaves this PC.")

        self._update_bits(base, text)
        self._update_codes()

    def _update_bits(self, base: int, text: str) -> None:
        if not text.strip() or not self.valid:
            self.bit_out.clear()
            return
        other = self.other.text()
        if not other.strip():
            self.bit_out.setText("Type a second number")
            return
        try:
            left = parse_value(text, base)
            right = parse_value(other, base)
            number = bitwise(left, right, OPS[self.op.currentIndex()])
        except ValueError as error:
            self.bit_out.setText(str(error))
            return
        signed = signed32(number)
        result = f"{number}  (0x{number:X})"
        if signed != number:
            result += f"  signed {signed}"
        self.bit_out.setText(result)

    def _update_codes(self) -> None:
        text = self.text_box.toPlainText()
        self.codes.setPlainText(codes_report(text) if text else "")

    def _sample(self) -> None:
        self.wait.stop()
        self.entry.setText(SAMPLE_NUMBER)
        self.other.setText(SAMPLE_OTHER)
        self.text_box.setPlainText(SAMPLE_TEXT)
        self.base.setCurrentIndex(2)
        self.op.setCurrentIndex(0)
        self._update()
        toast(self, "Filled in a sample number and text.")

    def _clear(self) -> None:
        self.wait.stop()
        self.entry.clear()
        self._update()
        self.entry.setFocus()
        toast(self, "Cleared the number.")

    def _use_result(self) -> None:
        if not self.valid:
            toast(self, "Fix the number first.")
            return
        other = self.other.text()
        if not other.strip():
            toast(self, "Type a second number first.")
            return
        try:
            left = parse_value(self.entry.text(), BASES[self.base.currentIndex()])
            right = parse_value(other, BASES[self.base.currentIndex()])
            result = bitwise(left, right, OPS[self.op.currentIndex()])
        except ValueError as error:
            toast(self, str(error))
            return
        self.base.setCurrentIndex(2)
        self.entry.setText(str(result))
        self._update()
        toast(self, "Put the result in the number box.")

    def _copy(self) -> None:
        text = self.summary.toPlainText()
        if not text:
            toast(self, "There is nothing to copy yet.")
            return
        QApplication.clipboard().setText(text)
        toast(self, "Copied the number results.")

    def _copy_codes(self) -> None:
        text = self.codes.toPlainText()
        if not text:
            toast(self, "There are no character codes to copy yet.")
            return
        QApplication.clipboard().setText(text)
        toast(self, "Copied the character codes.")

    def _save(self) -> None:
        if self.quiet:
            return
        write_json(
            art(DATA),
            {
                "base": self.base.currentIndex(),
                "op": self.op.currentIndex(),
                "entry": self.entry.text()[:120],
                "other": self.other.text()[:120],
                "text": self.text_box.toPlainText()[:MOST],
            },
        )

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._save()
        super().closeEvent(a0)
