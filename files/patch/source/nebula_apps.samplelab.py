"""Sample lab: fake people, companies, products and places for tests, mockups and demos."""

import csv
import io
import json
import os
import random
import zlib
from datetime import date, timedelta
from typing import Any

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLineEdit, QPlainTextEdit, QSpinBox, QVBoxLayout

from nebula_apps import win
from nebula_apps.look import Combo, NebulaWindow, art, button, label, read_json, toast, write_json

DATA = "samplelab.json"
KINDS = ("People", "Companies", "Products", "Places")
FORMATS = ("CSV", "JSON", "Lines", "SQL", "TSV", "Markdown", "JSON Lines")
MOST = 200
MONO = "QPlainTextEdit { font-family: Consolas, 'Courier New', monospace; font-size: 13px; }"

FIRST = (
    "Ada", "Alex", "Amara", "Aria", "Ben", "Chloe", "Daniel", "Elena", "Felix", "Grace", "Hana", "Isaac",
    "Jade", "Jonas", "Kai", "Lena", "Leo", "Maya", "Milo", "Nina", "Noah", "Priya", "Rosa", "Sam", "Sofia", "Theo",
)
LAST = (
    "Bennett", "Brooks", "Carter", "Chen", "Diaz", "Evans", "Fischer", "Garcia", "Hayes", "Ito", "Jensen", "Khan",
    "Kim", "Lopez", "Martin", "Meyer", "Nakamura", "Novak", "Patel", "Reyes", "Rossi", "Silva", "Singh", "Taylor", "Walker", "Young",
)
CITIES = (
    ("Amsterdam", "Netherlands"), ("Austin", "United States"), ("Berlin", "Germany"), ("Bristol", "United Kingdom"),
    ("Chicago", "United States"), ("Dublin", "Ireland"), ("Lisbon", "Portugal"), ("Melbourne", "Australia"),
    ("Montreal", "Canada"), ("Oslo", "Norway"), ("Paris", "France"), ("Seoul", "South Korea"),
    ("Stockholm", "Sweden"), ("Tokyo", "Japan"), ("Toronto", "Canada"), ("Zurich", "Switzerland"),
)
COMPANY_A = ("Blue", "Copper", "Golden", "Green", "Little", "Lucky", "North", "Open", "River", "Silver", "South", "Sunny", "Wild")
COMPANY_B = ("Acorn", "Bridge", "Finch", "Harbor", "Ladder", "Lantern", "Meadow", "Orbit", "Pine", "Quarry", "Spruce", "Studio", "Works")
INDUSTRIES = ("Books", "Coffee", "Design", "Electronics", "Games", "Gardening", "Music", "Outdoors", "Publishing", "Software", "Tiles", "Travel")
PRODUCTS = (
    ("Desk Lamp", "Home", 34.0), ("Travel Mug", "Kitchen", 18.5), ("Sketch Book", "Stationery", 9.0),
    ("USB-C Hub", "Tech", 42.0), ("Wool Blanket", "Home", 65.0), ("Puzzle 500", "Toys", 14.0),
    ("Coffee Grinder", "Kitchen", 39.0), ("Plant Pot", "Garden", 12.5), ("Backpack", "Bags", 58.0),
    ("Notebook", "Stationery", 7.5), ("Headphones", "Tech", 89.0), ("Board Game", "Toys", 29.0),
    ("Water Bottle", "Outdoors", 21.0), ("Wall Clock", "Home", 27.0),
)
STREETS = ("Alder", "Birch", "Cedar", "Daffodil", "Elm", "Fern", "Harbor", "Ivy", "Juniper", "King", "Linden", "Maple", "Oak", "Pine", "Queen", "Rose")
PLACE_KINDS = ("Bakery", "Bookshop", "Cafe", "Gallery", "Library", "Museum", "Park", "Theatre")


def parse_count(value: Any, most: int = MOST) -> int:
    """Reads a whole number of rows between 1 and the limit."""
    if isinstance(value, bool):
        raise ValueError(f"Use between 1 and {most} rows.")
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError("Type a whole number of rows, like 10.") from None
    if number < 1 or number > most:
        raise ValueError(f"Use between 1 and {most} rows.")
    return number


