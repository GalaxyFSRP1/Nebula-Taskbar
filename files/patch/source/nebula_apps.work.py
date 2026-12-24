"""Work you get paid for: a clock for each client, what you earned, and invoices as PDF."""

import html
import os
import re
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from PyQt6.QtCore import QLocale, QMarginsF, QSizeF, Qt, QTimer
from PyQt6.QtGui import QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLineEdit, QMenu, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import money, win
from nebula_apps.look import TEXT, Ask, NebulaWindow, art, button, label, look, mark, read_json, style, toast, write_json


def path() -> str:
    return art("work.json")


def read() -> dict[str, Any]:
    saved = read_json(path(), {})
    saved = saved if isinstance(saved, dict) else {}

    def rows(name: str, *need: str) -> list[dict[str, Any]]:
        return [r for r in saved.get(name) or [] if isinstance(r, dict) and all(r.get(k) not in (None, "") for k in need)]

    now = saved.get("running")
    return {
        "clients": [c for c in rows("clients", "id", "name") if isinstance(c.get("rate"), int)],
        "times": [t for t in rows("times", "id", "client") if isinstance(t.get("start"), (int, float)) and isinstance(t.get("end"), (int, float))],
        "bills": [b for b in rows("bills", "id", "client", "day") if isinstance(b.get("cents"), int)],
        "running": now if isinstance(now, dict) and now.get("client") and isinstance(now.get("start"), (int, float)) else None,
        "me": str(saved.get("me") or ""),
        "pay": str(saved.get("pay") or ""),
        "tax": saved.get("tax") if isinstance(saved.get("tax"), (int, float)) else 0,
        "days": saved.get("days") if isinstance(saved.get("days"), int) else 14,
        "next": saved.get("next") if isinstance(saved.get("next"), int) else 1,
    }


def change(job: Callable[[dict[str, Any]], Any]) -> None:
    saved = read()
    job(saved)
    write_json(path(), saved)


def client(saved: dict[str, Any], key: Any) -> dict[str, Any]:
    return next((c for c in saved["clients"] if c["id"] == key), {"id": key, "name": "Someone", "rate": 0, "where": ""})


def worth(saved: dict[str, Any], one: dict[str, Any]) -> int:
    """In cents. A time keeps the rate it was made with."""
    rate = one.get("rate")
    return round((one["end"] - one["start"]) / 3600 * (rate if isinstance(rate, int) else client(saved, one["client"])["rate"]))


