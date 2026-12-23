"""The task manager: what is running and what it uses, graphs of the PC, and what runs in the background."""

import logging
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

import psutil
from PyQt6.QtCore import QAbstractTableModel, QModelIndex, QObject, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
from PyQt6.QtWidgets import QAbstractItemView, QApplication, QGridLayout, QHBoxLayout, QHeaderView, QLineEdit, QMenu, QStackedWidget, QTreeView, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, NebulaWindow, button, label, look, mark, toast
from nebula_apps.settings import size

log = logging.getLogger("nebula")
# Ending one of these takes Windows down with it
VITAL = {"systemd", "init", "xorg", "xwayland", "gnome-shell", "kwin_x11", "kwin_wayland", "dbus-daemon", "dbus-broker", "gdm", "sddm", "lightdm", "systemd-logind", "kthreadd"} if win.LINUX else {"system", "registry", "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe", "lsass.exe", "smss.exe", "system idle process", "memory compression", "secure system", "dwm.exe"}


class Watcher(QObject):
    """Reads the numbers every 1.5 seconds in the background, only while the window is open."""

    fresh = pyqtSignal(object, object)

    def __init__(self, parent: QObject):
        super().__init__(parent)
        self.stop = threading.Event()
        self._known: dict[int, tuple[psutil.Process, float]] = {}
        self._cores = psutil.cpu_count() or 1
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        gpu: Any = None
        try:
            from core.widgets.services.gpu.gpu_api import GpuApi

            gpu = GpuApi({0})
            gpu.prime()
        except Exception:
            log.debug("No numbers of the graphics card", exc_info=True)
        try:
            self._read(gpu)
        finally:
            if gpu:
                try:
                    gpu.close()
                except Exception:
                    log.debug("The graphics card did not let go", exc_info=True)

    def _read(self, gpu: Any) -> None:
        psutil.cpu_percent(percpu=True)
        net, disk, then = psutil.net_io_counters(), self._disk(), time.monotonic()
        wait = 0.6
        while not self.stop.wait(wait):
            wait = 1.5
            try:
                now = time.monotonic()
                gone = max(0.1, now - then)
                rows = self._programs(gone)
                net2, disk2 = psutil.net_io_counters(), self._disk()
                memory = psutil.virtual_memory()
                facts = {
                    "cores": psutil.cpu_percent(percpu=True),
                    "memory": memory.percent,
                    "used": memory.used,
                    "total": memory.total,
                    "down": (net2.bytes_recv - net.bytes_recv) / gone,
                    "up": (net2.bytes_sent - net.bytes_sent) / gone,
                    "read": (disk2[0] - disk[0]) / gone,
                    "write": (disk2[1] - disk[1]) / gone,
                    "since": time.time() - psutil.boot_time(),
                }
                net, disk, then = net2, disk2, now
                try:
                    facts["gpu"] = next(iter(gpu.collect()), None) if gpu else None
                except Exception:
                    facts["gpu"] = gpu = None
                self.fresh.emit(rows, facts)
            except RuntimeError:
                return  # the window is gone
            except Exception:
                log.warning("Could not read what is running", exc_info=True)

    @staticmethod
    def _disk() -> tuple[int, int]:
        try:
            all_ = psutil.disk_io_counters()
            return (all_.read_bytes, all_.write_bytes) if all_ else (0, 0)
        except Exception:
            return 0, 0

    def _programs(self, gone: float) -> list[dict[str, Any]]:
        rows, known = [], {}
        for pid in psutil.pids():
            if pid == 0:
                continue
            try:
                old = self._known.get(pid)
                program = old[0] if old and old[0].is_running() else psutil.Process(pid)
                with program.oneshot():
                    times = program.cpu_times()
                    spent = times.user + times.system
                    known[pid] = (program, spent)
                    before = old[1] if old and old[0] is program else spent
                    rows.append(
                        {
                            "pid": pid,
                            "name": program.name() or "System",
                            "cpu": max(0.0, min(100.0, 100 * (spent - before) / gone / self._cores)),
                            "memory": program.memory_info().rss,
                            "threads": program.num_threads(),
                        }
                    )
            except (psutil.Error, OSError):
                continue
        self._known = known
        return rows


