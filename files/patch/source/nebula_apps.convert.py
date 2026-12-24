"""Many pictures at once: smaller, in another format, or all of them in one PDF. The pictures themselves stay as they are."""

import os
from typing import Any

from PyQt6.QtCore import QMarginsF, QObject, QSize, QSizeF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QImageReader, QImageWriter, QPageLayout, QPageSize, QPainter, QPdfWriter
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QListWidget, QVBoxLayout

from nebula_apps import win
from nebula_apps.look import Combo, NebulaWindow, button, label, toast
from nebula_apps.twins import said

ENDS = ("png", "jpg", "jpeg", "webp", "bmp", "gif", "tif", "tiff", "jfif")
SIZES = (("As it is", 0), ("3840, for a 4K screen", 3840), ("2560", 2560), ("1920, for a screen", 1920), ("1280, for email", 1280), ("800, for a website", 800), ("400, very small", 400))
FORMS = (("The same format", ""), ("JPG", "jpg"), ("WEBP, the smallest", "webp"), ("PNG, nothing gets lost", "png"), ("One PDF with all of them", "pdf"))
GOOD = (("Very good", 92), ("Good", 82), ("Small file", 65))


def find(paths: list[str]) -> list[str]:
    """The pictures in what was dropped. Of a folder, the ones right in it."""
    found = []
    for path in paths:
        if os.path.isdir(path):
            try:
                found += sorted((e.path for e in os.scandir(path) if e.is_file()), key=str.lower)
            except OSError:
                continue
        elif os.path.isfile(path):
            found.append(path)
    return [p for p in dict.fromkeys(found) if p.lower().rsplit(".", 1)[-1] in ENDS]


