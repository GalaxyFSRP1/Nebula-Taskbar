"""More of what the settings do themselves: sound, messages, apps, updates, security, looks and the tools of the PC."""

import logging
import os
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QFileDialog, QLineEdit, QProgressBar, QWidget

from nebula_apps import win
from nebula_apps.look import Ask, Switch, button, label, look, read_json, toast
from nebula_apps.pages import Row
from nebula_apps.routine_page import _line
from nebula_apps.set_page import Place, SetParts, side

if TYPE_CHECKING:
    from nebula_apps.settings import Settings

log = logging.getLogger("nebula")


class SetMore(SetParts):
    # ------------------------------------------------ sound and messages

    def _part_microphone(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from core.widgets.services.microphone.service import AudioInputService
        from nebula_apps.settings import Pick, Slide, card, safe

        service = AudioInputService()
        try:
            mic = service.get_microphone_interface()
        except Exception:
            log.warning("No microphone", exc_info=True)
            mic = None
        if mic is None:
            return [card("Microphone", "None found.", None, "\ue720")]

        def loud(value: int) -> None:
            if (now := service.get_microphone_interface()) is not None:
                now.SetMasterVolumeLevelScalar(value / 100, None)

        def mute(off: bool) -> None:
            if (now := service.get_microphone_interface()) is not None:
                now.SetMute(int(not off), None)

        on = Switch(not mic.GetMute())
        on.changed.connect(lambda now: safe(mute, now))
        parts = [card("Microphone", "Off means nobody hears you.", _line(Slide(0, 100, "%", round(mic.GetMasterVolumeLevelScalar() * 100), lambda v: safe(loud, v)), on), "\ue720")]
        if inputs := [(name or "Microphone", key) for key, name in service.get_all_devices()]:

            def choose(key: str) -> None:
                service.set_default_device(key)
                service._invalidate_cache()
                QTimer.singleShot(600, self.again)

            parts.append(card("Record sound with", "", Pick(inputs, service.get_default_device_id(), lambda key: safe(choose, key))))
        return parts

    def _part_senders(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def show(all_: list[dict[str, Any]]) -> list[QWidget]:
            parts = []
            for one in all_:
                part = self._slow_switch(one["on"], lambda on, key=one["key"]: self._do(lambda: do.set_sender(key, on), None, ""))
                parts.append(card(one["name"], "", part))
            return parts or [card("Nobody sent anything yet")]

        return self._fold("Which programs may send messages", "Turn off the ones that bother you.", do.senders, show, sign="\uea8f")

    # ------------------------------------------------ apps

    def _part_defaults(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        do = side()

        def show(all_: list[tuple[str, str, str, Any]]) -> list[QWidget]:
            parts: list[QWidget] = []
            for title, kind, now, fits in all_:
                if fits is None:
                    parts.append(card(title, now, button("Change", lambda kind=kind: self._do(lambda: do.choose_program(kind), lambda: QTimer.singleShot(8000, place.look), "Pick one there, then press Always"))))
                else:
                    known = fits if now in [f[1] for f in fits] else [("None", now), *fits]
                    parts.append(card(title, "", Pick(known, now, lambda program, kind=kind: self._do(lambda: do.set_default(kind, program), place.look))))
            return parts or [card("Nothing found")]

        place = Place(do.defaults, show)
        return [place]

    def _part_storestart(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def show(all_: list[dict[str, Any]]) -> list[QWidget]:
            return [card(one["name"], "Fixed by your company" if one["fixed"] else "From the Store", None if one["fixed"] else self._slow_switch(one["on"], lambda on, path=one["path"]: self._do(lambda: do.set_store_startup(path, on), None, ""))) for one in all_] or [label("No app from the Store starts by itself.", "dim")]

        return [Place(do.store_startup, show)]

    def _part_storeapps(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def show(all_: list[dict[str, str]]) -> list[QWidget]:
            parts = []
            for one in all_:
                gone = lambda one=one: self._sure(f"Uninstall {one['name']}?", "What it saved on this PC goes too.", "Uninstall", lambda: self._do(lambda: do.store_do(one["full"], "remove"), place[1].look, "Uninstalled", "Uninstalling..."))  # type: ignore[attr-defined]  # noqa: E731
                again = lambda one=one: self._sure(f"Reset {one['name']}?", "It starts like new. You may have to sign in again.", "Reset", lambda: self._do(lambda: do.store_do(one["full"], "reset"), None, "It is like new"))  # noqa: E731
                parts.append(card(one["name"], one["version"], self._more(("Uninstall", gone), ("Reset it", again))))
            return parts

        place = self._fold("Apps from the Store", "Remove or reset them.", do.store_apps, show, sign="\ue71d")
        return place

    def _part_features(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def show(all_: list[dict[str, Any]]) -> list[QWidget]:
            return [card(one["name"], one["text"], self._slow_switch(one["on"], lambda on, one=one: self._do(lambda: do.set_feature(one["key"], on), place[1].look, "Done. It works after a restart", "This takes a few minutes..."))) for one in all_]  # type: ignore[attr-defined]

        place = self._fold("Extra parts of Windows", "Linux inside Windows, virtual machines, parts for old games.", do.features, show, sign="\uea86")
        return place

    def _part_gpu(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        do = side()
        ways = [("Windows decides", 0), ("Saves power", 1), ("Fast", 2), ("Take it off the list", -1)]

        def add() -> None:
            path, _kind = QFileDialog.getOpenFileName(self, "Which program?", os.environ.get("PROGRAMFILES", ""), "Programs (*.exe)")
            if path:
                do.set_gpu(os.path.normpath(path), 2)
                self.again()

        def choose(path: str, way: int) -> None:
            do.set_gpu(path, None if way < 0 else way)
            self.again()

        parts: list[QWidget] = [card("Graphics card for a program", "For laptops with two of them.", button("Add a program", add), "\ue7f4")]
        for path, way in do.gpu_apps():
            parts.append(card(os.path.basename(path) if "\\" in path else path.split("_")[0], path, Pick(ways, way, lambda w, path=path: choose(path, w))))
        parts.append(card("Better games in a window", "Less delay for older games that don't fill the screen.", self._slow_switch(do.gpu_switch("SwapEffectUpgradeEnable"), lambda on: do.set_gpu_switch("SwapEffectUpgradeEnable", on))))
        parts.append(card("Variable refresh rate", "Smoother games, when your screen can do it.", self._slow_switch(do.gpu_switch("VRROptimizeEnable"), lambda on: do.set_gpu_switch("VRROptimizeEnable", on))))
        return parts

    # ------------------------------------------------ updates

    def _part_winupdate(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card, size

        do = side()
        state: dict[str, Any] = {"busy": False}

        def ready(all_: list[dict[str, Any]] | None) -> list[QWidget]:
            if do.wait_restart():
                first: list[QWidget] = [card("Restart to finish", "An update is waiting for it.", button("Restart now", lambda: self._sure("Restart now?", "Save your work first.", "Restart", lambda: win.quiet("shutdown", "/r", "/t", "0")), "main"), "\ue895")]
            else:
                first = []
            if all_ is None:
                return [*first, card("Windows could not look for updates", "Are you online?", button("Try again", place.look))]
            if not all_:
                return [*first, card("Everything is up to date", "Checked just now.", button("Look again", lambda: (place.fill([]), place.look())), "\ue73e")]
            must, extra = [u for u in all_ if not u["extra"]], [u for u in all_ if u["extra"]]
            parts = first
            if must:
                parts.append(card(f"{len(must)} updates are ready" if len(must) > 1 else "1 update is ready", "You can keep working.", button("Install", lambda: install([u["id"] for u in must]), "main"), "\ue895"))
            for one in must + extra:
                hint = "   ".join(t for t in ("Driver" if one["driver"] else "", "Only if you want it" if one["extra"] else "", size(one["size"]) if one["size"] else "") if t)
                parts.append(card(one["title"], hint, button("Install", lambda one=one: install([one["id"]])) if one["extra"] else None))
            return parts

        def install(ids: list[str]) -> None:
            if state["busy"]:
                return
            state["busy"] = True
            bar, words = QProgressBar(), label("Getting them...", "dim", True)
            bar.setTextVisible(False)
            bar.setRange(0, 0)
            place.turn += 1
            place.fill([card("Installing", "Windows asks once whether that is all right. It can take a while."), words, bar])
            clock = QTimer(bar)

            def tell() -> None:
                now = read_json(do.progress_file(), {})
                if now.get("text"):
                    bar.setRange(0, max(1, int(now["all"])) * 2)
                    bar.setValue(int(now["n"]) * 2 - 1)
                    words.setText(f"{now['n']} of {now['all']}: {now['text']}")

            clock.timeout.connect(tell)
            clock.start(1500)

            def after() -> None:
                state["busy"] = False
                end = str(read_json(do.progress_file(), {}).get("end") or "")
                try:
                    clock.stop()
                    place.fill([])
                    place.look()
                    if end not in ("", "done"):
                        toast(self, "Restart to finish" if end == "restart" else end)
                except RuntimeError:
                    pass  # the page is closed. It goes on without us

            self._do(lambda: do.install_updates(ids), after, "")

        place = Place(do.updates, ready, "Asking Microsoft for updates. This can take a minute...")
        return [place]

    def _part_updateset(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        do = side()
        until, (start, end) = do.paused(), do.active_hours()
        wait = Pick(([("No", 0)] if not until else [(f"Until {until}", -1), ("Go on now", 0)]) + [(f"{w} week" + ("s" if w > 1 else ""), 7 * w) for w in range(1, 6)], -1 if until else 0, lambda days: self._do(lambda: do.pause(days), self.again) if days >= 0 else None)
        clock = [(f"{h}:00", h) for h in range(24)]
        first, last = Pick(clock, start, lambda _: save.show()), Pick(clock, end, lambda _: save.show())
        save = button("Save", lambda: self._do(lambda: do.set_active_hours(first.currentData(), last.currentData()), self.again, "Saved"), "main")
        save.hide()

        def show(all_: list[dict[str, Any]]) -> list[QWidget]:
            return [card(str(one["title"]), str(one["day"]) + ("" if one["good"] else "   did not install")) for one in all_] or [card("Nothing yet")]

        return [card("Pause updates", "", wait, "\ue769"), card("When you use this PC", "Windows does not restart by itself in this time. 18 hours at most.", _line(first, last, save)), *self._fold("What was installed", "The last 60 updates.", do.update_history, show)]

    def _part_programs(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def show(all_: list[dict[str, str]] | None) -> list[QWidget]:
            if all_ is None:
                return [card("This needs winget", "Get App Installer in the Microsoft Store.")]

            def everything() -> str:
                bad = [one["name"] for one in all_ if do.update_program(one["id"])]
                return "These did not: " + ", ".join(bad) if bad else ""

            act = lambda one: self._do(lambda: do.update_program(one["id"]), place[1].look, "Updated", f"Updating {one['name']}...")  # type: ignore[attr-defined]  # noqa: E731
            parts = [card(one["name"], one["text"], button("Update", lambda one=one: act(one))) for one in all_]
            if len(all_) > 1:
                parts.insert(0, card(f"{len(all_)} have a newer version", "", button("Update all", lambda: self._do(everything, place[1].look, "All updated", "Updating all of them. You can keep working..."), "main")))  # type: ignore[attr-defined]
            return parts or [card("All your programs are up to date", "", None, "\ue73e")]

        place = self._fold("Updates for your programs", "Newer versions of the programs you have.", do.programs_to_update, show, "Look", "\ue896", "Looking through your programs...")
        return place

    # ------------------------------------------------ security and privacy

    def _part_guard(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def walls(all_: list[tuple[str, bool]]) -> list[QWidget]:
            names = {"Domain": "Firewall at work", "Private": "Firewall at home", "Public": "Firewall in other places"}

            def flip(name: str, on: bool) -> None:
                go = lambda: self._do(lambda: do.set_firewall(name, on), place.look)  # noqa: E731
                if on:
                    go()
                else:
                    Ask(self, "Turn the firewall off?", "Other computers in the network can reach your PC then.", [("Turn it off", go), ("Keep it on", place.look)])

            return [card(names.get(name, name), "", self._slow_switch(on, lambda now, name=name: flip(name, now)), "\uea18") for name, on in all_]

        place = Place(do.firewall, walls)
        look_ = card("Look for viruses", "A quick look with Windows Defender, some minutes. You can keep working.", button("Start", lambda: self._do(do.scan, self.again, "Nothing found", "Looking...")))
        return [*self._later_pairs(do.guard), look_, place]

    def _part_encrypted(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        return self._later_pairs(lambda: side().encrypted() or [("Encryption", "This PC does not have it")])

    def _part_used(self: "Settings", row: Row) -> list[QWidget]:  # type: ignore[misc]
        do = side()
        return self._fold(row.title, row.hint, lambda: do.who_used(row.more), lambda all_: [self._pairs(all_ or [("Nobody", "yet")])])

    # ------------------------------------------------ looks

    def _part_lockpicture(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def pick() -> None:
            path, _kind = QFileDialog.getOpenFileName(self, "Picture for the lock screen", win.known_folder("Pictures"), "Pictures (*.png *.jpg *.jpeg *.bmp)")
            if path:
                self._do(lambda: do.set_lock_picture(os.path.normpath(path)), None, "Win+L shows it")

        same = button("Same as the desktop", lambda: self._do(lambda: do.set_lock_picture(win.wallpaper()), None, "Win+L shows it"))
        return [card("Lock screen", "The picture before you sign in.", _line(same, button("Pick a picture", pick)), "\ue72e")]

    def _part_accent(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()
        colors = [look.colors[0], look.colors[1], "#0078d4", "#744da9", "#c30052", "#e81123", "#ff8c00", "#ffb900", "#107c10", "#00b7c3", "#69797e"]
        dots = []
        for color in colors:
            dot = button("", lambda color=color: self._do(lambda: do.set_accent(color), None), tip=color)
            dot.setFixedSize(26, 26)
            dot.setStyleSheet(f"QPushButton {{ background: {color}; border: 1px solid rgba(255, 255, 255, 60); border-radius: 13px; min-width: 0; padding: 0; }} QPushButton:hover {{ border: 2px solid white; }}")
            dots.append(dot)
        return [card("Accent color of Windows", "The first two are the ones of your theme.", _line(*dots), "\ue790")]

    # ------------------------------------------------ this PC

    def _part_name(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        import platform

        from nebula_apps.settings import card

        do = side()
        ask = lambda: Ask(self, "Name of this PC", "Other devices see it under this name. Letters, numbers and dashes.", [("Rename", lambda text: self._do(lambda: do.rename_pc(text.strip()), None, "Done. It counts after a restart")), ("Cancel", None)], platform.node())  # noqa: E731
        return [card("Name of this PC", platform.node(), button("Rename", ask))]

    def _part_activated(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()
        ask = lambda: Ask(self, "Your product key", "25 letters and numbers.", [("Use it", lambda text: self._do(lambda: do.use_key(text.strip()), self.again, "Windows took it")), ("Cancel", None)], "")  # noqa: E731
        return [*self._later_pairs(do.activated), card("Another product key", "", button("Type it", ask))]

    def _part_disks(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        def show(all_: list[dict[str, Any]]) -> list[QWidget]:
            return [card(one["name"], one["text"], label(one["state"], "" if one["good"] else "big"), "\ueda2") for one in all_]

        return [Place(side().disks, show)]

    def _part_ill(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        return self._fold("Hardware with a problem", "Devices that Windows could not start.", side().ill_devices, lambda all_: [card(one["name"], one["text"], None, "\ue7ba") for one in all_] or [card("All of it works", "", None, "\ue73e")], "Check")

    def _part_services(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import Pick, card

        do = side()

        def show(all_: list[dict[str, Any]]) -> list[QWidget]:
            field = QLineEdit()
            field.setPlaceholderText(f"Find one of {len(all_)}")
            place = Place(lambda: None, lambda _: [], "", False)

            def fill(text: str = "") -> None:
                words = text.lower()
                some = [s for s in all_ if words in f"{s['title']} {s['name']}".lower()][:40]
                place.fill([make(one) for one in some])

            def make(one: dict[str, Any]) -> QWidget:
                def act(what: str) -> None:
                    self._do(lambda: do.service_do(one["name"], what), lambda: (one.update(on=what != "stop") if what in ("start", "stop", "again") else one.update(start=what), fill(field.text())))

                on = Switch(one["on"])
                on.changed.connect(lambda now: act("start" if now else "stop"))
                start = one["start"] if one["start"] in ("Auto", "Manual", "Disabled") else "Manual"
                ways = [("By itself", "Auto"), ("When needed", "Manual"), ("Never", "Disabled")]
                return card(one["title"], one["name"], _line(Pick([w for w in ways if not win.LINUX or w[1] != "Manual"], start, act), on))

            wait = QTimer(field)
            wait.setSingleShot(True)
            wait.setInterval(200)
            wait.timeout.connect(lambda: fill(field.text()))
            field.textChanged.connect(lambda _: wait.start())
            fill()
            return [field, place]

        return self._fold("Services", "Programs that work in the background. Careful, some of them are needed.", do.services, show, sign="\ue90f")

    def _part_problems(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        def show(all_: list[dict[str, str]]) -> list[QWidget]:
            return [card(f"{one['name']}   {one['many']} times" if one["many"] != "1" else one["name"], f"{one['when']}   {one['text']}") for one in all_] or [card("Nothing went wrong", "", None, "\ue73e")]

        return self._fold("What went wrong lately", "Errors of the last three days. A few are normal.", side().problems, show, sign="\ue7ba")

    def _part_restore(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()
        return [card("Make a restore point", "Before you try something risky. Windows makes one a day at most.", button("Make one", lambda: self._do(do.restore_point, None, "Made", "This takes a minute...")), "\ue895")]

    def _part_variables(self: "Settings", _: Row) -> list[QWidget]:  # type: ignore[misc]
        from nebula_apps.settings import card

        do = side()

        def save(name: str, text: str | None) -> None:
            do.set_variable(name, text)
            place[1].look()  # type: ignore[attr-defined]
            toast(self, "Saved. Programs you start now see it")

        def show(all_: list[tuple[str, str]]) -> list[QWidget]:
            def edit(name: str, text: str) -> None:
                Ask(self, name, "Put ; between folders.", [("Save", lambda new: save(name, new)), ("Cancel", None)], text)

            new = lambda: Ask(self, "Name", "Like JAVA_HOME", [("Next", lambda name: edit(name.strip(), "") if name.strip() and "=" not in name else None), ("Cancel", None)], "")  # noqa: E731
            parts: list[QWidget] = [card("Add one", "", button("Add", new))]
            for name, text in all_:
                gone: Callable[[], Any] = lambda name=name: self._sure(f"Remove {name}?", "Programs that need it may stop working.", "Remove", lambda: save(name, None))  # noqa: E731
                parts.append(card(name, text if len(text) < 140 else text[:137] + "...", _line(button("Change", lambda name=name, text=text: edit(name, text)), self._more(("Remove", gone)))))
            return parts

        place = self._fold("Environment variables", "PATH and others, for your user.", do.variables, show, sign="\ue943")
        return place

    def _part_deep(self: "Settings", row: Row) -> list[QWidget]:  # type: ignore[misc]
        """A switch for the whole PC, so Windows asks whether that is all right."""
        from nebula_apps.settings import card

        do = side()
        path, name, on, off, start = row.more
        part = Switch(do.machine(path, name, start) == on)

        def after() -> None:
            part.set(do.machine(path, name, start) == on)

        part.changed.connect(lambda now: self._do(lambda: do.set_machine((path, name, on if now else off)), after))
        return [card(row.title, row.hint, part)]