class Table(QAbstractTableModel):
    HEADS = (("Name", "name"), ("CPU", "cpu"), ("Memory", "memory"), ("Threads", "threads"), ("ID", "pid"))

    def __init__(self, parent: QObject):
        super().__init__(parent)
        self.all: list[dict[str, Any]] = []
        self.rows: list[dict[str, Any]] = []
        self.words = ""
        self.group = True
        self.by, self.down = "memory", True

    def feed(self, rows: list[dict[str, Any]] | None = None) -> None:
        if rows is not None:
            self.all = rows
        rows = [r for r in self.all if self.words in r["name"].lower() or self.words == str(r["pid"])]
        if self.group:
            together: dict[str, dict[str, Any]] = {}
            for row in rows:
                one = together.setdefault(row["name"].lower(), {"name": row["name"], "cpu": 0.0, "memory": 0, "threads": 0, "pid": row["pid"], "pids": []})
                for key in ("cpu", "memory", "threads"):
                    one[key] += row[key]
                one["pids"].append(row["pid"])
            rows = list(together.values())
        else:
            rows = [{**r, "pids": [r["pid"]]} for r in rows]
        rows.sort(key=lambda r: r[self.by].lower() if self.by == "name" else r[self.by], reverse=self.down)
        self.layoutAboutToBeChanged.emit()
        old, new = self.persistentIndexList(), {(r["name"], r["pid"]): i for i, r in enumerate(rows)}
        moved = []
        for index in old:
            row = self.rows[index.row()] if index.row() < len(self.rows) else None
            at = new.get((row["name"], row["pid"])) if row else None
            moved.append(self.createIndex(at, index.column()) if at is not None else QModelIndex())
        self.rows = rows
        self.changePersistentIndexList(old, moved)
        self.layoutChanged.emit()

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        self.by, self.down = self.HEADS[column][1], order == Qt.SortOrder.DescendingOrder
        self.feed()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = 0) -> Any:
        return self.HEADS[section][0] if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal else None

    def data(self, index: QModelIndex, role: int = 0) -> Any:
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        row, key = self.rows[index.row()], self.HEADS[index.column()][1]
        if role == Qt.ItemDataRole.DisplayRole:
            if key == "name":
                name = row["name"][:-4] if row["name"].lower().endswith(".exe") else row["name"]
                return f"{name}  ({len(row['pids'])})" if len(row["pids"]) > 1 else name
            if key == "cpu":
                return f"{row['cpu']:.1f}%"
            if key == "memory":
                return size(row["memory"])
            return str(row[key]) if key != "pid" or len(row["pids"]) == 1 else ""
        if role == Qt.ItemDataRole.BackgroundRole and key in ("cpu", "memory"):
            strong = min(1.0, row["cpu"] / 40) if key == "cpu" else min(1.0, row["memory"] / 3e9)
            if strong > 0.02:
                color = QColor(look.colors[0 if strong < 0.45 else 1 if strong < 0.8 else 2])
                color.setAlpha(round(25 + 95 * strong))
                return color
        if role == Qt.ItemDataRole.TextAlignmentRole and key != "name":
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        return None


