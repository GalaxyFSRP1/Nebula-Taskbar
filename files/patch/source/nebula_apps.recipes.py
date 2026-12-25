"""Your recipes: from any recipe website or typed in, for as many people as you like, and step by step while you cook."""

import html
import json
import re
import time
import urllib.parse
import urllib.request
from fractions import Fraction
from typing import Any

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import QApplication, QCheckBox, QFrame, QHBoxLayout, QLineEdit, QPlainTextEdit, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, Combo, NebulaWindow, art, button, fill, label, mark, read_json, toast, write_json

MOST = 6_000_000  # bytes of one website
SIGNS = {"\u00bd": Fraction(1, 2), "\u00bc": Fraction(1, 4), "\u00be": Fraction(3, 4), "\u2153": Fraction(1, 3), "\u2154": Fraction(2, 3), "\u215b": Fraction(1, 8), "\u215c": Fraction(3, 8), "\u215d": Fraction(5, 8), "\u215e": Fraction(7, 8)}
NAMES = {value: sign for sign, value in SIGNS.items()}
_sign = "[" + "".join(SIGNS) + "]"
_one = rf"(?:\d+\s+\d+/\d+|\d+/\d+|\d+\s?{_sign}|{_sign}|\d+(?:[.,]\d+)?)"
AMOUNT = re.compile(rf"^(\s*)({_one})(?:(\s*(?:-|\u2013|to|or)\s*)({_one}))?(?![\d/])")
# What one of it is in g or ml, and the names it goes by
UNITS: dict[str, tuple[str, float, str]] = {
    "oz": ("g", 28.35, r"oz\.?|ounces?"),
    "lb": ("g", 453.6, r"lbs?\.?|pounds?"),
    "floz": ("ml", 29.57, r"fl\.? ?oz\.?|fluid ounces?"),
    "cup": ("ml", 240, r"cups?"),
    "pint": ("ml", 473, r"pints?"),
    "quart": ("ml", 946, r"quarts?"),
    "kg": ("oz", 35.274, r"kgs?|kilos?|kilograms?"),
    "g": ("oz", 0.035274, r"g|gr|grams?"),
    "ml": ("cup", 1 / 240, r"ml|milliliters?|millilitres?"),
    "l": ("cup", 1000 / 240, r"l|liters?|litres?"),
}
WAYS = (("As it is written", ""), ("Grams and Celsius", "metric"), ("Cups and Fahrenheit", "us"))
START: tuple[dict[str, Any], ...] = (
    {"name": "Pancakes", "serves": 4, "minutes": 20, "has": ["1 1/2 cups flour", "3 tsp baking powder", "1 tbsp sugar", "1/4 tsp salt", "1 1/4 cups milk", "1 egg", "3 tbsp melted butter"], "steps": ["Mix the flour, baking powder, sugar and salt in a bowl.", "Add the milk, the egg and the butter. Stir until just mixed. A few lumps are fine.", "Let it rest for 5 minutes.", "Heat a pan with a little butter. Pour in small rounds.", "Turn them when bubbles come up, after about 2 minutes. Bake the other side for 1 minute."]},
    {"name": "Tomato pasta", "serves": 2, "minutes": 25, "has": ["200 g pasta", "2 tbsp olive oil", "2 cloves garlic, sliced", "400 g canned tomatoes", "1 pinch of salt", "10 basil leaves", "30 g parmesan"], "steps": ["Boil a large pan of salted water.", "Warm the oil and cook the garlic for 1 minute. It should not get brown.", "Add the tomatoes and some salt. Let it cook gently for 15 minutes.", "Cook the pasta for 10 minutes, or as long as the package says.", "Mix the pasta with the sauce. Put basil and parmesan on top."]},
    {"name": "Oven vegetables", "serves": 4, "minutes": 45, "has": ["500 g potatoes", "3 carrots", "1 red onion", "1 bell pepper", "3 tbsp olive oil", "1 tsp salt", "1 tsp dried rosemary"], "steps": ["Heat the oven to 200 \u00b0C.", "Cut everything into pieces of the same size.", "Mix it with the oil, the salt and the rosemary on a baking tray.", "Bake it for 35 minutes. Turn the pieces after 20 minutes."]},
)