def long(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"{minutes // 60}:{minutes % 60:02d} h"


def start(key: Any, what: str = "") -> None:
    stop()
    change(lambda s: s.update(running={"client": key, "start": time.time(), "what": what}))


def stop() -> dict[str, Any] | None:
    """Ends what is running. Less than half a minute was a wrong click."""
    kept: list[dict[str, Any]] = []

    def job(saved: dict[str, Any]) -> None:
        now, saved["running"] = saved["running"], None
        if now and time.time() - now["start"] >= 30:
            kept.append({"id": money.new_id(saved["times"]), "client": now["client"], "start": now["start"], "end": time.time(), "what": str(now.get("what") or ""), "rate": client(saved, now["client"])["rate"], "bill": 0})
            saved["times"].insert(0, kept[0])

    change(job)
    return kept[0] if kept else None


def earned(saved: dict[str, Any], since: float) -> int:
    made = sum(worth(saved, t) for t in saved["times"] if t["start"] >= since)
    if (now := saved["running"]) and now["start"] >= since:
        made += round((time.time() - now["start"]) / 3600 * client(saved, now["client"])["rate"])
    return made


def moment(day: date) -> float:
    return datetime.combine(day, datetime.min.time()).timestamp()


def spent(text: str) -> float:
    """Seconds from 1:30, 1.5, 1,5 h, 90 min or 2h 15m."""
    text = text.strip().lower().replace(",", ".")
    if found := re.fullmatch(r"(\d{1,3}):(\d\d)", text):
        return int(found[1]) * 3600 + int(found[2]) * 60
    if found := re.fullmatch(r"(?:(\d+(?:\.\d+)?) ?h(?:ours?)?)? ?(?:(\d+) ?m(?:in(?:utes?)?)?)?", text):
        if found[1] or found[2]:
            return float(found[1] or 0) * 3600 + int(found[2] or 0) * 60
    return float(text) * 3600


# ------------------------------------------------ the invoice


def invoice(saved: dict[str, Any], who: dict[str, Any], times: list[dict[str, Any]], bill: int, sign: str) -> tuple[str, int]:
    """The page as HTML, and what it adds up to."""
    locale = QLocale.system()

    def day(when: date) -> str:
        return f"{when.day} {locale.monthName(when.month)} {when.year}"

    def text(words: Any) -> str:
        return html.escape(str(words or "").strip()).replace("\n", "<br>")

    groups: dict[tuple[str, int], float] = {}
    for one in times:
        key = (str(one.get("what") or "").strip() or "Work", one["rate"] if isinstance(one.get("rate"), int) else who["rate"])
        groups[key] = groups.get(key, 0) + one["end"] - one["start"]
    rows, total = "", 0
    for (what, rate), seconds in groups.items():
        hours = round(seconds / 3600, 2)
        cents = round(hours * rate)
        total += cents
        rows += f"<tr><td>{text(what)}</td><td align='right'>{hours:.2f}</td><td align='right'>{text(money.show(rate, sign))}</td><td align='right'>{text(money.show(cents, sign))}</td></tr>"
    tax = round(total * float(saved["tax"]) / 100)
    today = date.today()
    a = look.colors[1]
    mine = text(saved["me"]).split("<br>", 1)
    return (
        f"""<html><head><style>body {{ font-family: 'Nebula UI'; font-size: 10pt; color: #1c2030; }} th {{ color: #6a7088; font-weight: normal; }} .soft {{ color: #6a7088; }}</style></head><body>
<table width='100%'><tr><td><span style='font-size: 24pt; font-weight: 700; color: {a};'>Invoice</span><br><span class='soft'>Number {bill:04d}</span></td>
<td align='right'><b>{mine[0]}</b>{'<br>' + mine[1] if len(mine) > 1 else ''}</td></tr></table><br><br>
<table width='100%'><tr><td><span class='soft'>For</span><br><b>{text(who['name'])}</b>{'<br>' + text(who.get('where')) if who.get('where') else ''}</td>
<td align='right'><span class='soft'>Date</span> &nbsp; {day(today)}<br><span class='soft'>Please pay by</span> &nbsp; {day(today + timedelta(saved['days']))}</td></tr></table><br><br>
<table width='100%' cellpadding='7' cellspacing='0' style='border-collapse: collapse;'><tr bgcolor='#f0f1f8'><th align='left'>What</th><th align='right'>Hours</th><th align='right'>Per hour</th><th align='right'>Amount</th></tr>{rows}
{f"<tr><td></td><td></td><td align='right' class='soft'>Without tax</td><td align='right'>{text(money.show(total, sign))}</td></tr><tr><td></td><td></td><td align='right' class='soft'>Tax {saved['tax']:g}%</td><td align='right'>{text(money.show(tax, sign))}</td></tr>" if tax else ''}
<tr bgcolor='#f0f1f8'><td></td><td></td><td align='right'><b>Total</b></td><td align='right'><b style='font-size: 13pt;'>{text(money.show(total + tax, sign))}</b></td></tr></table><br><br>
{'<span class="soft">How to pay</span><br>' + text(saved['pay']) + '<br><br>' if saved['pay'] else ''}<span class='soft'>Thank you.</span></body></html>""",
        total + tax,
    )


def make_pdf(page: str, file: str, title: str) -> bool:
    os.makedirs(os.path.dirname(file), exist_ok=True)
    pdf = QPdfWriter(file)
    pdf.setTitle(title)
    pdf.setResolution(96)
    letter = QLocale.system().measurementSystem() == QLocale.MeasurementSystem.ImperialUSSystem
    pdf.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.Letter if letter else QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait, QMarginsF(18, 18, 18, 18), QPageLayout.Unit.Millimeter))
    made = QTextDocument()
    made.setDefaultFont(QFont("Nebula UI", 10))
    made.documentLayout().setPaintDevice(pdf)
    made.setDocumentMargin(0)
    made.setPageSize(QSizeF(pdf.width(), pdf.height()))
    made.setHtml(page)
    made.print(pdf)
    del pdf
    return os.path.exists(file) and os.path.getsize(file) > 500