def seed_number(text: Any) -> int | None:
    """An empty seed means fresh random data; words get a stable number so they repeat."""
    raw = str(text if text is not None else "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return zlib.crc32(raw.encode("utf-8")) & 0xFFFFFFFF


def _phone(rng: Any) -> str:
    return f"+1 555 {rng.randint(100, 999):03d} {rng.randint(1000, 9999):04d}"


def _slug(text: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "-" for ch in text).strip("-").replace("--", "-")


def _person(rng: Any, index: int, today: date) -> dict[str, Any]:
    first, last = rng.choice(FIRST), rng.choice(LAST)
    city, country = rng.choice(CITIES)
    born = today - timedelta(days=rng.randint(6500, 18500))
    return {
        "first_name": first,
        "last_name": last,
        "email": f"{first}.{last}{index + 1}@example.com".lower(),
        "phone": _phone(rng),
        "company": f"{rng.choice(COMPANY_A)} {rng.choice(COMPANY_B)}",
        "city": city,
        "country": country,
        "birth_date": born.isoformat(),
    }


def _company(rng: Any, index: int) -> dict[str, Any]:
    name = f"{rng.choice(COMPANY_A)} {rng.choice(COMPANY_B)}"
    city, country = rng.choice(CITIES)
    return {
        "company": name,
        "industry": rng.choice(INDUSTRIES),
        "email": f"hello@{_slug(name)}.example.com",
        "phone": _phone(rng),
        "city": city,
        "country": country,
        "employees": rng.randint(2, 5000),
        "founded": rng.randint(1985, 2024),
    }


def _product(rng: Any, index: int) -> dict[str, Any]:
    name, category, base = rng.choice(PRODUCTS)
    return {
        "product": f"{name} {rng.choice(('Mini', 'Classic', 'Pro', 'Lite', 'Plus', 'Compact'))}",
        "sku": f"SKU-{category[:3].upper()}-{1000 + index:04d}",
        "category": category,
        "price": round(base * rng.uniform(0.8, 1.3), 2),
        "stock": rng.randint(0, 250),
        "rating": round(rng.uniform(2.5, 5.0), 1),
    }


def _place(rng: Any, index: int) -> dict[str, Any]:
    city, country = rng.choice(CITIES)
    kind = rng.choice(PLACE_KINDS)
    return {
        "place": f"{rng.choice(COMPANY_A)} {kind}",
        "kind": kind,
        "street": f"{rng.randint(1, 240)} {rng.choice(STREETS)} {rng.choice(('Street', 'Avenue', 'Lane', 'Road'))}",
        "city": city,
        "country": country,
        "postcode": f"{rng.randint(10000, 99999)}",
        "latitude": round(rng.uniform(-55, 68), 4),
        "longitude": round(rng.uniform(-170, 178), 4),
    }


def make_rows(kind: str, count: Any, rng: Any = None, today: date | None = None) -> list[dict[str, Any]]:
    """Builds sample rows for one kind. Pass your own rng for repeatable data."""
    if kind not in KINDS:
        raise ValueError(f"Choose one of: {', '.join(KINDS)}.")
    total = parse_count(count)
    picker = rng if rng is not None else random.SystemRandom()
    day = today or date.today()
    if kind == "People":
        return [_person(picker, index, day) for index in range(total)]
    if kind == "Companies":
        return [_company(picker, index) for index in range(total)]
    if kind == "Products":
        return [_product(picker, index) for index in range(total)]
    return [_place(picker, index) for index in range(total)]


def _sql_value(value: Any) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _cell(value: Any) -> str:
    return str(value).replace("\t", " ").replace("\r", " ").replace("\n", " ")


def _md_cell(value: Any) -> str:
    return _cell(value).replace("|", "\\|")


def format_rows(rows: list[dict[str, Any]], kind: str, fmt: str = "CSV") -> str:
    """Formats rows as CSV, JSON, readable lines, SQL inserts, TSV, a Markdown table or JSON Lines."""
    if fmt not in FORMATS:
        raise ValueError(f"Choose one of: {', '.join(FORMATS)}.")
    if not rows:
        raise ValueError("There are no rows to format.")
    keys = list(rows[0])
    if fmt == "CSV":
        out = io.StringIO(newline="")
        writer = csv.DictWriter(out, fieldnames=keys, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return out.getvalue().rstrip("\n")
    if fmt == "JSON":
        return json.dumps(rows, ensure_ascii=False, indent=2)
    if fmt == "Lines":
        return "\n".join(" | ".join(f"{key}: {row[key]}" for key in keys) for row in rows)
    if fmt == "TSV":
        lines = ["\t".join(_cell(key) for key in keys)]
        lines += ["\t".join(_cell(row[key]) for key in keys) for row in rows]
        return "\n".join(lines)
    if fmt == "Markdown":
        lines = ["| " + " | ".join(_md_cell(key) for key in keys) + " |", "| " + " | ".join("---" for _ in keys) + " |"]
        lines += ["| " + " | ".join(_md_cell(row[key]) for key in keys) + " |" for row in rows]
        return "\n".join(lines)
    if fmt == "JSON Lines":
        return "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    table = kind.lower()
    columns = ", ".join(keys)
    values = ",\n  ".join("(" + ", ".join(_sql_value(row[key]) for key in keys) + ")" for row in rows)
    return f"INSERT INTO {table} ({columns}) VALUES\n  {values};"


def generate(kind: str, count: Any, fmt: str = "CSV", rng: Any = None, today: date | None = None) -> str:
    """Makes a whole block of sample data in one call."""
    return format_rows(make_rows(kind, count, rng=rng, today=today), kind, fmt)


class SampleLab(NebulaWindow):
    app_name, app_code = "Sample lab", "\ue8a5"

    def __init__(self, _: str = ""):
        super().__init__("Sample lab", (920, 720), (680, 540))
        saved = read_json(art(DATA), {})
        if not isinstance(saved, dict):
            saved = {}
        self.result = ""
        self.ready = False
        room = QVBoxLayout()
        room.setContentsMargins(16, 2, 16, 14)
        room.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("Sample lab", "h2"))
        top.addWidget(label("Fake people, companies, products and places — test data that stays on your PC", "dim"))
        room.addLayout(top)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.addWidget(label("What", "dim"))
        self.kind = Combo()
        self.kind.setAccessibleName("Kind of sample data")
        for kind in KINDS:
            self.kind.addItem(kind)
        self.kind.setMinimumWidth(130)
        controls.addWidget(self.kind)
        controls.addWidget(label("How many", "dim"))
        self.count = QSpinBox()
        self.count.setAccessibleName("How many rows")
        self.count.setRange(1, MOST)
        self.count.setValue(10)
        self.count.setMinimumHeight(36)
        controls.addWidget(self.count)
        controls.addWidget(label("As", "dim"))
        self.format = Combo()
        self.format.setAccessibleName("Output format")
        for fmt in FORMATS:
            self.format.addItem(fmt)
        self.format.setMinimumWidth(100)
        controls.addWidget(self.format)
        controls.addStretch(1)
        room.addLayout(controls)

        seed_row = QHBoxLayout()
        seed_row.setSpacing(8)
        seed_row.addWidget(label("Seed (optional)", "dim"))
        self.seed = QLineEdit()
        self.seed.setAccessibleName("Seed for repeatable data")
        self.seed.setPlaceholderText("Leave empty for new data every time, or type a word to repeat it")
        self.seed.setMinimumHeight(36)
        seed_row.addWidget(self.seed, 1)
        room.addLayout(seed_row)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(button("Make new", self._run, "main", "Make a fresh block of sample data"))
        actions.addWidget(button("Copy", self._copy, "", "Copy everything in the box"))
        actions.addWidget(button("Save file", self._save_file, "", "Save the sample data as a file"))
        actions.addStretch(1)
        room.addLayout(actions)

        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setStyleSheet(MONO)
        self.output.setAccessibleName("Sample data")
        self.output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        room.addWidget(self.output, 1)

        self.said = label("Nothing leaves this PC.", "dim", True)
        room.addWidget(self.said)
        self.body.addLayout(room, 1)

        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(250)
        self.wait.timeout.connect(self._remember)

        kind = str(saved.get("kind") or "People")
        fmt = str(saved.get("format") or "CSV")
        self.kind.setCurrentIndex(KINDS.index(kind) if kind in KINDS else 0)
        self.format.setCurrentIndex(FORMATS.index(fmt) if fmt in FORMATS else 0)
        try:
            self.count.setValue(parse_count(saved.get("count", 10)))
        except ValueError:
            self.count.setValue(10)
        if isinstance(saved.get("seed"), str):
            self.seed.setText(saved["seed"])
        stored = saved.get("result")
        self.ready = True
        if isinstance(stored, str) and stored.strip():
            self.output.setPlainText(stored)
            self.result = stored
            self.said.setText("Brought back your last sample data.")
        else:
            self._run(remember=False)
        self.kind.currentIndexChanged.connect(self._auto)
        self.format.currentIndexChanged.connect(self._auto)
        self.count.valueChanged.connect(self._auto)
        self.seed.textChanged.connect(self._later)
        self.seed.returnPressed.connect(self._run)

    def _auto(self, _: Any = None) -> None:
        if self.ready:
            self._run(remember=True)

    def _later(self, _: Any = None) -> None:
        if self.ready:
            self.wait.start()

    def _run(self, remember: bool = True) -> None:
        if not self.ready:
            return
        try:
            total = parse_count(self.count.value())
            kind = KINDS[self.kind.currentIndex()]
            fmt = FORMATS[self.format.currentIndex()]
            seed = seed_number(self.seed.text())
            rng = random.Random(seed) if seed is not None else random.SystemRandom()
            text = generate(kind, total, fmt, rng=rng)
        except ValueError as error:
            self.said.setText(str(error))
            self.said.setStyleSheet("color: #ff8a9a;")
            return
        self.output.setPlainText(text)
        self.result = text
        self.said.setStyleSheet("")
        self.said.setText(f"Made {total} {kind.lower()} as {fmt}. Nothing leaves this PC.")
        if remember:
            self._remember()

    def _copy(self) -> None:
        text = self.output.toPlainText()
        if not text:
            toast(self, "There is nothing to copy yet.")
            return
        QApplication.clipboard().setText(text)
        toast(self, "Copied the sample data.")
        self.said.setStyleSheet("")
        self.said.setText("Copied. Paste it wherever you need test data.")

    def _save_file(self) -> None:
        text = self.output.toPlainText()
        if not text:
            toast(self, "There is nothing to save yet.")
            return
        ext = {"CSV": "csv", "JSON": "json", "Lines": "txt", "SQL": "sql", "TSV": "tsv", "Markdown": "md", "JSON Lines": "jsonl"}[FORMATS[self.format.currentIndex()]]
        file, _ = QFileDialog.getSaveFileName(self, "Save sample data", os.path.join(win.known_folder("Documents"), f"sample-{KINDS[self.kind.currentIndex()].lower()}.{ext}"), "Data files (*.csv *.json *.txt *.sql *.tsv *.md *.jsonl);;All files (*)")
        if not file:
            return
        try:
            with open(file, "w", encoding="utf-8", newline="") as opened:
                opened.write(text)
        except OSError as error:
            toast(self, f"Could not save it: {error.strerror or error}")
            return
        toast(self, f"Saved {os.path.basename(file)}.")

    def _remember(self) -> None:
        if not self.ready:
            return
        write_json(
            art(DATA),
            {
                "kind": KINDS[self.kind.currentIndex()],
                "format": FORMATS[self.format.currentIndex()],
                "count": int(self.count.value()),
                "seed": self.seed.text(),
                "result": self.output.toPlainText()[:100000],
            },
        )

    def closeEvent(self, a0: Any) -> None:
        self.wait.stop()
        self._remember()
        super().closeEvent(a0)