def _tidy(one: Any) -> dict[str, Any] | None:
    if not isinstance(one, dict) or not isinstance(one.get("id"), int):
        return None
    lines = {k: [str(v)[:1000] for v in one.get(k) or [] if str(v).strip()][:200] if isinstance(one.get(k), list) else [] for k in ("has", "steps")}
    serves, minutes = one.get("serves"), one.get("minutes")
    return {"id": one["id"], "name": str(one.get("name") or "")[:120], "serves": min(500, max(1, serves)) if isinstance(serves, int) else 4, "minutes": min(100_000, max(0, minutes)) if isinstance(minutes, int) else 0, "link": str(one.get("link") or "")[:600], "star": bool(one.get("star")), **lines}


def read() -> list[dict[str, Any]]:
    found = read_json(art("recipes.json"), [])
    return [r for r in map(_tidy, found) if r] if isinstance(found, list) else []


def write(rows: list[dict[str, Any]]) -> None:
    write_json(art("recipes.json"), rows)


def add(new: dict[str, Any]) -> int:
    rows = read()
    key = max(int(time.time() * 1000), max((r["id"] for r in rows), default=0) + 1)
    write([_tidy({**new, "id": key}) or {}, *rows])
    return key


# ------------------------------------------------ amounts


def amount(text: str) -> Fraction:
    text = text.strip()
    whole = Fraction(0)
    if text[-1:] in SIGNS:
        whole, text = SIGNS[text[-1]], text[:-1].strip()
        return whole + (Fraction(text) if text else 0)
    for part in text.replace(",", ".").split():
        whole += Fraction(part)
    return whole


def nice(value: Fraction, fine: bool = True) -> str:
    """1.5 becomes 1 and a half. Large numbers get round."""
    if value >= 20 or not fine:
        number = float(value)
        step = 5 if number >= 100 else 1
        return str(round(number / step) * step) if number >= 10 else f"{number:.1f}".rstrip("0").rstrip(".")
    whole, rest = divmod(value, 1)
    best = min((Fraction(0), *NAMES, Fraction(1)), key=lambda f: abs(f - rest))
    if abs(best - rest) > Fraction(1, 20):
        return f"{float(value):.1f}".rstrip("0").rstrip(".")
    if best == 1:
        whole, best = whole + 1, Fraction(0)
    if not whole and not best:
        return f"{float(value):.2f}".rstrip("0")
    return (str(whole) if whole else "") + (" " if whole and best else "") + NAMES.get(best, "")


def scaled(line: str, share: Fraction, way: str = "") -> str:
    """One line of the list for more or fewer people, and in the units you like."""
    found = AMOUNT.match(line)
    if not found:
        return line
    try:
        numbers = [amount(n) * share for n in (found[2], found[4]) if n]
    except (ValueError, ZeroDivisionError):
        return line
    rest = line[found.end() :]
    if way:
        for unit, (to, much, names) in UNITS.items():
            got = re.match(rf"\s*(?:{names})(?![A-Za-z])", rest, re.I)
            if got and (to in ("g", "ml")) == (way == "metric"):
                if way == "metric":
                    worth = [n * Fraction(much).limit_denominator(1000) for n in numbers]
                    big = worth[0] >= 1000
                    return found[1] + " - ".join(nice(w / (1000 if big else 1), False) for w in worth) + " " + ({"g": "kg", "ml": "l"}[to] if big else to) + rest[got.end() :]
                worth = [n * Fraction(much).limit_denominator(100_000) for n in numbers]
                if to == "oz" and worth[0] >= 16:
                    worth, to = [w / 16 for w in worth], "lb"
                elif to == "cup" and worth[0] < Fraction(1, 4):
                    worth, to = [w * 16 for w in worth], "tbsp"
                return found[1] + " - ".join(nice(w) for w in worth) + " " + (to + "s" if to == "cup" and worth[-1] > 1 else to) + rest[got.end() :]
    if share == 1:
        return line
    fine = not re.match(r"\s*(?:g|gr|grams?|ml|kg|l|cl|dl)\b", rest, re.I)
    # "1 to 2" keeps its own word in the middle
    return found[1] + nice(numbers[0], fine) + (found[3] + nice(numbers[1], fine) if found[4] else "") + rest


