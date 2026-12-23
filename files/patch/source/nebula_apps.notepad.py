"""The notepad: tabs that come back after a restart, find and replace, line numbers, zoom, work on lines, Markdown."""

import logging
import os
import re
import uuid
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QDateTime, QLocale, QRect, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPalette, QShortcut, QTextCursor, QTextDocument, QTextOption
from PyQt6.QtWidgets import QApplication, QFileDialog, QFrame, QHBoxLayout, QLineEdit, QMenu, QPlainTextEdit, QStackedWidget, QTextBrowser, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, NebulaWindow, Tabs, button, config_dir, label, look, mark, read_json, toast, write_json

log = logging.getLogger("nebula")
KEPT = os.path.join(config_dir(), "notepad.json")


class Numbers(QWidget):
    def __init__(self, text: "Text"):
        super().__init__(text)
        self.text = text

    def paintEvent(self, a0: Any) -> None:
        self.text.draw_numbers(self, a0)


class Text(QPlainTextEdit):
    def __init__(self) -> None:
        super().__init__()
        self.path = ""
        self.code = "utf-8"
        self.ends = "\n" if win.LINUX else "\r\n"
        self.key = uuid.uuid4().hex
        self.numbers = Numbers(self)
        self.blockCountChanged.connect(lambda _: self._room())
        self.updateRequest.connect(self._scrolled)
        self.setAcceptDrops(False)
        self.size_ = 15
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.set_size(15)

    def set_size(self, size: int) -> None:
        self.size_ = max(8, min(48, size))
        font = QFont()
        font.setFamilies(["Cascadia Mono", "Cascadia Code", "Consolas", "DejaVu Sans Mono", "Nebula UI"])
        font.setPixelSize(self.size_)
        self.setStyleSheet(f'QPlainTextEdit {{ font-family: "Cascadia Mono", "Cascadia Code", "Consolas", "DejaVu Sans Mono", "Nebula UI"; font-size: {self.size_}px; }}')
        self.setFont(font)
        self.setTabStopDistance(QFontMetrics(font).horizontalAdvance(" ") * 4)
        self._room()

    def _wide(self) -> int:
        font = QFont(self.font())
        return QFontMetrics(font).horizontalAdvance("9") * max(3, len(str(self.blockCount()))) + 18

    def _room(self) -> None:
        self.setViewportMargins(self._wide(), 0, 0, 0)

    def _scrolled(self, area: QRect, by: int) -> None:
        if by:
            self.numbers.scroll(0, by)
        else:
            self.numbers.update(0, area.y(), self.numbers.width(), area.height())

    def resizeEvent(self, e: Any) -> None:
        super().resizeEvent(e)
        room = self.contentsRect()
        self.numbers.setGeometry(QRect(room.left(), room.top(), self._wide(), room.height()))

    def draw_numbers(self, where: QWidget, event: Any) -> None:
        paint = QPainter(where)
        font = QFont(self.font())
        paint.setFont(font)
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top() + self.viewport().y() - self.numbers.y()
        now = self.textCursor().blockNumber()
        while block.isValid() and top <= event.rect().bottom():
            high = self.blockBoundingRect(block).height()
            if block.isVisible():
                paint.setPen(QColor(look.colors[0]) if block.blockNumber() == now else QColor(150, 170, 215, 130))
                paint.drawText(0, round(top), where.width() - 10, QFontMetrics(font).height(), Qt.AlignmentFlag.AlignRight, str(block.blockNumber() + 1))
            top += high
            block = block.next()

    def wheelEvent(self, e: Any) -> None:
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.set_size(self.size_ + (1 if e.angleDelta().y() > 0 else -1))
        else:
            super().wheelEvent(e)

    def keyPressEvent(self, e: Any) -> None:
        # A new line starts where the one before it did
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not e.modifiers():
            line = self.textCursor().block().text()[: self.textCursor().positionInBlock()]
            super().keyPressEvent(e)
            if start := re.match(r"[ \t]*", line):
                self.insertPlainText(start[0])
        else:
            super().keyPressEvent(e)