def load(path: str, most: int = 0) -> QImage:
    """Standing upright, the way the camera was held, and not longer than most."""
    reader = QImageReader(path)
    reader.setDecideFormatFromContent(True)
    reader.setAutoTransform(True)
    size = reader.size()
    if most and size.isValid() and max(size.width(), size.height()) > most * 2:  # a huge one need not be read as a whole
        reader.setScaledSize(size.scaled(QSize(most * 2, most * 2), Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    if most and max(image.width(), image.height()) > most:
        image = image.scaled(most, most, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return image


def _on_white(image: QImage) -> QImage:
    if not image.hasAlphaChannel():
        return image
    made = QImage(image.size(), QImage.Format.Format_RGB32)
    made.fill(QColor("#ffffff"))
    paint = QPainter(made)
    paint.drawImage(0, 0, image)
    paint.end()
    return made


def free(path: str) -> str:
    start, end = os.path.splitext(path)
    number = 2
    while os.path.exists(path):
        path = f"{start} ({number}){end}"
        number += 1
    return path


def one(path: str, folder: str, most: int, form: str, good: int) -> str:
    """The new file, or nothing when it can't be read or written. What the camera wrote, like the place, is not taken along."""
    image = load(path, most)
    if image.isNull():
        return ""
    name, end = os.path.splitext(os.path.basename(path))
    form = form or {"jpeg": "jpg", "jfif": "jpg", "gif": "png", "tif": "png", "tiff": "png", "bmp": "png"}.get(end[1:].lower(), end[1:].lower())
    target = free(os.path.join(folder, f"{name}.{form}"))
    for key in image.textKeys():
        image.setText(key, "")
    writer = QImageWriter(target)
    if form != "png":
        writer.setQuality(good)
    if form == "jpg":
        writer.setOptimizedWrite(True)
        writer.setProgressiveScanWrite(True)
        image = _on_white(image)
    if writer.write(image):
        return target
    if os.path.exists(target):
        os.remove(target)
    return ""


def pdf(paths: list[str], target: str, most: int, told: Any = None) -> int:
    """Each picture on a page of its own, as big as the picture. Gives back how many went in."""
    writer, paint, many = None, None, 0
    for index, path in enumerate(paths):
        if told:
            told(index)
        image = load(path, most or 3000)
        if image.isNull():
            continue
        # A page as long as A4, in the shape of the picture
        longest = max(image.width(), image.height())
        page = QPageSize(QSizeF(297 * image.width() / longest, 297 * image.height() / longest), QPageSize.Unit.Millimeter, "", QPageSize.SizeMatchPolicy.ExactMatch)
        if writer is None:
            writer = QPdfWriter(target)
            writer.setResolution(300)
            writer.setCreator("NebulaMapper Taskbar")
        writer.setPageSize(page)
        writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
        if paint is None:
            paint = QPainter()
            if not paint.begin(writer):
                return 0
            paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        else:
            writer.newPage()
        paint.drawImage(paint.viewport() if not many else writer.pageLayout().fullRectPixels(300), _on_white(image))
        many += 1
    if paint:
        paint.end()
    return many


class Work(QObject):
    told, done = pyqtSignal(int), pyqtSignal(object)


class Convert(NebulaWindow):
    app_name, app_code = "Change pictures", "\ue895"

    def __init__(self, rest: str = ""):
        super().__init__("Change pictures", (760, 620), (600, 460))
        self.setAcceptDrops(True)
        self.paths: list[str] = []
        self.halt, self.busy, self.folder = False, False, ""
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 14, 14)
        room.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(button("Add pictures...", self._pick))
        top.addWidget(button("Add a folder...", self._folder))
        top.addStretch(1)
        top.addWidget(button("Clear", self.clear))
        room.addLayout(top)
        self.list = QListWidget()
        self.list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.list.setDragDropMode(QListWidget.DragDropMode.NoDragDrop)
        room.addWidget(self.list, 1)
        self.said = label("", "dim", True)
        room.addWidget(self.said)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.size_, self.form, self.good = Combo(), Combo(), Combo()
        for name, part, choices, start in (("Longest side, in pixels", self.size_, SIZES, 3), ("Format", self.form, FORMS, 0), ("How good", self.good, GOOD, 1)):
            for text, value in choices:
                part.addItem(text, value)
            part.setCurrentIndex(start)
            part.setAccessibleName(name)
            column = QVBoxLayout()
            column.setSpacing(4)
            column.addWidget(label(name, "dim"))
            column.addWidget(part)
            row.addLayout(column, 1)
        self.form.currentIndexChanged.connect(lambda _: self.good.setEnabled(self.form.currentData() not in ("png", "pdf")))
        room.addLayout(row)
        foot = QHBoxLayout()
        foot.addWidget(label("Your pictures stay as they are. The new ones don't tell where they were taken.", "dim", True), 1)
        self.show_ = button("Open the folder", lambda: win.open_it(self.folder))
        self.show_.hide()
        foot.addWidget(self.show_)
        self.start_ = button("Make them", self._run, "main")
        foot.addWidget(self.start_)
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self._told()

    def take(self, paths: list[str]) -> None:
        self.paths = list(dict.fromkeys([*self.paths, *find(paths)]))[:5000]
        self._told()

    def clear(self) -> None:
        self.paths = []
        self._told()

    def _told(self, text: str = "") -> None:
        if self.list.count() != len(self.paths):
            self.list.clear()
            for path in self.paths:
                self.list.addItem(f"{os.path.basename(path)}     {said(os.path.getsize(path)) if os.path.exists(path) else 'gone'}")
        whole = sum(os.path.getsize(p) for p in self.paths if os.path.exists(p))
        many = len(self.paths)
        self.said.setText(text or (f"{many} picture{'' if many == 1 else 's'}, {said(whole)}. Delete takes one off this list." if many else "Drop pictures or a folder here."))
        self.start_.setEnabled(bool(self.paths))

    def _pick(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Pictures", win.known_folder("Pictures"), "Pictures (" + " ".join(f"*.{e}" for e in ENDS) + ")")
        self.take(paths)

    def _folder(self) -> None:
        if path := QFileDialog.getExistingDirectory(self, "A folder with pictures", win.known_folder("Pictures")):
            self.take([path])

    def _run(self) -> None:
        if self.busy:
            self.halt = True
            return
        if not self.paths:
            return
        most, form, good, paths = self.size_.currentData(), self.form.currentData(), self.good.currentData(), list(self.paths)
        base = os.path.dirname(paths[0])
        if form == "pdf":
            target, _ = QFileDialog.getSaveFileName(self, "Save the PDF", os.path.join(base, "Pictures.pdf"), "PDF (*.pdf)")
            if not target:
                return
            self.folder = os.path.dirname(target)
        else:
            self.folder = free(os.path.join(base, "Changed pictures"))
            try:
                os.makedirs(self.folder)
            except OSError:  # a drive that can only be read, like a camera
                self.folder = free(os.path.join(win.known_folder("Pictures"), "Changed pictures"))
                try:
                    os.makedirs(self.folder)
                except OSError:
                    toast(self, "There is no place to save them")
                    return
        folder, self.halt, self.busy = self.folder, False, True
        self.start_.setText("Stop")
        self.show_.hide()
        work = Work(self)
        work.told.connect(lambda n: self._told(f"{n} of {len(paths)}..."))
        work.done.connect(self._done)

        def run() -> None:
            bad: list[str] = []
            before = after = made = 0
            try:
                if form == "pdf":
                    made = pdf(paths, target, most, work.told.emit)
                    before, after = 0, os.path.getsize(target) if made else 0
                    work.done.emit(f"{made} pages, {said(after)}" + (f". {len(paths) - made} could not be read" if made < len(paths) else ""))
                    return
                for index, path in enumerate(paths):
                    if self.halt:
                        break
                    work.told.emit(index)
                    new = one(path, folder, most, form, good)
                    if new:
                        made, before, after = made + 1, before + os.path.getsize(path), after + os.path.getsize(new)
                    else:
                        bad.append(os.path.basename(path))
                work.done.emit(f"{made} picture{'' if made == 1 else 's'} made. {said(before)} became {said(after)}" + (f". These could not be read: {', '.join(bad[:3])}{' and more' if len(bad) > 3 else ''}" if bad else ""))
            except RuntimeError:
                pass  # the window is closed
            except OSError as error:
                work.done.emit(f"It stopped: {error.strerror or error}")

        win.in_background(run)

    def _done(self, text: str) -> None:
        self.busy = False
        self.start_.setText("Make them")
        self._told(text)
        self.show_.show()

    def closeEvent(self, a0: Any) -> None:
        self.halt = True
        super().closeEvent(a0)

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Delete and not self.busy:
            gone = {i.row() for i in self.list.selectedIndexes()}
            self.paths = [p for n, p in enumerate(self.paths) if n not in gone]
            self._told()
        else:
            super().keyPressEvent(a0)

    def dragEnterEvent(self, a0: Any) -> None:
        if a0.mimeData().hasUrls():
            a0.acceptProposedAction()

    def dropEvent(self, a0: Any) -> None:
        self.take([u.toLocalFile() for u in a0.mimeData().urls() if u.isLocalFile()])