class Work(NebulaWindow):
    app_name, app_code = "Work", "\ue823"
    VIEWS = {"clock": "The clock", "times": "Times", "bills": "Invoices", "me": "About you"}

    def __init__(self, rest: str = ""):
        super().__init__("Work", (840, 700), (680, 460))
        self.view, self.stamp, self.sign = "clock", None, "$"
        self.fields: dict[str, Any] = {}
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 8, 12)
        room.setSpacing(9)
        views = QHBoxLayout()
        views.setSpacing(3)
        self.views = {}
        for key, name in self.VIEWS.items():
            self.views[key] = button(name, lambda key=key: self.show_view(key), "nav")
            views.addWidget(self.views[key])
        views.addStretch(1)
        views.addWidget(button("New client", self._new, "main"))
        room.addLayout(views)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        room.addWidget(self.area, 1)
        self.body.addLayout(room, 1)
        self.clock: Any = None
        self.beat = QTimer(self)
        self.beat.setInterval(1000)
        self.beat.timeout.connect(self._tick)
        self.beat.start()
        self.go(rest)

    def go(self, rest: str) -> None:
        self.show_view(rest if rest in self.VIEWS else "clock")

    def _now(self) -> Any:
        try:
            facts = os.stat(path())
            return facts.st_mtime_ns, facts.st_size
        except OSError:
            return None

    def _tick(self) -> None:
        if self.view != "me" and self._now() != self.stamp:
            self.show_view(self.view)
        elif self.clock and (now := self.saved["running"]):
            gone = time.time() - now["start"]
            self.clock.setText(f"{int(gone // 3600)}:{int(gone % 3600 // 60):02d}:{int(gone % 60):02d}")
            self.made.setText(money.show(round(gone / 3600 * client(self.saved, now["client"])["rate"]), self.sign))

    def show_view(self, view: str) -> None:
        if self.view == "me" and self.fields:
            self._keep()
        self.view, self.stamp, self.saved, self.clock, self.fields = view, self._now(), read(), None, {}
        self.sign = money.read()["sign"]
        for key, part in self.views.items():
            mark(part, key == view)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 8, 0)
        self.list.setSpacing(7)
        {"clock": self._clock, "times": self._times, "bills": self._bills, "me": self._me}[view]()
        self.list.addStretch(1)
        self.area.setWidget(holder)
        self._tick() if self.clock else None

    def _box(self, name: str = "card") -> QHBoxLayout:
        box = QFrame()
        box.setObjectName(name)
        inside = QHBoxLayout(box)
        inside.setContentsMargins(14, 9, 10, 9)
        inside.setSpacing(10)
        self.list.addWidget(box)
        return inside

    @staticmethod
    def _words(title: str, more: str, size: int = 15) -> QVBoxLayout:
        words = QVBoxLayout()
        words.setSpacing(0)
        name = label(title, "title", True)
        name.setStyleSheet(f"font-size: {size}px; font-weight: 700;")
        words.addWidget(name)
        words.addWidget(label(more, "dim", True))
        return words

    def _clock(self) -> None:
        saved, today = self.saved, date.today()
        line = QHBoxLayout()
        line.setSpacing(8)
        open_ = sum(worth(saved, t) for t in saved["times"] if not t.get("bill"))
        for name, cents in (("Today", earned(saved, moment(today))), ("This week", earned(saved, moment(today - timedelta(today.weekday())))), ("This month", earned(saved, moment(today.replace(day=1)))), ("Not on an invoice yet", open_)):
            box = QFrame()
            box.setObjectName("card")
            inside = self._words(money.show(cents, self.sign), name, 20)
            inside.setContentsMargins(14, 9, 14, 9)
            box.setLayout(inside)
            line.addWidget(box, 1)
        self.list.addLayout(line)
        now = saved["running"]
        if now:
            inside = self._box()
            self.clock = label("0:00:00", "big")
            self.clock.setStyleSheet(f"font-family: 'Nebula Display'; font-size: 34px; font-weight: 800; color: {look.colors[0]};")
            inside.addWidget(self.clock)
            inside.addLayout(self._words(client(saved, now["client"])["name"], str(now.get("what") or "Click What to say what you do")), 1)
            self.made = label("", "big")
            inside.addWidget(self.made)
            inside.addWidget(button("What", lambda: Ask(self, "What are you doing?", "It goes on the invoice.", [("Save", self._say), ("Cancel", None)], str(now.get("what") or ""))))
            inside.addWidget(button("Stop", self._stop, "main"))
        for one in saved["clients"]:
            inside = self._box("tile")
            done = [t for t in saved["times"] if t["client"] == one["id"] and not t.get("bill")]
            inside.addLayout(self._words(one["name"], f"{money.show(one['rate'], self.sign)} an hour" + (f",  {long(sum(t['end'] - t['start'] for t in done))} open: {money.show(sum(worth(saved, t) for t in done), self.sign)}" if done else "")), 1)
            if not now or now["client"] != one["id"]:
                inside.addWidget(button("Start", lambda one=one: (start(one["id"]), self.show_view("clock")), "main" if not now else ""))
            if done:
                inside.addWidget(button("Invoice", lambda one=one: self._bill(one), "", "Makes a PDF of all that is open"))
            inside.addWidget(button("\ue712", lambda one=one: self._menu(one), "tool", "More"))
        if not saved["clients"]:
            inside = self._box()
            inside.addLayout(self._words("Who do you work for?", "Add a client and what you get for an hour. Then press Start when you begin, and make an invoice from it when you are done."), 1)
            inside.addWidget(button("New client", self._new, "main"))

    def _export(self) -> None:
        import csv

        file, _ = QFileDialog.getSaveFileName(self, "Save your times", os.path.join(win.known_folder("Documents"), f"Times {date.today().isoformat()}.csv"), "Table (*.csv)")
        if not file:
            return
        try:
            with open(file, "w", newline="", encoding="utf-8-sig") as opened:  # with the mark that Excel looks for
                table = csv.writer(opened)
                table.writerow(("Day", "From", "To", "Hours", "Client", "What", "Earned", "Invoice"))
                for one in self.saved["times"]:
                    a, b = datetime.fromtimestamp(one["start"]), datetime.fromtimestamp(one["end"])
                    # A = in front would be a formula in Excel
                    name, what = ("'" + t if t[:1] in tuple("=+-@") else t for t in (client(self.saved, one["client"])["name"], str(one.get("what") or "")))
                    table.writerow((a.date().isoformat(), f"{a:%H:%M}", f"{b:%H:%M}", f"{(one['end'] - one['start']) / 3600:.2f}", name, what, f"{worth(self.saved, one) / 100:.2f}", one.get("bill") or ""))
            toast(self, "Saved")
        except OSError:
            toast(self, "It could not be saved there")

    def _times(self) -> None:
        if self.saved["times"]:
            top = QHBoxLayout()
            week = time.time() - 7 * 86400
            top.addWidget(label(f"{long(sum(t['end'] - t['start'] for t in self.saved['times'] if t['start'] > week))} in the last 7 days", "dim"))
            top.addStretch(1)
            top.addWidget(button("Save as a table", self._export, "", "For Excel or your taxes"))
            holder = QWidget()
            holder.setLayout(top)
            self.list.addWidget(holder)
        for one in self.saved["times"][:300]:
            began = datetime.fromtimestamp(one["start"])
            inside = self._box("tile")
            inside.addLayout(self._words(str(one.get("what") or "Work"), f"{client(self.saved, one['client'])['name']},  {money.Money._day(began.date().isoformat())} at {began:%H:%M}" + (f",  invoice {one['bill']:04d}" if one.get("bill") else "")), 1)
            inside.addWidget(label(long(one["end"] - one["start"]), "title"))
            inside.addWidget(label(money.show(worth(self.saved, one), self.sign), "title"))
            if not one.get("bill"):
                inside.addWidget(button("\ue712", lambda one=one: self._time_menu(one), "tool", "More"))
        if not self.saved["times"]:
            self.list.addWidget(label("No times yet. Start the clock, or add some by hand from the menu of a client.", "dim"))

    def _bills(self) -> None:
        for one in self.saved["bills"]:
            inside = self._box("tile")
            late = not one.get("paid") and one.get("due", "9") < date.today().isoformat()
            inside.addLayout(self._words(f"{one['id']:04d}   {client(self.saved, one['client'])['name']}", ("Paid" if one.get("paid") else "Late since " + one["due"] if late else "Pay by " + str(one.get("due"))) + f",  from {one['day']}"), 1)
            much = label(money.show(one["cents"], self.sign), "title")
            much.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {'#39d58a' if one.get('paid') else '#ff7a8a' if late else TEXT};")
            inside.addWidget(much)
            if not one.get("paid"):
                inside.addWidget(button("They paid", lambda one=one: self._paid(one), "main", "Writes it into Money too"))
            if os.path.exists(str(one.get("file"))):
                inside.addWidget(button("Open", lambda one=one: win.open_it(one["file"])))
            inside.addWidget(button("\ue74d", lambda one=one: Ask(self, "Remove this invoice?", "Its times are open again. The PDF stays in its folder.", [("Remove", lambda: self._unbill(one)), ("Cancel", None)]), "tool", "Remove"))
        if not self.saved["bills"]:
            self.list.addWidget(label("No invoices yet. Click Invoice next to a client with open times.", "dim"))

    def _me(self) -> None:
        for key, name, hint, tall in (("me", "Your name and address", "The first line is printed bold", 92), ("pay", "How to pay you", "Your bank details, PayPal or a link", 74)):
            inside = self._box()
            words = QVBoxLayout()
            words.addWidget(label(f"{name}.  {hint}.", "dim"))
            field = QPlainTextEdit(self.saved[key])
            field.setFixedHeight(tall)
            words.addWidget(field)
            inside.addLayout(words, 1)
            self.fields[key] = field
        inside = self._box()
        for key, name in (("tax", "Tax in %"), ("days", "Days to pay"), ("next", "Number of the next invoice")):
            words = QVBoxLayout()
            words.addWidget(label(name, "dim"))
            field = QLineEdit(f"{self.saved[key]:g}")
            words.addWidget(field)
            inside.addLayout(words, 1)
            self.fields[key] = field
        line = QHBoxLayout()
        line.addWidget(label("It all stays on this PC. Ask someone who knows the rules of your country what an invoice needs there.", "dim", True), 1)
        line.addWidget(button("Save", lambda: (self._keep(), toast(self, "Saved")), "main"))
        self.list.addLayout(line)

    # ---- changing something

    def _keep(self) -> None:
        new: dict[str, Any] = {k: self.fields[k].toPlainText()[:600] for k in ("me", "pay")}
        for key, low, high in (("tax", 0, 50), ("days", 0, 365), ("next", 1, 999999)):
            try:
                value = float(self.fields[key].text().replace(",", ".").strip(" %"))
                new[key] = min(high, max(low, value if key == "tax" else int(value)))
            except ValueError:
                pass
        change(lambda s: s.update(new))

    def closeEvent(self, a0: Any) -> None:
        if self.view == "me" and self.fields:
            self._keep()
        super().closeEvent(a0)

    def _say(self, text: str) -> None:
        change(lambda s: s["running"] and s["running"].update(what=text.strip()[:120]))
        self.show_view("clock")

    def _stop(self) -> None:
        if not stop():
            toast(self, "That was less than half a minute, so it is not kept")
        self.show_view("clock")

    def _new(self) -> None:
        def named(text: str) -> None:
            if text.strip():
                self._rate(lambda cents: (change(lambda s: s["clients"].append({"id": money.new_id(s["clients"]), "name": text.strip()[:80], "rate": cents, "where": ""})), self.show_view("clock")))

        Ask(self, "Who is it?", "A person, a company or a project.", [("Next", named), ("Cancel", None)], "")

    def _rate(self, done: Callable[[int], Any], now: int = 0) -> None:
        def answer(text: str) -> None:
            try:
                done(money.number(text))
            except ValueError:
                toast(self, "That is not an amount")

        QTimer.singleShot(0, lambda: Ask(self, "What do you get for an hour?", "", [("Save", answer), ("Cancel", None)], f"{now / 100:.2f}" if now else ""))

    def _menu(self, one: dict[str, Any]) -> None:
        def update(**new: Any) -> None:
            change(lambda s: [c.update(new) for c in s["clients"] if c["id"] == one["id"]])
            self.show_view("clock")

        def by_hand(text: str) -> None:
            try:
                seconds = spent(text)
                if not 60 <= seconds <= 86400 * 7:
                    raise ValueError
            except ValueError:
                toast(self, "Try 1:30, 1.5 or 90 min")
                return
            now = time.time()
            change(lambda s: s["times"].insert(0, {"id": money.new_id(s["times"]), "client": one["id"], "start": now - seconds, "end": now, "what": "", "rate": one["rate"], "bill": 0}))
            self.show_view("times")

        def remove() -> None:
            change(lambda s: s.update(clients=[c for c in s["clients"] if c["id"] != one["id"]], times=[t for t in s["times"] if t["client"] != one["id"] or t.get("bill")], running=None if (s["running"] or {}).get("client") == one["id"] else s["running"]))
            self.show_view("clock")

        menu = QMenu(self)
        menu.setStyleSheet(style())
        menu.addAction("Add time by hand...", lambda: Ask(self, "How long?", "Like 1:30, 1.5 or 90 min.", [("Add", by_hand), ("Cancel", None)], ""))
        menu.addAction("Another price...", lambda: self._rate(lambda cents: update(rate=cents), one["rate"]))
        menu.addAction("Another name...", lambda: Ask(self, "Another name", "", [("Save", lambda text: text.strip() and update(name=text.strip()[:80])), ("Cancel", None)], one["name"]))
        menu.addAction("Address for the invoice...", lambda: Ask(self, "Address", "With commas between the lines.", [("Save", lambda text: update(where=re.sub(r"\s*,\s*", "\n", text.strip())[:300])), ("Cancel", None)], str(one.get("where") or "").replace("\n", ", ")))
        menu.addSeparator()
        menu.addAction("Remove", lambda: Ask(self, f"Remove {one['name']}?", "Times that are on no invoice are gone then too.", [("Remove", remove), ("Cancel", None)]))
        menu.exec(self.cursor().pos())

    def _time_menu(self, one: dict[str, Any]) -> None:
        def update(**new: Any) -> None:
            change(lambda s: [t.update(new) for t in s["times"] if t["id"] == one["id"]])
            self.show_view("times")

        def longer(text: str) -> None:
            try:
                update(end=one["start"] + min(86400 * 7, max(60, spent(text))))
            except ValueError:
                toast(self, "Try 1:30, 1.5 or 90 min")

        menu = QMenu(self)
        menu.setStyleSheet(style())
        menu.addAction("What was it?", lambda: Ask(self, "What was it?", "It goes on the invoice.", [("Save", lambda text: update(what=text.strip()[:120])), ("Cancel", None)], str(one.get("what") or "")))
        menu.addAction("How long was it?", lambda: Ask(self, "How long was it?", "Like 1:30, 1.5 or 90 min.", [("Save", longer), ("Cancel", None)], long(one["end"] - one["start"])[:-2]))
        menu.addSeparator()
        menu.addAction("Remove it", lambda: (change(lambda s: s.update(times=[t for t in s["times"] if t["id"] != one["id"]])), self.show_view("times")))
        menu.exec(self.cursor().pos())

    def _bill(self, who: dict[str, Any]) -> None:
        saved = read()
        if not saved["me"].strip():
            self.show_view("me")
            toast(self, "First your name, so that they know who it is from")
            return
        times = [t for t in saved["times"] if t["client"] == who["id"] and not t.get("bill")][::-1]
        if not times:
            return
        bill = max(saved["next"], max((b["id"] for b in saved["bills"] if isinstance(b["id"], int)), default=0) + 1)
        page, cents = invoice(saved, client(saved, who["id"]), times, bill, self.sign)
        name = re.sub(r"[^\w -]", "", who["name"]).strip()[:40] or "Client"
        file = os.path.join(win.known_folder("Documents"), "Invoices", f"Invoice {bill:04d} {name}.pdf")
        try:
            good = make_pdf(page, file, f"Invoice {bill:04d}")
        except OSError:
            good = False
        if not good:
            Ask(self, "It could not be saved", f"This folder did not take it: {os.path.dirname(file)}", [("All right", None)])
            return
        ids, today = {t["id"] for t in times}, date.today()

        def job(now: dict[str, Any]) -> None:
            for one in now["times"]:
                if one["id"] in ids:
                    one["bill"] = bill
            now["bills"].insert(0, {"id": bill, "client": who["id"], "day": today.isoformat(), "due": (today + timedelta(now["days"])).isoformat(), "cents": cents, "file": file, "paid": ""})
            now["next"] = bill + 1

        change(job)
        self.show_view("bills")
        win.open_it(file)

    def _paid(self, one: dict[str, Any]) -> None:
        change(lambda s: [b.update(paid=date.today().isoformat()) for b in s["bills"] if b["id"] == one["id"]])
        money.add_row(one["cents"], f"{client(self.saved, one['client'])['name']}, invoice {one['id']:04d}", "", money.IN)
        toast(self, "It is in Money too")
        self.show_view("bills")

    def _unbill(self, one: dict[str, Any]) -> None:
        def job(saved: dict[str, Any]) -> None:
            saved["bills"] = [b for b in saved["bills"] if b["id"] != one["id"]]
            for time_ in saved["times"]:
                if time_.get("bill") == one["id"]:
                    time_["bill"] = 0

        change(job)
        self.show_view("bills")