class Graph(QWidget):
    def __init__(self, title: str, whole: bool = True):
        super().__init__()
        self.setMinimumSize(260, 150)
        self.title, self.said, self.whole = title, "", whole
        self.past: deque[float] = deque([0.0] * 80, 80)
        self.second: deque[float] = deque([0.0] * 80, 80)

    def add(self, value: float, said: str, second: float = 0) -> None:
        self.past.append(value)
        self.second.append(second)
        self.said = said
        self.update()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        room = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        paint.setPen(QPen(QColor(140, 180, 255, 45), 1))
        paint.setBrush(QColor(4, 8, 22, 125))
        paint.drawRoundedRect(room, 10, 10)
        font = paint.font()
        font.setFamilies(["Nebula UI", "Segoe UI"])
        font.setPixelSize(14)
        font.setBold(True)
        paint.setFont(font)
        paint.setPen(QColor("#ffffff"))
        paint.drawText(room.adjusted(14, 10, -14, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, self.title)
        paint.drawText(room.adjusted(14, 10, -14, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, self.said)
        field = room.adjusted(1, 44, -1, -8)
        paint.setPen(QPen(QColor(140, 180, 255, 26), 1))
        for line in range(4):
            at = field.top() + field.height() * line / 3
            paint.drawLine(QPointF(field.left(), at), QPointF(field.right(), at))
        top = 100.0 if self.whole else max(1024.0 * 50, max(self.past), max(self.second)) * 1.15
        for values, fill in ((self.second, False), (self.past, True)):
            if not fill and not any(values):
                continue
            path = QPainterPath()
            for index, value in enumerate(values):
                spot = QPointF(field.left() + field.width() * index / 79, field.bottom() - field.height() * min(1.0, value / top))
                path.moveTo(spot) if index == 0 else path.lineTo(spot)
            pen = QPen(look.gradient(field.left(), 0, field.right(), 0, 255 if fill else 120), 2.2 if fill else 1.4)
            paint.setPen(pen)
            paint.setBrush(Qt.BrushStyle.NoBrush)
            paint.drawPath(path)
            if fill:
                path.lineTo(field.right(), field.bottom())
                path.lineTo(field.left(), field.bottom())
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(look.gradient(field.left(), 0, field.right(), 0, 45))
                paint.drawPath(path)


class Cores(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(92)
        self.values: list[float] = []

    def paintEvent(self, a0: Any) -> None:
        if not self.values:
            return
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(Qt.PenStyle.NoPen)
        wide = self.width() / len(self.values)
        high = self.height() - 4
        for index, value in enumerate(self.values):
            room = QRectF(index * wide + 2, 2, max(2.0, wide - 4), high)
            paint.setBrush(QColor(140, 180, 255, 26))
            paint.drawRoundedRect(room, 4, 4)
            up = max(3.0, high * value / 100)
            paint.setBrush(look.gradient(0, 0, self.width(), 0))
            paint.drawRoundedRect(QRectF(room.left(), room.bottom() - up, room.width(), up), 4, 4)


def _heat(degrees: int) -> str:
    from nebula_apps import choices

    if not degrees:
        return ""
    return f"{degrees}°C   " if choices.metric() else f"{degrees * 9 / 5 + 32:.0f}°F   "


class Tasks(NebulaWindow):
    app_name, app_code = "Tasks", "\ue9d9"

    def __init__(self, page: str = ""):
        super().__init__("Tasks", (960, 700), (620, 420))
        whole = QVBoxLayout()
        whole.setContentsMargins(14, 0, 14, 12)
        whole.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.modes = {}
        for name in ("Programs", "Graphs"):
            self.modes[name] = button(name, lambda name=name: self.mode(name), "nav")
            row.addWidget(self.modes[name])
        row.addWidget(button("Startup apps", lambda: self.wish("settings apps"), "nav"))
        row.addStretch(1)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a program")
        self.find.setClearButtonEnabled(True)
        self.find.setMaximumWidth(260)
        row.addWidget(self.find, 1)
        self.group = button("\ue8fd", self._group, "tool", "One line per app")
        row.addWidget(self.group)
        self.end = button("End task", self.end_task, "main")
        self.end.setEnabled(False)
        row.addWidget(self.end)
        whole.addLayout(row)
        self.pages = QStackedWidget()
        whole.addWidget(self.pages, 1)

        self.model = Table(self)
        self.view = QTreeView()
        self.view.setModel(self.model)
        self.view.setRootIsDecorated(False)
        self.view.setUniformRowHeights(True)
        self.view.setSortingEnabled(True)
        self.view.sortByColumn(2, Qt.SortOrder.DescendingOrder)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._menu)
        self.view.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.view.header().setStretchLastSection(False)
        self.view.header().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft)
        for column, wide in ((1, 90), (2, 110), (3, 90), (4, 80)):
            self.view.header().resizeSection(column, wide)
        self.view.selectionModel().selectionChanged.connect(lambda *_: self.end.setEnabled(bool(self.chosen())))
        self.pages.addWidget(self.view)

        graphs = QWidget()
        grid = QGridLayout(graphs)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(10)
        self.cpu, self.memory = Graph("CPU"), Graph("Memory")
        self.disk, self.net = Graph("Disk", False), Graph("Network", False)
        self.gpu = Graph("GPU")
        self.gpu.hide()
        self.grid = grid
        for index, part in enumerate((self.cpu, self.memory, self.disk, self.net)):
            grid.addWidget(part, index // 2, index % 2 * 3, 1, 3)
        self.cores = Cores()
        grid.addWidget(label("Every CPU thread", "h2"), 2, 0, 1, 6)
        grid.addWidget(self.cores, 3, 0, 1, 6)
        for column in range(6):
            grid.setColumnStretch(column, 1)
        grid.setRowStretch(0, 1)
        grid.setRowStretch(1, 1)
        self.pages.addWidget(graphs)
        self.said = label("One moment...", "foot")
        whole.addWidget(self.said)
        self.body.addLayout(whole, 1)
        self.find.textChanged.connect(self._filter)
        QShortcut(QKeySequence("Ctrl+F"), self, self.find.setFocus)
        QShortcut(QKeySequence("Delete"), self.view, self.end_task)
        mark(self.group, True)
        self.mode("Graphs" if page == "graphs" else "Programs")
        self.watcher = Watcher(self)
        self.watcher.fresh.connect(self._fresh)

    def wish(self, what: str) -> None:
        from nebula_apps import hub

        hub.open_app(what)

    def mode(self, name: str) -> None:
        for key, part in self.modes.items():
            mark(part, key == name)
        self.pages.setCurrentIndex(0 if name == "Programs" else 1)
        for part in (self.find, self.group, self.end):
            part.setVisible(name == "Programs")

    def _group(self) -> None:
        self.model.group = not self.model.group
        mark(self.group, self.model.group)
        self.model.feed()

    def _filter(self, text: str) -> None:
        self.model.words = text.lower().strip()
        self.model.feed()

    def _fresh(self, rows: list[dict[str, Any]], facts: dict[str, Any]) -> None:
        if not self.isMinimized():
            self.model.feed(rows)
        cpu = sum(facts["cores"]) / max(1, len(facts["cores"]))
        self.cpu.add(cpu, f"{cpu:.0f}%")
        self.memory.add(facts["memory"], f"{size(facts['used'])} of {size(facts['total'])}")
        if card := facts.get("gpu"):
            if self.gpu.isHidden():  # there is one, so it gets a place next to the others
                for index, part in enumerate((self.cpu, self.gpu, self.memory)):
                    self.grid.addWidget(part, 0, index * 2, 1, 2)
                self.gpu.show()
            self.gpu.add(card.utilization, f"{card.utilization:.0f}%   {_heat(card.temp)}{size(card.mem_used)}")
        self.disk.add(facts["read"], f"{size(facts['read'])}/s read, {size(facts['write'])}/s write", facts["write"])
        self.net.add(facts["down"], f"{size(facts['down'])}/s down, {size(facts['up'])}/s up", facts["up"])
        self.cores.values = facts["cores"]
        self.cores.update()
        hours, rest = divmod(int(facts["since"]) // 60, 60)
        self.said.setText(f"{len(rows)} programs running     CPU {cpu:.0f}%     Memory {facts['memory']:.0f}%     On for {hours} h {rest} min")

    def chosen(self) -> list[dict[str, Any]]:
        picks = self.view.selectionModel()
        return [self.model.rows[i.row()] for i in picks.selectedRows(0) if i.row() < len(self.model.rows)] if picks else []

    def end_task(self) -> None:
        rows = self.chosen()
        if not rows:
            return
        if vital := [r["name"] for r in rows if r["name"].lower() in VITAL]:
            Ask(self, f"{win.SYSTEM} needs this one", f"Ending {vital[0]} would crash your PC, so it stays.", [("OK", None)])
            return

        def end() -> None:
            failed = 0
            for pid in (pid for row in rows for pid in row["pids"]):
                try:
                    psutil.Process(pid).terminate()
                except psutil.NoSuchProcess:
                    pass
                except (psutil.Error, OSError):
                    failed += 1
            toast(self, f"{win.SYSTEM} did not allow that. It may need admin rights." if failed else "Ended")

        names = ", ".join(r["name"] for r in rows[:3]) + (f" and {len(rows) - 3} more" if len(rows) > 3 else "")
        Ask(self, f"End {names}?", "Anything you did not save in it is lost.", [("End it", end), ("Cancel", None)])

    def _menu(self, spot: Any) -> None:
        rows = self.chosen()
        if not rows:
            return
        first = rows[0]
        try:
            path = psutil.Process(first["pids"][0]).exe()
        except (psutil.Error, OSError):
            path = ""
        menu = QMenu(self)
        for name, action, on in (
            ("End task\tDel", self.end_task, True),
            ("Show the file", lambda: self.wish(f"files {os.path.dirname(path)}"), bool(path)),
            ("Properties", lambda: win.properties(path), bool(path)),
            ("Copy path", lambda: QApplication.clipboard().setText(path), bool(path)),  # type: ignore[union-attr]
            ("Look it up online", lambda: win.open_it(f"https://www.google.com/search?q={first['name'].replace(' ', '+')}"), True),
        ):
            item = menu.addAction(name)
            item.setEnabled(on)  # type: ignore[union-attr]
            item.triggered.connect(lambda _=False, action=action: action())  # type: ignore[union-attr]
        vital = any(row["name"].lower() in VITAL for row in rows)
        speed = QMenu("How important it is", menu)
        speed.setEnabled(not vital and hasattr(psutil, "HIGH_PRIORITY_CLASS"))
        for name, level in (("More than others", "HIGH_PRIORITY_CLASS"), ("Normal", "NORMAL_PRIORITY_CLASS"), ("Less than others", "BELOW_NORMAL_PRIORITY_CLASS"), ("Only when nothing else runs", "IDLE_PRIORITY_CLASS")):
            item = speed.addAction(name)
            item.triggered.connect(lambda _=False, level=level: self._each(rows, lambda p: p.nice(getattr(psutil, level)), "Done, until it is closed"))  # type: ignore[union-attr]
        menu.addMenu(speed)
        for name, step in (("Pause it", "suspend"), ("Go on again", "resume")):
            item = menu.addAction(name)
            item.setEnabled(not vital)  # type: ignore[union-attr]
            item.triggered.connect(lambda _=False, step=step: self._each(rows, lambda p: getattr(p, step)(), "Paused. It does nothing until you let it go on." if step == "suspend" else "It goes on"))  # type: ignore[union-attr]
        menu.exec(self.view.viewport().mapToGlobal(spot))

    def _each(self, rows: list[dict[str, Any]], what: Callable[[psutil.Process], Any], said: str) -> None:
        failed = 0
        for pid in (pid for row in rows for pid in row["pids"]):
            try:
                if pid != os.getpid():  # this window can't wake itself up again
                    what(psutil.Process(pid))
            except psutil.NoSuchProcess:
                pass
            except (psutil.Error, OSError):
                failed += 1
        toast(self, f"{win.SYSTEM} did not allow that. It may need admin rights." if failed else said)

    def closeEvent(self, a0: Any) -> None:
        self.watcher.stop.set()
        super().closeEvent(a0)