def warm(text: str, way: str) -> str:
    """The oven in the degrees you know, in the steps ovens and cookbooks have. When both are there already, nothing changes."""
    has = {kind: re.search(rf"\d\s*(?:\u00b0|degrees|deg)?\s*{kind}\b", text) for kind in "CF"}
    if not way or has["C"] and has["F"]:
        return text
    if way == "metric":
        return re.sub(r"(\d{3})\s*(?:\u00b0|\u00ba|degrees|deg\.?)?\s*F(?:ahrenheit)?\b", lambda m: f"{round((int(m[1]) - 32) / 18) * 10} \u00b0C", text)
    return re.sub(r"(\d{2,3})\s*(?:\u00b0|\u00ba|degrees|deg\.?)\s*C(?:elsius)?\b", lambda m: f"{round((int(m[1]) * 9 / 5 + 32) / 25) * 25 if int(m[1]) > 119 else round(int(m[1]) * 9 / 5 + 32)} \u00b0F", text)


def waits(text: str) -> list[tuple[str, int]]:
    """How long a step says it takes: [("25 min", 1500)]. For "20 to 25 minutes" it is the shorter one, so that you look in time."""
    found = []
    for got in re.finditer(r"(\d+)(?:\s*(?:-|\u2013|to|or)\s*\d+)?[\s-]*(hours?|hrs?|h|minutes?|mins?|seconds?|secs?)\b", text, re.I):
        unit = got[2][0].lower()
        seconds = int(got[1]) * {"h": 3600, "m": 60, "s": 1}[unit]
        if 0 < seconds <= 48 * 3600 and (row := (f"{got[1]} {({'h': 'h', 'm': 'min', 's': 's'})[unit]}", seconds)) not in found:
            found.append(row)
    return found[:3]


# ------------------------------------------------ from a website


def _plain(text: Any) -> str:
    text = re.sub(r"<[^>]*>", " ", html.unescape(str(text or "")))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _long(text: Any) -> int:
    """PT1H20M in minutes."""
    got = re.match(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", str(text or ""))
    return (int(got[1] or 0) * 1440 + int(got[2] or 0) * 60 + int(got[3] or 0)) if got else 0


def _steps(thing: Any) -> list[str]:
    if isinstance(thing, str):
        parts = re.split(r"</(?:li|p)>|<br\s*/?>|\n+", thing) if "<" in thing or "\n" in thing else [thing]
        return [s for p in parts if (s := re.sub(r"^\s*(?:step\s*)?\d+[.):]\s*", "", _plain(p), flags=re.I))]
    if isinstance(thing, dict):
        if inside := thing.get("itemListElement"):
            return _steps(inside)
        return _steps(thing.get("text") or thing.get("name") or "")
    return [s for one in thing for s in _steps(one)] if isinstance(thing, list) else []


def find_recipe(page: str) -> dict[str, Any] | None:
    """Recipe websites write the recipe down a second time for search engines, without the long story around it."""

    def walk(thing: Any, deep: int = 0) -> dict[str, Any] | None:
        if deep > 8:
            return None
        if isinstance(thing, list):
            return next((r for one in thing if (r := walk(one, deep + 1))), None)
        if isinstance(thing, dict):
            kinds = thing.get("@type")
            if "Recipe" in (kinds if isinstance(kinds, list) else [kinds]) and thing.get("recipeIngredient", thing.get("ingredients")):
                return thing
            return next((r for key in ("@graph", "mainEntity", "mainEntityOfPage", "itemListElement", "item") if (r := walk(thing.get(key), deep + 1))), None)
        return None

    for raw in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.S | re.I):
        text = re.sub(r"^\s*(?:<!--|//<!\[CDATA\[)|(?:-->|//\]\]>)\s*$", "", raw.strip())
        try:
            found = walk(json.loads(text, strict=False))
        except (ValueError, RecursionError):
            continue
        if not found:
            continue
        has = found.get("recipeIngredient", found.get("ingredients"))
        serves = re.search(r"\d+", " ".join(map(str, y)) if isinstance(y := found.get("recipeYield"), list) else str(y or ""))
        minutes = _long(found.get("totalTime")) or _long(found.get("prepTime")) + _long(found.get("cookTime"))
        return {
            "name": _plain(found.get("name")) or "Recipe",
            "serves": max(1, int(serves[0][:3])) if serves else 4,
            "minutes": minutes,
            "has": [line for one in (has if isinstance(has, list) else [has]) if (line := _plain(one))],
            "steps": _steps(found.get("recipeInstructions")),
        }
    return None


HAS = r"ingredients?|you(?:'ll| will)? need|what you need|zutaten|ingr[e\u00e9]dients|ingredientes|ingredienti"
STEPS = r"instructions?|directions?|method|preparation|steps|how to make(?: it)?|zubereitung|pr[e\u00e9]paration|preparaci[o\u00f3]n|preparazione"
OVER = r"notes?|nutrition.*|video|equipment|tips?|did you make.*|comments?|reviews?|storage|faqs?|related.*|keywords?.*|you may also.*|more recipes.*|leave a.*"


