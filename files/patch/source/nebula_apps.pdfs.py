"""PDFs: put several together, take pages out, turn them, make the file smaller. Pictures can go in too. Everything stays on the PC."""

import os
import zlib
from typing import Any

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QLocale, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QImageReader, QImageWriter, QPainter
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Combo, NebulaWindow, button, glyph_icon, label, toast
from nebula_apps.pdfcore import PdfError, Reader, Writer, jpeg, picks
from nebula_apps.settings import size

PICTURES = ("jpg", "jpeg", "png", "webp", "bmp", "gif", "tif", "tiff", "jfif")
MOST = 600_000_000  # bytes of one file
HOW = (("As good as it is", 0), ("Smaller, good for reading", 1800), ("Small, good for mail", 1200))


def ending(path: str) -> str:
    return path.lower().rsplit(".", 1)[-1]


def pack(image: QImage, good: int) -> bytes:
    data = QByteArray()
    room = QBuffer(data)
    room.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QImageWriter(room, b"jpg")
    writer.setQuality(good)
    writer.setOptimizedWrite(True)
    return data.data() if writer.write(image) else b""


def smaller(most: int) -> Any:
    """Makes one picture inside a PDF smaller. Nothing when that does not work."""

    def work(raw: bytes) -> bytes | None:
        image = QImage.fromData(raw, "JPG")  # type: ignore[call-overload]
        if image.isNull():
            return None
        gray = image.isGrayscale() and (jpeg(raw) or (0, 0, 3))[2] == 1
        if max(image.width(), image.height()) > most:
            image = image.scaled(most, most, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return pack(image.convertToFormat(QImage.Format.Format_Grayscale8 if gray else QImage.Format.Format_RGB888), 72)

    return work


def paper() -> tuple[float, float]:
    """Letter where people use inches, A4 everywhere else."""
    return (612, 792) if QLocale.system().measurementSystem() == QLocale.MeasurementSystem.ImperialUSSystem else (595.28, 841.89)


def add_picture(writer: Writer, path: str, turn: int, name: str, most: int) -> None:
    with open(path, "rb") as file:
        raw = file.read()
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    facts = jpeg(raw)
    if facts and facts[2] in (1, 3) and not reader.transformation().value and not most:  # as it is, nothing gets lost
        writer.picture(raw, facts[0], facts[1], "DCTDecode", turn, paper(), name)
        return
    image = reader.read()
    if image.isNull():
        raise PdfError("This picture can't be read.")
    if most and max(image.width(), image.height()) > most:
        image = image.scaled(most, most, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    flat = QImage(image.size(), QImage.Format.Format_RGB888)
    flat.fill(QColor("#ffffff"))
    paint = QPainter(flat)
    paint.drawImage(0, 0, image)
    paint.end()
    photo = pack(flat, 72 if most else 92)
    if not facts:  # a screenshot is sharper, and often smaller too, when nothing gets lost
        bits = flat.constBits()
        wide = flat.width() * 3
        whole = b"" if bits is None else bits.asstring(flat.sizeInBytes())
        packed = zlib.compress(b"".join(whole[y * flat.bytesPerLine() : y * flat.bytesPerLine() + wide] for y in range(flat.height())), 6)
        if len(packed) < len(photo) * (1 if most else 2):
            writer.picture(packed, flat.width(), flat.height(), "FlateDecode", turn, paper(), name)
            return
    writer.picture(photo, flat.width(), flat.height(), "DCTDecode", turn, paper(), name)


def free(path: str) -> str:
    start, end = os.path.splitext(path)
    count = 2
    while os.path.exists(path):
        path, count = f"{start} ({count}){end}", count + 1
    return path


def build(parts: list[dict[str, Any]], target: str, most: int = 0, told: Any = None) -> int:
    """Everything into one file. Gives back how many pages it has. PdfError or OSError when it did not work."""
    writer = Writer(smaller(most) if most else None)
    for index, one in enumerate(parts):
        if told:
            told(f"{index + 1} of {len(parts)}...")
        name = os.path.splitext(os.path.basename(one["path"]))[0]
        if one.get("reader"):
            writer.take(one["reader"], picks(one["pages"], one["many"]), one["turn"], name)
        else:
            add_picture(writer, one["path"], one["turn"], name, most)
    writer.save(target)
    return len(writer.pages)


def split(parts: list[dict[str, Any]], folder: str, most: int = 0, told: Any = None) -> int:
    """Every page as a file of its own."""
    made = 0
    for one in parts:
        name = os.path.splitext(os.path.basename(one["path"]))[0]
        wanted = picks(one["pages"], one["many"]) if one.get("reader") else [0]
        for page in wanted:
            writer = Writer(smaller(most) if most else None)
            if one.get("reader"):
                writer.take(one["reader"], [page], one["turn"])
                target = f"{name} - page {page + 1:0{len(str(one['many']))}d}.pdf"
            else:
                add_picture(writer, one["path"], one["turn"], "", most)
                target = f"{name}.pdf"
            writer.save(free(os.path.join(folder, target)))
            made += 1
            if told:
                told(f"{made} pages...")
    return made


class Work(QObject):
    told, done, read = pyqtSignal(str), pyqtSignal(str, str), pyqtSignal(dict)


class Row(QFrame):
    def __init__(self, over: "Pdf", one: dict[str, Any]):
        super().__init__()
        self.setObjectName("tile")
        self.one, self.over = one, over
        line = QHBoxLayout(self)
        line.setContentsMargins(12, 9, 8, 9)
        line.setSpacing(8)
        sign = QLabel()
        sign.setPixmap(glyph_icon("\uf16a" if one.get("reader") else "\ue8b9", 24).pixmap(24, 24))
        line.addWidget(sign)
        words = QVBoxLayout()
        words.setSpacing(1)
        name = label(os.path.basename(one["path"]), "title")
        name.setMinimumWidth(80)
        name.setToolTip(one["path"])
        words.addWidget(name)
        many = one["many"]
        words.addWidget(label(f"{many} page{'' if many == 1 else 's'}, {size(one['size'])}" if one.get("reader") else f"Picture, {size(one['size'])}", "dim"))
        line.addLayout(words, 1)
        if one.get("reader") and many > 1:
            self.pages = QLineEdit(one["pages"])
            self.pages.setPlaceholderText("All pages")
            self.pages.setToolTip("Like 1-3, 7, last. 9-7 turns the order around, and odd or even works too.")
            self.pages.setFixedWidth(150)
            self.pages.textChanged.connect(self._typed)
            line.addWidget(self.pages)
        self.turn = button("\ue72c", self._turn, "tool", "Turn it")
        line.addWidget(self.turn)
        self.how = label("", "dim")
        self.how.setFixedWidth(34)
        line.addWidget(self.how)
        line.addWidget(button("\ue74a", lambda: over.move_(self.one, -1), "tool", "Further up"))
        line.addWidget(button("\ue74b", lambda: over.move_(self.one, 1), "tool", "Further down"))
        line.addWidget(button("\ue8bb", lambda: over.drop(self.one), "tool", "Take it off the list"))
        self._say()

    def _typed(self, text: str) -> None:
        self.one["pages"] = text
        self.over._told()

    def _turn(self) -> None:
        self.one["turn"] = (self.one["turn"] + 90) % 360
        self._say()

    def _say(self) -> None:
        self.how.setText(f"{self.one['turn']}\u00b0" if self.one["turn"] else "")


class Pdf(NebulaWindow):
    app_name, app_code = "PDF", "\uf16a"

    def __init__(self, rest: str = ""):
        super().__init__("PDF", (860, 620), (640, 420))
        self.setAcceptDrops(True)
        self.parts: list[dict[str, Any]] = []
        self.busy, self.made = 0, ""
        self.work = Work(self)
        self.work.told.connect(lambda text: self.said.setText(text))
        self.work.done.connect(self._done)
        self.work.read.connect(self._got)
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 14, 14)
        room.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(button("Add files...", self._pick))
        top.addStretch(1)
        top.addWidget(button("Clear", self.clear))
        room.addLayout(top)
        area = QScrollArea()
        area.setWidgetResizable(True)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(6)
        area.setWidget(holder)
        room.addWidget(area, 1)
        self.said = label("", "dim", True)
        room.addWidget(self.said)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.how = Combo()
        for name, most in HOW:
            self.how.addItem(name, most)
        self.how.setToolTip("Makes the photos inside smaller. Text stays sharp.")
        foot.addWidget(self.how)
        foot.addStretch(1)
        self.show_ = button("Open it", lambda: win.open_it(self.made))
        self.show_.hide()
        foot.addWidget(self.show_)
        self.apart = button("Every page as a file...", lambda: self._run(True))
        foot.addWidget(self.apart)
        self.go_ = button("Save as one PDF...", self._run, "main")
        foot.addWidget(self.go_)
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self.show_rows()
        self.go(rest)

    def go(self, rest: str) -> None:
        self.take([p for p in rest.strip().strip('"').split("|") if os.path.isfile(p)])

    # ---- the list

    def take(self, paths: list[str]) -> None:
        paths = [os.path.normpath(p) for p in paths]
        good = [p for p in paths if ending(p) == "pdf" or ending(p) in PICTURES][:300]
        if paths and not good:
            toast(self, "Only PDFs and pictures")
        if not good:
            return
        self._wait(1)

        def run() -> None:
            for path in good:
                one: dict[str, Any] = {"path": path, "pages": "", "turn": 0, "many": 1, "wrong": ""}
                try:
                    one["size"] = os.path.getsize(path)
                    if one["size"] > MOST:
                        raise PdfError("It is too large.")
                    if ending(path) == "pdf":
                        one["reader"] = Reader(path)
                        one["many"] = len(one["reader"].sheets)
                    elif not QImageReader(path).canRead():
                        raise PdfError("This picture can't be read.")
                except PdfError as error:
                    one["wrong"] = str(error)
                except (OSError, MemoryError) as error:
                    one["wrong"] = getattr(error, "strerror", "") or "It can't be read."
                try:
                    self.work.read.emit(one)
                except RuntimeError:
                    return  # the window is closed
            self.work.read.emit({})

        win.in_background(run)

    def _got(self, one: dict[str, Any]) -> None:
        if not one:
            self._wait(-1)
            return
        if one["wrong"]:
            toast(self, f"{os.path.basename(one['path'])[:40]}: {one['wrong']}")
            return
        self.parts.append(one)
        self.show_rows()

    def show_rows(self) -> None:
        while item := self.list.takeAt(0):
            if made := item.widget():
                made.hide()
                made.deleteLater()
        for one in self.parts:
            self.list.addWidget(Row(self, one))
        if not self.parts:
            hint = label("Drop PDFs and pictures here.\n\nPut them in order, write which pages you want, and save them as one file.\nThe files themselves stay as they are, and nothing leaves your PC.", "dim", True)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.list.addStretch(1)
            self.list.addWidget(hint)
        self.list.addStretch(1)
        self._told()

    def move_(self, one: dict[str, Any], by: int) -> None:
        at = self.parts.index(one)
        if 0 <= at + by < len(self.parts):
            self.parts.insert(at + by, self.parts.pop(at))
            self.show_rows()

    def drop(self, one: dict[str, Any]) -> None:
        self.parts.remove(one)
        self.show_rows()

    def clear(self) -> None:
        self.parts = []
        self.show_.hide()
        self.show_rows()

    def _count(self) -> int:
        """How many pages come out. ValueError when a field makes no sense."""
        return sum(len(picks(one["pages"], one["many"])) for one in self.parts)

    def _told(self) -> None:
        good = False
        try:
            many = self._count()
            good = many > 0
            self.said.setText(f"{many} page{'' if many == 1 else 's'} from {len(self.parts)} file{'' if len(self.parts) == 1 else 's'}, {size(sum(p['size'] for p in self.parts))} together" if self.parts else "")
        except ValueError as error:
            self.said.setText(f"There is no page {error}. Write them like 1-3, 7, last.")
        for one in (self.go_, self.apart):
            one.setEnabled(good and not self.busy)

    def _wait(self, by: int) -> None:
        self.busy += by
        if self.busy:
            self.said.setText("One moment...")
            self.go_.setEnabled(False)
            self.apart.setEnabled(False)
        else:
            self._told()

    # ---- making it

    def _pick(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "PDFs and pictures", win.known_folder("Documents"), "PDFs and pictures (*.pdf " + " ".join("*." + p for p in PICTURES) + ")")
        self.take(paths)

    def _run(self, apart: bool = False) -> None:
        if not self.parts or self.busy:
            return
        first = self.parts[0]["path"]
        name = os.path.splitext(first)[0]
        if apart:
            target = QFileDialog.getExistingDirectory(self, "A folder for the pages", os.path.dirname(first))
        else:
            target, _ = QFileDialog.getSaveFileName(self, "Save the PDF", free(f"{name} together.pdf" if len(self.parts) > 1 else f"{name} new.pdf"), "PDF (*.pdf)")
        if target:
            self.make(os.path.normpath(target), apart)

    def make(self, target: str, apart: bool = False) -> None:
        parts, most = [dict(p) for p in self.parts], int(self.how.currentData())
        self._wait(1)
        self.show_.hide()

        def run() -> None:
            made = ""
            try:
                if apart:
                    text, made = f"{split(parts, target, most, self.work.told.emit)} files made", target
                else:
                    end = target if target.lower().endswith(".pdf") else target + ".pdf"
                    many = build(parts, end, most, self.work.told.emit)
                    text, made = f"Saved. {many} page{'' if many == 1 else 's'}, {size(os.path.getsize(end))}", end
            except PdfError as error:
                text = str(error)
            except (OSError, MemoryError) as error:
                text = f"It was not saved: {getattr(error, 'strerror', '') or 'there is not enough memory'}"
            except RuntimeError:
                return  # the window is closed
            except Exception:
                import logging

                logging.getLogger("nebula").exception("The PDF was not made")
                text = "One of the files is broken, so nothing was saved."
            try:
                self.work.done.emit(text, made)
            except RuntimeError:
                pass

        win.in_background(run)

    def _done(self, text: str, made: str) -> None:
        self._wait(-1)
        self.said.setText(text)
        self.made = made
        self.show_.setVisible(bool(made))
        self.show_.setText("Open it" if os.path.isfile(made) else "Open the folder")

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        self.take([u.toLocalFile() for u in a0.mimeData().urls() if u.isLocalFile()])