def load(path: str) -> tuple[str, str, str]:
    """Text, encoding and line ends of a file."""
    with open(path, "rb") as file:
        data = file.read()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        code = "utf-16"
    elif data.startswith(b"\xef\xbb\xbf"):
        code = "utf-8-sig"
    else:
        try:
            data.decode("utf-8")
            code = "utf-8"
        except UnicodeDecodeError:
            code = "cp1252"
    text = data.decode(code, errors="replace")
    ends = "\r\n" if "\r\n" in text or ("\n" not in text and not win.LINUX) else "\n"
    return text.replace("\r\n", "\n").replace("\r", "\n"), code, ends


class Notepad(NebulaWindow):
    app_name, app_code = "Notepad", "\ue70b"

    def __init__(self, path: str = ""):
        super().__init__("Notepad", (980, 680), (560, 360))
        self.title.hide()
        self.setAcceptDrops(True)
        self.tabs = Tabs(self.close_tab)
        self.tabs.currentChanged.connect(self._turned)
        self.tools.addWidget(self.tabs)
        self.tools.addWidget(button("\ue710", self.new, "tool", "New (Ctrl+N)"))
        self.tools.addStretch(1)

        bar = QHBoxLayout()
        bar.setContentsMargins(10, 0, 10, 6)
        bar.setSpacing(4)
        self.wrap = True
        self.wrap_button = button("\ue7b5", self.toggle_wrap, "tool", "Wrap long lines (Alt+Z)")
        for part in (
            button("\ue8e5", self.open, "tool", "Open (Ctrl+O)"),
            button("\ue74e", self.save, "tool", "Save (Ctrl+S)"),
            button("\ue7a7", lambda: self.text().undo(), "tool", "Undo"),
            button("\ue7a6", lambda: self.text().redo(), "tool", "Redo"),
            button("\ue721", self.toggle_find, "tool", "Find and replace (Ctrl+F)"),
            self.wrap_button,
            button("\ue8a3", lambda: self.text().set_size(self.text().size_ + 1), "tool", "Bigger (Ctrl++)"),
            button("\ue71f", lambda: self.text().set_size(self.text().size_ - 1), "tool", "Smaller (Ctrl+-)"),
            button("\ue823", self.stamp, "tool", "Date and time (Ctrl+D)"),
        ):
            bar.addWidget(part)
        bar.addStretch(1)
        self.pin = button("\ue718", self.toggle_pin, "tool", "Stay over other windows")
        self.more = button("\ue712", self._more, "tool", "More")
        self.reader = button("\ue890", self.toggle_read, "tool", "Read it as Markdown (Ctrl+M)")
        for part in (self.reader, self.pin, self.more):
            bar.addWidget(part)
        self.body.addLayout(bar)
        mark(self.wrap_button, True)

        self.finder = QFrame()
        row = QHBoxLayout(self.finder)
        row.setContentsMargins(10, 0, 10, 8)
        row.setSpacing(6)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find")
        self.find.returnPressed.connect(lambda: self.next())
        self.other = QLineEdit()
        self.other.setPlaceholderText("Replace with")
        row.addWidget(self.find, 2)
        row.addWidget(button("\ue74a", lambda: self.next(True), "tool", "The one before"))
        row.addWidget(button("\ue74b", self.next, "tool", "The next one (F3)"))
        row.addWidget(self.other, 2)
        row.addWidget(button("Replace", self.replace))
        row.addWidget(button("Replace all", self.replace_all))
        self.finder.hide()
        self.body.addWidget(self.finder)

        self.stack = QStackedWidget()
        holder = QHBoxLayout()
        holder.setContentsMargins(10, 0, 10, 0)
        holder.addWidget(self.stack)
        self.page = QTextBrowser()
        self.page.setOpenLinks(False)
        self.page.anchorClicked.connect(lambda url: win.open_it(url.toString()) if url.scheme() in ("http", "https", "mailto") else None)
        colors = QApplication.palette()  # the reader of Markdown takes the color of links from here
        colors.setColor(QPalette.ColorRole.Link, QColor(look.colors[0]))
        QApplication.setPalette(colors)
        self.page.hide()
        holder.addWidget(self.page)
        self.body.addLayout(holder, 1)
        foot = QHBoxLayout()
        foot.setContentsMargins(16, 5, 16, 7)
        self.place = label("", "foot")
        self.count = label("", "foot")
        self.kind = label("", "foot")
        foot.addWidget(self.place)
        foot.addSpacing(24)
        foot.addWidget(self.count, 1)
        foot.addWidget(self.kind)
        self.body.addLayout(foot)

        self._keep = QTimer(self)
        self._keep.setSingleShot(True)
        self._keep.setInterval(900)
        self._keep.timeout.connect(self.remember)
        for keys, action in {
            "Ctrl+N": self.new,
            "Ctrl+T": self.new,
            "Ctrl+O": self.open,
            "Ctrl+S": self.save,
            "Ctrl+Shift+S": self.save_as,
            "Ctrl+W": lambda: self.close_tab(self.tabs.currentIndex()),
            "Ctrl+F": self.toggle_find,
            "Ctrl+H": self.toggle_find,
            "F3": self.next,
            "Shift+F3": lambda: self.next(True),
            "Ctrl+G": self.go_line,
            "Ctrl+D": self.stamp,
            "Ctrl+M": self.toggle_read,
            "Alt+Up": lambda: self.move_lines(-1),
            "Alt+Down": lambda: self.move_lines(1),
            "Ctrl+Shift+D": self.double_line,
            "Alt+Z": self.toggle_wrap,
            "Ctrl++": lambda: self.text().set_size(self.text().size_ + 1),
            "Ctrl+=": lambda: self.text().set_size(self.text().size_ + 1),
            "Ctrl+-": lambda: self.text().set_size(self.text().size_ - 1),
            "Ctrl+0": lambda: self.text().set_size(15),
            "Ctrl+Tab": lambda: self.tabs.setCurrentIndex((self.tabs.currentIndex() + 1) % self.tabs.count()),
        }.items():
            QShortcut(QKeySequence(keys), self, action)
        self._bring_back()
        if path:
            self.open_path(path)
        elif not self.stack.count():
            self.new()

    # ---- tabs

    def text(self) -> Text:
        return self.stack.currentWidget()  # type: ignore[return-value]

    def _add(self, text: Text) -> None:
        text.document().modificationChanged.connect(lambda _: self._names())
        text.textChanged.connect(lambda: (self._keep.start(), self._facts()))
        text.cursorPositionChanged.connect(self._facts)
        text.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth if self.wrap else QPlainTextEdit.LineWrapMode.NoWrap)
        self.stack.addWidget(text)
        self.tabs.setCurrentIndex(self.tabs.add(""))
        self.stack.setCurrentWidget(text)
        self._names()
        text.setFocus()

    def _turned(self, index: int) -> None:
        if 0 <= index < self.stack.count():
            self.stack.setCurrentIndex(index)
            self._facts()
            self._names()
            if not self.page.isHidden():
                self.toggle_read()
            self.text().setFocus()

    def _names(self) -> None:
        for index in range(min(self.tabs.count(), self.stack.count())):
            text: Text = self.stack.widget(index)  # type: ignore[assignment]
            name = os.path.basename(text.path)
            if not name:
                name = text.document().firstBlock().text().strip()[:24] or "New"
            self.tabs.setTabText(index, ("\u2022 " if text.document().isModified() else "") + name)
        if self.stack.count():
            self.setWindowTitle((os.path.basename(self.text().path) or "Notepad"))

    def new(self) -> None:
        self._add(Text())

    def close_tab(self, index: int) -> None:
        text: Text = self.stack.widget(index)  # type: ignore[assignment]

        def drop() -> None:
            self.stack.removeWidget(text)
            text.deleteLater()
            self.tabs.removeTab(index)
            self.remember()
            if not self.stack.count():
                self.close()

        if text.document().isModified() and text.toPlainText().strip():
            self.tabs.setCurrentIndex(index)
            Ask(self, "Save this first?", self.tabs.tabText(index).lstrip("\u2022 "), [("Save", lambda: self.save() and drop()), ("Throw away", drop), ("Cancel", None)])
        else:
            drop()

    # ---- files

    def open(self) -> None:
        paths, _kind = QFileDialog.getOpenFileNames(self, "Open", os.path.dirname(self.text().path) or win.known_folder("Documents"))
        for path in paths:
            self.open_path(path)

    def open_path(self, path: str) -> None:
        path = os.path.abspath(path)
        for index in range(self.stack.count()):
            if os.path.normcase(self.stack.widget(index).path) == os.path.normcase(path):  # type: ignore[union-attr]
                self.tabs.setCurrentIndex(index)
                return
        try:
            if os.path.getsize(path) > 20_000_000:
                toast(self, "That file is too big for the notepad")
                return
            words, code, ends = load(path)
        except OSError as error:
            toast(self, f"Could not open it: {error.strerror}")
            if not self.stack.count():
                self.new()
            return
        empty = self.text() if self.stack.count() else None
        text = Text()
        text.path, text.code, text.ends = path, code, ends
        text.setPlainText(words)
        text.document().setModified(False)
        self._add(text)
        if empty is not None and not empty.path and not empty.toPlainText():
            self.close_tab(self.stack.indexOf(empty))
        self._facts()

    def save(self) -> bool:
        text = self.text()
        return self._write(text.path) if text.path else self.save_as()

    def save_as(self) -> bool:
        text = self.text()
        start = text.path or os.path.join(win.known_folder("Documents"), "Note.txt")
        path, _kind = QFileDialog.getSaveFileName(self, "Save", start, "Text (*.txt);;All files (*)")
        return self._write(path) if path else False

    def _write(self, path: str) -> bool:
        text = self.text()
        words = text.toPlainText()
        try:
            data = words.replace("\n", text.ends).encode(text.code)
        except UnicodeEncodeError:
            text.code = "utf-8"  # the old encoding cannot hold these letters
            data = words.replace("\n", text.ends).encode("utf-8")
        try:
            with open(path, "wb") as file:
                file.write(data)
        except OSError as error:
            toast(self, f"Could not save it: {error.strerror}")
            return False
        text.path = os.path.abspath(path)
        text.document().setModified(False)
        self._names()
        self._facts()
        self.remember()
        toast(self, "Saved")
        return True

    # ---- nothing gets lost

    def remember(self) -> None:
        kept = []
        for index in range(self.stack.count()):
            text: Text = self.stack.widget(index)  # type: ignore[assignment]
            changed = text.document().isModified()
            if text.path or text.toPlainText():
                kept.append({"path": text.path, "text": text.toPlainText() if changed or not text.path else None, "code": text.code, "ends": text.ends})
        try:
            write_json(KEPT, {"tabs": kept, "at": self.tabs.currentIndex(), "wrap": self.wrap})
        except OSError:
            log.warning("Could not keep the notes", exc_info=True)

    def _bring_back(self) -> None:
        saved = read_json(KEPT, {})
        for tab in saved.get("tabs", []):
            try:
                text = Text()
                text.path, text.code, text.ends = tab["path"], tab["code"], tab["ends"]
                if tab["text"] is None:
                    if not os.path.isfile(text.path):
                        continue
                    words, text.code, text.ends = load(text.path)
                    text.setPlainText(words)
                    text.document().setModified(False)
                else:
                    text.setPlainText(tab["text"])
                    text.document().setModified(True)
                self._add(text)
            except (KeyError, TypeError, OSError):
                continue
        if self.stack.count():
            self.tabs.setCurrentIndex(min(max(0, int(saved.get("at", 0))), self.stack.count() - 1))
        self._names()

    def closeEvent(self, a0: Any) -> None:
        self._keep.stop()
        self.remember()
        super().closeEvent(a0)

    # ---- the rest

    def _facts(self) -> None:
        if not self.stack.count():
            return
        text = self.text()
        spot = text.textCursor()
        self.place.setText(f"Line {spot.blockNumber() + 1}, column {spot.positionInBlock() + 1}")
        letters = max(0, text.document().characterCount() - 1)
        chosen = len(spot.selectedText())
        words = len(text.toPlainText().split()) if letters < 400_000 else None
        self.count.setText((f"{chosen} selected" if chosen else f"{letters} characters") + (f", {words} words" if words is not None and not chosen else ""))
        self.kind.setText(f"{'Windows' if text.ends == chr(13) + chr(10) else 'Unix'} lines   {text.code.upper()}")

    def toggle_wrap(self) -> None:
        self.wrap = not self.wrap
        mark(self.wrap_button, self.wrap)
        for index in range(self.stack.count()):
            self.stack.widget(index).setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth if self.wrap else QPlainTextEdit.LineWrapMode.NoWrap)  # type: ignore[union-attr]

    def toggle_pin(self) -> None:
        on = self.pin.property("on") != "yes"
        mark(self.pin, on)
        win.on_top(int(self.winId()), on)

    def toggle_read(self) -> None:
        """Headings, lists and links the way they are meant, only to read."""
        reading = self.page.isHidden()
        if reading:
            self.page.document().setDocumentMargin(6)  # type: ignore[union-attr]
            self.page.document().setDefaultFont(self.text().font())  # type: ignore[union-attr]
            self.page.document().setMarkdown(self.text().toPlainText(), QTextDocument.MarkdownFeature.MarkdownNoHTML)  # type: ignore[union-attr]
        self.page.setVisible(reading)
        self.stack.setVisible(not reading)
        mark(self.reader, reading)
        (self.page if reading else self.text()).setFocus()

    def _more(self) -> None:
        menu = QMenu(self)
        for name, action in (
            ("Sort the lines", lambda lines: sorted(lines, key=str.lower)),
            ("Lines the other way round", lambda lines: lines[::-1]),
            ("Take out double lines", lambda lines: list(dict.fromkeys(lines))),
            ("Take out empty lines", lambda lines: [line for line in lines if line.strip()]),
            ("Spaces off the ends", lambda lines: [line.rstrip() for line in lines]),
            ("", None),
            ("CAPITALS", lambda lines: [line.upper() for line in lines]),
            ("small letters", lambda lines: [line.lower() for line in lines]),
            ("First Letters", lambda lines: [re.sub(r"\b\w", lambda m: m[0].upper(), line) for line in lines]),
            ("Checkboxes in front", lambda lines: [line if not line.strip() or line.lstrip().startswith("- [") else "- [ ] " + line for line in lines]),
        ):
            if action is None:
                menu.addSeparator()
                continue
            item = menu.addAction(name)
            item.triggered.connect(lambda _=False, action=action: self.on_lines(action))  # type: ignore[union-attr]
        menu.addSeparator()
        for name, action in (("Move a line\tAlt+Up, Alt+Down", lambda: self.move_lines(1)), ("Double a line\tCtrl+Shift+D", self.double_line), ("Save as...\tCtrl+Shift+S", self.save_as)):
            item = menu.addAction(name)
            item.triggered.connect(lambda _=False, action=action: action())  # type: ignore[union-attr]
        spot = self.more.mapToGlobal(self.more.rect().bottomRight())
        spot.setX(spot.x() - menu.sizeHint().width())
        menu.exec(spot)

    def _whole_lines(self, everything: bool = False) -> QTextCursor:
        """A cursor over the full lines of what is chosen."""
        text = self.text()
        spot = text.textCursor()
        if everything and not spot.hasSelection():
            spot.select(QTextCursor.SelectionType.Document)
            return spot
        start, end = spot.selectionStart(), spot.selectionEnd()
        spot.setPosition(start)
        spot.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        first = spot.position()
        spot.setPosition(end)
        if end > start and spot.atBlockStart():
            spot.movePosition(QTextCursor.MoveOperation.PreviousCharacter)  # the line below was not really chosen
        spot.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        last = spot.position()
        spot.setPosition(first)
        spot.setPosition(last, QTextCursor.MoveMode.KeepAnchor)
        return spot

    def on_lines(self, change: Callable[[list[str]], list[str]]) -> None:
        """Changes the chosen lines, or all of them. One undo brings them back."""
        spot = self._whole_lines(True)
        first = spot.selectionStart()
        spot.insertText("\n".join(change(spot.selectedText().split("\u2029"))))
        end = spot.position()
        spot.setPosition(first)
        spot.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        self.text().setTextCursor(spot)

    def move_lines(self, by: int) -> None:
        text = self.text()
        spot = self._whole_lines()
        first, last = spot.selectionStart(), spot.selectionEnd()
        other = text.document().findBlock(first).previous() if by < 0 else text.document().findBlock(last).next()  # type: ignore[union-attr]
        if not other.isValid():
            return
        lines, beside = spot.selectedText(), other.text()
        start = other.position() if by < 0 else first
        spot.setPosition(start)
        spot.setPosition(last if by < 0 else other.position() + len(beside), QTextCursor.MoveMode.KeepAnchor)
        spot.insertText((lines + "\u2029" + beside if by < 0 else beside + "\u2029" + lines).replace("\u2029", "\n"))
        at = start if by < 0 else start + len(beside) + 1
        spot.setPosition(at)
        spot.setPosition(at + len(lines), QTextCursor.MoveMode.KeepAnchor)
        text.setTextCursor(spot)

    def double_line(self) -> None:
        spot = self._whole_lines()
        lines = spot.selectedText().replace("\u2029", "\n")
        spot.setPosition(spot.selectionEnd())
        spot.insertText("\n" + lines)
        self.text().setTextCursor(spot)

    def toggle_find(self) -> None:
        if self.finder.isVisible() and self.find.hasFocus():
            self.finder.hide()
            self.text().setFocus()
            return
        self.finder.show()
        if chosen := self.text().textCursor().selectedText():
            self.find.setText(chosen)
        self.find.setFocus()
        self.find.selectAll()

    def next(self, back: bool = False) -> bool:
        words = self.find.text()
        if not words:
            return False
        flags = QTextDocument.FindFlag.FindBackward if back else QTextDocument.FindFlag(0)
        text = self.text()
        if text.find(words, flags):
            return True
        spot = text.textCursor()
        spot.movePosition(QTextCursor.MoveOperation.End if back else QTextCursor.MoveOperation.Start)
        before = text.textCursor()
        text.setTextCursor(spot)
        if text.find(words, flags):
            return True
        text.setTextCursor(before)
        toast(self, "Not found")
        return False

    def replace(self) -> None:
        spot = self.text().textCursor()
        if spot.hasSelection() and spot.selectedText().lower() == self.find.text().lower():
            spot.insertText(self.other.text())
        self.next()

    def replace_all(self) -> None:
        words = self.find.text()
        if not words:
            return
        text = self.text()
        new, count = re.subn(re.escape(words), lambda _: self.other.text(), text.toPlainText(), flags=re.IGNORECASE)
        if count:
            spot = text.textCursor()
            spot.beginEditBlock()  # one Ctrl+Z takes it all back
            spot.select(QTextCursor.SelectionType.Document)
            spot.insertText(new)
            spot.endEditBlock()
        toast(self, f"{count} replaced")

    def go_line(self) -> None:
        def do(line: str) -> None:
            if line.strip().isdigit():
                block = self.text().document().findBlockByNumber(min(int(line), self.text().blockCount()) - 1)
                spot = self.text().textCursor()
                spot.setPosition(max(0, block.position()))
                self.text().setTextCursor(spot)
            self.text().setFocus()

        Ask(self, "Go to line", "", [("Go", do), ("Cancel", lambda *_: None)], "")

    def stamp(self) -> None:
        self.text().insertPlainText(QLocale.system().toString(QDateTime.currentDateTime(), QLocale.FormatType.ShortFormat))

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        for url in a0.mimeData().urls():
            if url.isLocalFile() and os.path.isfile(url.toLocalFile()):
                self.open_path(url.toLocalFile())