def read_text(text: str) -> dict[str, Any] | None:
    """A recipe in a whole page of copied text. It has a line with "Ingredients", and one with "Method" or so."""
    lines = [re.sub(r"\s+", " ", t).strip(" \t\u2022\u25a2\u2610\u25a1*") for t in text.splitlines()]
    lines = [t for t in lines if t]

    def head(line: str, words: str) -> bool:
        return bool(re.fullmatch(rf"(?:the )?(?:{words})\s*:?", line, re.I))

    best: dict[str, Any] | None = None
    for start, line in enumerate(lines):
        if not head(line, HAS):
            continue
        middle = next((i for i in range(start + 1, min(len(lines), start + 90)) if head(lines[i], STEPS)), 0)
        if middle - start < 2 or any(head(t, HAS) for t in lines[start + 1 : middle]):  # the last one before the steps counts
            continue
        has = [t for t in lines[start + 1 : middle] if len(t) < 160 and not re.fullmatch(r"(?:\d(?:/\d)?x\s*)+|us customary|metric|cook mode.*|prevent your screen.*|\d+", t, re.I)]
        steps = []
        for t in lines[middle + 1 : middle + 80]:
            if head(t, OVER) or head(t, HAS):
                break
            t = re.sub(r"^(?:step\s*)?\d{1,2}\s*[.):]\s+", "", t, flags=re.I)
            if len(t) > 12:
                steps.append(t)
        if has and steps and (not best or len(has) + len(steps) > len(best["has"]) + len(best["steps"])):
            around = "\n".join(lines[max(0, start - 40) : start + 1])
            serves = re.search(r"(?:serves|servings?|yield|makes|portions?)\s*:?\s*(\d{1,3})|(\d{1,3})\s*(?:servings|portions|people)", around, re.I)
            whole = re.search(r"total(?: time)?\s*:?\s*(?:(\d+)\s*h\w*)?\s*(?:(\d+)\s*m\w*)?", around, re.I)
            name = next((t for t in reversed(lines[max(0, start - 40) : start]) if 4 < len(t) < 70 and re.search(r"[a-z]{3}", t) and not re.search(r"\d|time|serv|print|rate|save|pin|jump|review|star|course|cuisine|author|calor|share|[.:]$|^by |recipe card", t, re.I)), "")
            best = {"name": name or "Recipe", "serves": int(serves[1] or serves[2]) if serves else 4, "minutes": int(whole[1] or 0) * 60 + int(whole[2] or 0) if whole else 0, "has": has, "steps": steps}
    return best


def fetch(address: str) -> dict[str, Any]:
    """Slow, so not for the main thread. OSError with a sentence for people."""
    address = address.strip()
    if "://" not in address:
        address = "https://" + address
    if urllib.parse.urlsplit(address).scheme not in ("http", "https"):
        raise OSError("That is not a website.")
    ask = urllib.request.Request(urllib.parse.quote(address, safe="%/:=&?~#+!$,;'@()*[]"), headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0", "Accept": "text/html", "Accept-Language": "en;q=0.9, *;q=0.5"})
    try:
        with urllib.request.urlopen(ask, timeout=15) as answer:
            page = answer.read(MOST).decode(answer.headers.get_content_charset() or "utf-8", "replace")
    except (OSError, ValueError, LookupError) as error:
        code = getattr(error, "code", 0)
        raise OSError("This website only lets people in." if code in (401, 402, 403, 405, 406, 429, 503) else "There is nothing at that address." if code in (404, 410) else "The website does not answer.") from error
    found = find_recipe(page)
    if not found:
        raise OSError("There is no recipe on this page that we can read.")
    return found | {"link": address}


def look_for(words: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """By name, or by what you have: "eggs milk" finds everything with both. The names come first."""
    parts = [p.rstrip("s") for p in re.split(r"[,\s]+", words.lower()) if p]
    found = [(sum(p not in r["name"].lower() for p in parts), not r["star"], r["name"].lower(), r) for r in rows if all(p in " ".join((r["name"], *r["has"])).lower() for p in parts)]
    return [r for *_, r in sorted(found, key=lambda f: f[:3])]


class Got(QObject):
    done = pyqtSignal(object, str)


class Recipes(NebulaWindow):
    app_name, app_code = "Recipes", "\uec32"

    def __init__(self, rest: str = ""):
        super().__init__("Recipes", (980, 680), (720, 460))
        self.rows = read()
        self.id, self.share, self.step = 0, Fraction(1), 0
        self.done: set[int] = set()
        self.saved = read_json(art("recipes-look.json"), {})
        self.saved = self.saved if isinstance(self.saved, dict) else {}
        self.got = Got(self)
        self.got.done.connect(self._fetched)
        self.tools.addWidget(button("From a website...", self.ask_link, "", "Paste the address of a recipe"))
        self.tools.addWidget(button("New", lambda: self.edit(True), "", "Ctrl+N"))
        whole = QHBoxLayout()
        whole.setContentsMargins(14, 2, 14, 14)
        whole.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(6)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find, or what you have")
        self.find.setToolTip("Type a name, or what is in the fridge, like: eggs milk")
        self.find.textChanged.connect(lambda _: self.show_list())
        left.addWidget(self.find)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFixedWidth(236)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 4, 0)
        self.list.setSpacing(4)
        area.setWidget(holder)
        left.addWidget(area, 1)
        whole.addLayout(left)
        self.pages = QStackedWidget()
        self.one_, self.cook_, self.edit_, self.empty_ = QWidget(), QWidget(), QWidget(), QWidget()
        for page in (self.one_, self.cook_, self.edit_, self.empty_):
            self.pages.addWidget(page)
        self._build_edit()
        self._build_empty()
        for page in (self.one_, self.cook_):
            QVBoxLayout(page).setContentsMargins(0, 0, 0, 0)
        whole.addWidget(fill(self.pages), 1)
        self.body.addLayout(whole, 1)
        self.go(rest)

    def go(self, rest: str) -> None:
        self.rows = read()
        rest = rest.strip()
        if rest.lower().startswith(("http://", "https://")):
            self.load(rest)
        found = look_for(rest, self.rows) if rest else self.rows
        exact = next((r for r in self.rows if str(r["id"]) == rest), None)
        self.pick((exact or (found or self.rows or [{"id": 0}])[0])["id"])

    # ---- the list

    def one(self) -> dict[str, Any] | None:
        return next((r for r in self.rows if r["id"] == self.id), None)

    def show_list(self) -> None:
        while item := self.list.takeAt(0):
            if made := item.widget():
                made.hide()
                made.deleteLater()
        found = look_for(self.find.text(), self.rows)
        for one in found:
            facts = "  ".join(p for p in (f"{one['minutes']} min" if one["minutes"] else "", "\u2605" if one["star"] else "") if p)
            made = button(one["name"][:27] + (f"\n{facts}" if facts else ""), lambda key=one["id"]: self.pick(key), "nav")
            made.setMinimumHeight(46 if facts else 34)
            mark(made, one["id"] == self.id)
            self.list.addWidget(made)
        if not found and self.rows:
            self.list.addWidget(label("Nothing with that in it", "dim", True))
        self.list.addStretch(1)

    def pick(self, key: int) -> None:
        self.id, self.share, self.step, self.done = key, Fraction(1), 0, set()
        self.show_list()
        self.show_one()

    def _way(self) -> str:
        return str(self.saved.get("way") or "")

    # ---- one recipe

    @staticmethod
    def _bare(page: QWidget) -> QVBoxLayout:
        room: Any = page.layout()

        def empty(part: Any) -> None:
            while item := part.takeAt(0):
                if made := item.widget():
                    made.hide()
                    made.deleteLater()
                elif item.layout():
                    empty(item.layout())

        empty(room)
        return room

    def show_one(self) -> None:
        one = self.one()
        if not one:
            self.pages.setCurrentWidget(self.empty_)
            return
        room = self._bare(self.one_)
        room.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(4)
        head.addWidget(label(one["name"], "h1", True), 1)
        head.addWidget(star := button("\ue734", self.star, "tool", "One of my favorites"), 0, Qt.AlignmentFlag.AlignTop)
        mark(star, one["star"])
        for sign, action, tip in (("\ue70f", lambda: self.edit(False), "Change it"), ("\ue8c8", self.copy, "Copy it as text"), ("\ue74d", self.drop, "Delete it")):
            head.addWidget(button(sign, action, "tool", tip), 0, Qt.AlignmentFlag.AlignTop)
        room.addLayout(head)
        line = QHBoxLayout()
        line.setSpacing(6)
        serves = one["serves"] * self.share
        line.addWidget(button("\u2212", lambda: self.people(-1), "", "For one less"))
        line.addWidget(label(f"for {nice(serves)}", "big"))
        line.addWidget(button("+", lambda: self.people(1), "", "For one more"))
        if one["minutes"]:
            line.addSpacing(10)
            line.addWidget(label(f"{one['minutes']} min" if one["minutes"] < 120 else f"{one['minutes'] // 60} h {one['minutes'] % 60} min", "dim"))
        line.addStretch(1)
        way = Combo()
        for name, code in WAYS:
            way.addItem(name, code)
        way.setCurrentIndex(max(0, way.findData(self._way())))
        way.currentIndexChanged.connect(lambda _: self._set_way(way.currentData()))
        line.addWidget(way)
        room.addLayout(line)
        area = QScrollArea()
        area.setWidgetResizable(True)
        holder = QWidget()
        inside = QVBoxLayout(holder)
        inside.setContentsMargins(0, 0, 8, 0)
        inside.setSpacing(10)
        card = QFrame()
        card.setObjectName("card")
        rows = QVBoxLayout(card)
        rows.setContentsMargins(16, 12, 16, 12)
        rows.setSpacing(7)
        rows.addWidget(label("You need", "h2"))
        self.checks: list[tuple[QCheckBox, str]] = []
        for index, text in enumerate(one["has"]):
            text = scaled(text, self.share, self._way())
            if text.endswith(":"):  # "For the sauce:"
                rows.addWidget(label(text, "title", True))
                continue
            box = QCheckBox(text.replace("&", "&&"))
            box.setToolTip("Tick what you have. The rest can go on your to-do list.")
            box.setChecked(index in self.done)
            box.toggled.connect(lambda on, index=index: self.done.add(index) if on else self.done.discard(index))
            self.checks.append((box, text))
            rows.addWidget(box)
        inside.addWidget(card)
        card = QFrame()
        card.setObjectName("card")
        rows = QVBoxLayout(card)
        rows.setContentsMargins(16, 12, 16, 14)
        rows.setSpacing(9)
        rows.addWidget(label("How it goes", "h2"))
        for index, text in enumerate(one["steps"]):
            row = QHBoxLayout()
            row.setSpacing(12)
            number = label(str(index + 1), "icon")
            number.setFixedWidth(20)
            row.addWidget(number, 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(label(warm(text, self._way()), "", True), 1)
            rows.addLayout(row)
        if not one["steps"]:
            rows.addWidget(label("No steps are written down.", "dim"))
        inside.addWidget(card)
        inside.addStretch(1)
        area.setWidget(holder)
        room.addWidget(area, 1)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        if one["link"]:
            foot.addWidget(button("Its website", lambda: win.open_it(one["link"]), "", one["link"]))
        foot.addStretch(1)
        foot.addWidget(button("Put the rest on my to-do list", self.shop, "", "Everything that is not ticked"))
        cook = button("Start cooking", self.cook, "main")
        cook.setEnabled(bool(one["steps"]))
        foot.addWidget(cook)
        room.addLayout(foot)
        self.pages.setCurrentWidget(self.one_)

    def people(self, by: int) -> None:
        if one := self.one():
            now = max(1, min(500, int(one["serves"] * self.share) + by))
            self.share = Fraction(now, one["serves"])
            self.show_one()

    def _set_way(self, way: str) -> None:
        self.saved["way"] = way
        write_json(art("recipes-look.json"), self.saved)
        self.show_one()

    def star(self) -> None:
        if one := self.one():
            one["star"] = not one["star"]
            write(self.rows)
            self.show_list()
            self.show_one()

    def shop(self) -> None:
        from datetime import datetime

        from nebula_apps import todos

        missing = [text for box, text in self.checks if not box.isChecked()]
        if not missing:
            toast(self, "You have everything")
            return

        def work(tasks: list[dict[str, Any]]) -> None:
            key, there = max(int(time.time() * 1000), max((t["id"] for t in tasks if isinstance(t.get("id"), int)), default=0)), {t.get("title") for t in tasks if not t.get("completed")}
            order = max((int(t.get("order") or 0) for t in tasks), default=-1)
            new = [{"id": key + n + 1, "title": text[:100], "description": "", "category": "default", "created_at": datetime.now().isoformat(), "completed": False, "order": order + n + 1, "due": "", "star": False} for n, text in enumerate(missing) if text[:100] not in there]
            tasks[:0] = new

        todos.change(work)
        toast(self, f"{len(missing)} thing{'' if len(missing) == 1 else 's'} on your to-do list")

    def copy(self) -> None:
        if (one := self.one()) and (board := QApplication.clipboard()):
            has = "\n".join("- " + scaled(t, self.share, self._way()) for t in one["has"])
            steps = "\n".join(f"{n}. {warm(t, self._way())}" for n, t in enumerate(one["steps"], 1))
            board.setText(f"{one['name']} (for {nice(one['serves'] * self.share)})\n\n{has}\n\n{steps}" + (f"\n\n{one['link']}" if one["link"] else ""))
            toast(self, "Copied")

    def drop(self) -> None:
        def go() -> None:
            self.rows = [r for r in self.rows if r["id"] != self.id]
            write(self.rows)
            self.pick(self.rows[0]["id"] if self.rows else 0)

        if one := self.one():
            Ask(self, f"Delete {one['name']}?", "", [("Delete", go), ("Cancel", None)])

    # ---- cooking

    def cook(self) -> None:
        self.step = 0
        self.show_step()

    def show_step(self) -> None:
        one = self.one()
        if not one:
            return
        room = self._bare(self.cook_)
        many = len(one["steps"])
        text = warm(one["steps"][self.step], self._way())
        room.addWidget(label(f"{one['name']}    Step {self.step + 1} of {many}", "dim"))
        room.addStretch(1)
        words = label(text, "", True)
        words.setStyleSheet(f"font-size: {30 if len(text) < 160 else 24 if len(text) < 320 else 19}px;")
        room.addWidget(words)
        if times := waits(text):
            line = QHBoxLayout()
            line.setSpacing(8)
            for name, seconds in times:
                line.addWidget(button(f"Timer for {name}", lambda name=name, seconds=seconds: self._timer(name, seconds, one["name"])))
            line.addStretch(1)
            room.addSpacing(14)
            room.addLayout(line)
        room.addStretch(1)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        foot.addWidget(button("The whole recipe", self.show_one))
        foot.addStretch(1)
        back = button("Back", lambda: self.turn(-1))
        back.setEnabled(self.step > 0)
        foot.addWidget(back)
        foot.addWidget(button("Next" if self.step + 1 < many else "Done", lambda: self.turn(1), "main", "Space, or an arrow key"))
        room.addLayout(foot)
        self.pages.setCurrentWidget(self.cook_)
        self.setFocus()

    def turn(self, by: int) -> None:
        if one := self.one():
            if self.step + by >= len(one["steps"]):
                self.show_one()
                toast(self, "Enjoy it")
            elif self.step + by >= 0:
                self.step += by
                self.show_step()

    def _timer(self, name: str, seconds: int, dish: str) -> None:
        from nebula_apps import extras

        extras.add_reminder(time.time() + seconds, f"{dish}: the {name} of step {self.step + 1} are over")
        toast(self, f"I will tell you in {name}")

    # ---- new ones

    def _build_empty(self) -> None:
        room = QVBoxLayout(self.empty_)
        room.setSpacing(10)
        room.addStretch(1)
        for text, kind in (("Your recipes, all in one place", "h1"), ("Paste the address of a recipe website, and only the recipe itself is taken over. Or type in your own.", "")):
            line = label(text, kind, True)
            line.setAlignment(Qt.AlignmentFlag.AlignCenter)
            room.addWidget(line)
        line = QHBoxLayout()
        line.setSpacing(8)
        line.addStretch(1)
        line.addWidget(button("From a website...", self.ask_link, "main"))
        line.addWidget(button("Type one in", lambda: self.edit(True)))
        line.addWidget(button("Add three simple ones", self._start_with))
        line.addStretch(1)
        room.addLayout(line)
        room.addStretch(2)

    def _start_with(self) -> None:
        for one in reversed(START):
            add(one)
        self.go("")

    def ask_link(self) -> None:
        board = QApplication.clipboard()
        text = board.text().strip() if board else ""
        Ask(self, "The address of the recipe", "Works with many recipe websites.", [("Get it", self.load), ("Cancel", lambda *_: None)], text if re.match(r"https?://\S+$", text) else "")

    def load(self, address: str) -> None:
        if not address.strip():
            return
        toast(self, "One moment...")

        def run() -> None:
            try:
                found, wrong = fetch(address), ""
            except OSError as error:
                found, wrong = None, str(error)
            try:
                self.got.done.emit(found, wrong)
            except RuntimeError:
                pass  # the window is closed

        win.in_background(run)

    def _fetched(self, found: dict[str, Any] | None, wrong: str) -> None:
        if not found:
            Ask(self, wrong, "There is another way. Open the page, press Ctrl+A and then Ctrl+C, and come back here.", [("Take what I copied", self.take_copied), ("Cancel", None)])
            return
        old = next((r for r in read() if r["link"] == found["link"]), None)
        self.go(str(old["id"] if old else add(found)))

    def take_copied(self) -> None:
        board = QApplication.clipboard()
        found = read_text(board.text()) if board else None
        if found:
            self.go(str(add(found)))
            toast(self, "Have a look if everything is right. The pencil changes it")
        else:
            Ask(self, "There is no recipe in what you copied", "It needs a line that says Ingredients and one that says Instructions, Directions or Method.", [("Try again", self.take_copied), ("Type it in", lambda: self.edit(True)), ("Cancel", None)])

    def _build_edit(self) -> None:
        room = QVBoxLayout(self.edit_)
        room.setContentsMargins(0, 0, 0, 0)
        room.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.name, self.serves, self.minutes = QLineEdit(), QLineEdit(), QLineEdit()
        self.name.setPlaceholderText("Name")
        self.serves.setFixedWidth(64)
        self.minutes.setFixedWidth(64)
        top.addWidget(self.name, 1)
        for text, field in (("For", self.serves), ("Minutes", self.minutes)):
            top.addWidget(label(text, "dim"))
            top.addWidget(field)
        room.addLayout(top)
        self.has, self.steps = QPlainTextEdit(), QPlainTextEdit()
        self.has.setPlaceholderText("What you need, each on a line, like:\n200 g flour\n1 1/2 cups milk")
        self.steps.setPlaceholderText("How it goes, each step on a line")
        both = QHBoxLayout()
        both.setSpacing(8)
        both.addWidget(self.has, 2)
        both.addWidget(self.steps, 3)
        room.addLayout(both, 1)
        foot = QHBoxLayout()
        foot.setSpacing(6)
        foot.addStretch(1)
        foot.addWidget(button("Cancel", self.show_one))
        foot.addWidget(button("Save", self.keep, "main", "Ctrl+S"))
        room.addLayout(foot)

    def edit(self, new: bool) -> None:
        one = None if new else self.one()
        self.changing = one["id"] if one else 0
        self.name.setText(one["name"] if one else "")
        self.serves.setText(str(one["serves"]) if one else "4")
        self.minutes.setText(str(one["minutes"] or "") if one else "")
        self.has.setPlainText("\n".join(one["has"]) if one else "")
        self.steps.setPlainText("\n".join(one["steps"]) if one else "")
        self.pages.setCurrentWidget(self.edit_)
        self.name.setFocus()

    def keep(self) -> None:
        def number(field: QLineEdit, other: int) -> int:
            got = re.search(r"\d{1,5}", field.text())
            return int(got[0]) if got else other

        lines = {k: [t.strip() for t in box.toPlainText().splitlines() if t.strip()] for k, box in (("has", self.has), ("steps", self.steps))}
        new = {"name": self.name.text().strip(), "serves": max(1, number(self.serves, 4)), "minutes": number(self.minutes, 0), **lines}
        if not new["name"] and not lines["has"]:
            toast(self, "It needs a name")
            return
        new["name"] = new["name"] or "Recipe"
        if self.changing:
            write([_tidy({**r, **new}) or r if r["id"] == self.changing else r for r in read()])
            self.go(str(self.changing))
        else:
            self.go(str(add(new)))

    def keyPressEvent(self, a0: Any) -> None:
        K, ctrl = Qt.Key, bool(a0.modifiers() & Qt.KeyboardModifier.ControlModifier)
        page = self.pages.currentWidget()
        if ctrl and a0.key() == K.Key_N:
            self.edit(True)
        elif ctrl and a0.key() == K.Key_S and page is self.edit_:
            self.keep()
        elif page is self.cook_ and a0.key() in (K.Key_Space, K.Key_Right, K.Key_Left):
            self.turn(-1 if a0.key() == K.Key_Left else 1)
        elif a0.key() == K.Key_Escape and page in (self.cook_, self.edit_):
            self.show_one()
        else:
            super().keyPressEvent(a0)
