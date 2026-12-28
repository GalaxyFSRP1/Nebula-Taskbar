"""How it starts on Linux: the bar, the apps, the shortcuts and everything that looks at the clock, in one program."""

import logging
import os
import signal
import sys
import time
from typing import Any

log = logging.getLogger("nebula")
HELP = """nebula             starts the bar
nebula settings    opens something: files, notepad, calculator, clock, pictures, tasks, theme, shot, clips, wheel, shelf, qr, phone, ruler, emoji, draw, zoom, texts,
                   apps, calendar, music, recorder, notes, paint, terminal, space, fonts, runbox, gallery, speed, colors, games, habits, twins,
                   todo, plans, birthdays, contacts, links, stash, quick, backup, connection, beats, pdf, tidy, ideas, recipes, diary, sounds, learn, walls, convert, passwords, money, work, prices, compare, weather, news, layouts, regex, data, markdown, typing, cron, subnet, readability, contrast, morse, cipher, pods, number, palette, datelab, gradient, lorem, chance, samplelab, visionlab, tablelab, chartlab, calculator graph, calculator money
nebula shot        a screenshot: shot again, shot wait 5, shot screen, shot text, shot color, shot pin, shot gif
nebula bar search  opens a part of the bar: drawer, search, status, weather, media, volume, wifi, clock, control_center...
nebula do game     does something: game, wallpaper, colors, dark, cards, sky, overlay, awake, calm, mouse, standby, mic, bright up, layout 1, layout back, todo <words>, plan <words>, event <words>, birthday <name and day>, text <its short word>, idea <words>, recipe <name>, diary <words>, backup, spent <12.50 lunch>, earned <800 salary>, work, read, routine <name>
nebula waybar add  puts our buttons on Waybar (remove takes them away, show only shows the lines)
nebula keys niri   lines for the settings of your desktop, where the shortcuts can't be set by us
nebula doctor      shows the compositor, bar and popup renderers, popup keyboard,
                   layer-shell surfaces, Wayland connection reason, reconnects and errors
nebula perf        measures the bar's whole process tree (PSS, RSS, CPU, growth over time)
nebula --perf      starts the bar and writes performance samples to the perf log
nebula --restart   starts the bar again
nebula --quit      stops it
nebula --update    gets the newest version
nebula --uninstall takes it away
nebula --version   the version"""


def _surroundings() -> None:
    """Before Qt is loaded."""
    # A bar has to know where windows are, stay on top and hold keys. On Wayland a normal program may not, but
    # through Xwayland it can do almost all of it, and the desktop itself tells the rest.
    if os.environ.get("DISPLAY") and "NEBULA_PLATFORM" not in os.environ:
        os.environ["QT_QPA_PLATFORM"] = "xcb"
    elif wish := os.environ.get("NEBULA_PLATFORM"):
        os.environ["QT_QPA_PLATFORM"] = wish
    os.environ.pop("QT_STYLE_OVERRIDE", None)
    os.environ.pop("QT_QPA_PLATFORMTHEME", None)  # themes of the desktop change our sizes and colors
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    from nebula_apps import win

    os.environ["YASB_CONFIG_HOME"] = win._config()
    for folder in (win.HOME, os.path.join(win._config(), "nebula")):
        os.makedirs(folder, exist_ok=True)


def _bar(name: str) -> None:
    from nebula_bar import popups

    name, _, popups.side = name.partition(" ")
    popups.toggle({"battery": "control_center", "home_menu": "home"}.get(name, name))


ACTIONS = {
    "toggle_menu": "", "toggle_launchpad": "", "toggle_calendar": "", "toggle_quick_launch": "", "toggle_task_view": "", "toggle_gallery": "",
    "toggle_shortcuts": "shortcuts", "toggle_history": "history", "toggle_mixer": "",
}  # fmt: skip


def _act(kind: str, what: str) -> None:
    """What a shortcut does."""
    from nebula_bar import actions
    from nebula_bar.focus import focus
    from nebula_bar.players import players
    from nebula_bar.sound import sound

    if kind == "own":
        actions.do(what)
        return
    if kind == "switch":
        from nebula_apps import hub

        hub.switcher().step(int(what))
        return
    part, _, action = what.partition("/")
    if action in ("toggle_mute", "toggle_mic_mute", "mute"):
        sound().flip_mic() if part == "microphone" else sound().flip_mute()
    elif action in ("toggle_play_pause", "play_pause"):
        players().do("play")
    elif action in ("toggle_timer", "toggle_pomodoro", "start_stop"):
        focus().toggle()
    elif action in ("snip", "screenshot"):
        from nebula_apps import hub

        hub.shot("area")
    elif action.startswith("toggle") or action.startswith("open"):
        _bar(ACTIONS.get(action) or part)
    else:
        log.warning("Nobody knows %s", what)


def _heard(text: str) -> None:
    """From another copy of this program, for example one that a shortcut of the desktop started."""
    from nebula_apps import hub
    from nebula_bar import actions
    from nebula_bar.shortcuts import now
    from nebula_apps.keys import tidy

    if text == "quit":
        hub._leave()
    elif text == "windows":
        _bar("windows")
    elif text.startswith("bar "):
        _bar(text[4:].strip())
    elif text.startswith("@"):
        actions.do(text)
    elif text == "play":
        from nebula_bar.players import players

        players().do("play")
    elif text == "focus":
        from nebula_bar.focus import focus

        focus().toggle()
    elif text.startswith("press "):  # nebula press ctrl+alt+x, for desktops where we can't hold keys
        if now is not None:
            now._do(tidy(text[6:]))
    elif text.startswith("open "):
        hub.open_app(text[5:])
    else:
        hub.open_app(text)


def _version() -> str:
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "version.txt"), encoding="utf-8") as file:
            return file.read().strip()
    except OSError:
        return "?"


def main(words: list[str]) -> int:
    if words[:1] == ["perf"]:
        # Pure /proc measurement: no Qt, no display and no running bar needed.
        from nebula_bar.perf import benchmark

        return benchmark(words[1:])
    _surroundings()
    from nebula_apps import hub, win

    if words[:1] in (["--help"], ["-h"], ["help"]):
        print(HELP)
        return 0
    if words[:1] in (["--version"], ["-v"]):
        print(_version())
        return 0
    if words[:1] == ["waybar"]:
        from nebula_bar import waybar

        job = {"add": waybar.add, "remove": waybar.remove, "show": waybar.show}.get(words[1] if len(words) > 1 else "")
        print(job() if job else "nebula waybar add|remove|show")
        return 0 if job else 1
    if words[:1] == ["keys"]:
        from nebula_bar import lines

        return lines.main(words[1:])
    if words[:1] in (["doctor"], ["diagnose"], ["--diagnose"]):
        from nebula_bar.diagnose import report

        print(report())
        return 0
    if words[:1] == ["--quit"]:
        return 0 if win.send_to_hub("quit") else 1
    if words[:1] in (["--update"], ["--uninstall"]):
        script = os.path.join(win.HOME, "app", words[0][2:] + ".sh")
        if not os.path.isfile(script):
            print("This copy was not installed. Start linux/install.sh first.", file=sys.stderr)
            return 1
        os.execvp("bash", ["bash", script, *words[1:]])
    if words[:1] == ["--apply"]:
        return hub.main(words)
    again = words[:1] == ["--restart"]
    if again:
        words = []
        if win.send_to_hub("quit"):
            for _ in range(60):
                time.sleep(0.1)
                if not win.send_to_hub("keep"):
                    break
            time.sleep(0.3)
    # --perf is a switch for this process, not something to open as an app
    words = [w for w in words if w != "--perf"]
    words = [os.path.abspath(w) if len(w) > 2 and os.path.exists(w) else w for w in words]
    words = [w.removeprefix("file://") for w in words]
    wish = "" if words[:1] == ["--stay"] else " ".join(words)
    hub._notes()
    if "NEBULA_LOUD" in os.environ:
        logging.getLogger().addHandler(logging.StreamHandler())
        logging.getLogger().setLevel(logging.INFO)
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        print("There is no desktop here. Start this from inside your desktop.", file=sys.stderr)
        return 1
    if not win.only_one():
        if wish:
            for _ in range(40):
                if win.send_to_hub(wish):
                    return 0
                time.sleep(0.25)
            return 1
        print("The bar runs already. nebula --help shows what it can do.")
        return 0
    return _run(wish)


def _run(wish: str) -> int:
    from PyQt6.QtCore import QSocketNotifier, QTimer
    from PyQt6.QtGui import QFontDatabase
    from PyQt6.QtWidgets import QApplication

    from nebula_apps import hub, win
    from nebula_apps.look import art, config_dir
    from nebula_bar import actions, bar, desk, jobs, perf, programs, shortcuts, waybar
    from nebula_bar.facts import facts

    QApplication.setDesktopFileName("nebula-taskbar")
    app = QApplication(["nebula-taskbar"])
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("NebulaMapper")
    app.setStyle("Fusion")
    perf.start_sampler()  # does nothing unless --perf or NEBULA_PERF asked for it
    for folder in (os.path.join(config_dir(), "nebula", "fonts"), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")):
        if os.path.isdir(folder):
            for name in sorted(os.listdir(folder)):
                QFontDatabase.addApplicationFont(os.path.join(folder, name))
    desk.ready()
    jobs.ready()
    hub.card.said.connect(hub.card.show)
    hub.fresh.said.connect(hub._restyle)
    programs.theme_ready()
    win.listen(lambda text: desk.later(0, lambda: _safe(lambda: _heard(text))))

    bars = bar.Bars()
    bar.all_bars = bars
    shortcuts.now = shortcuts.Shortcuts(_act)
    over = actions.overlays()
    front: list[int] = [0]

    def used() -> None:
        now = desk.desk().front()
        if now is not None and now.hwnd != front[0]:
            front[0] = now.hwnd
            win.used(now.hwnd)

    desk.desk().changed.connect(used)
    actions.awake()

    if win.reg_get(win.OWN_KEY, "HidePanel", 1):
        from nebula_bar import power as panel

        QTimer.singleShot(900, lambda: panel.in_thread(lambda: _safe(lambda: panel.hide_panel(True))))

    timers: list[QTimer] = []

    def every(milliseconds: int, *calls: Any) -> None:
        timer = QTimer()
        for call in calls:
            timer.timeout.connect(lambda call=call: _safe(call))
        timer.start(milliseconds)
        timers.append(timer)

    from nebula_apps.clips import Keeper

    keeper = Keeper()  # it only keeps something when you turned that on
    routines = hub._Routines(hub._just_signed_in())
    every(15000, hub._slow_look)
    every(1000, hub._reminders, hub._bells, hub._cards)
    every(3000, hub._overlay)
    every(5000, routines.look, hub.paper.look, hub._lists, hub._line)
    every(60_000, hub._backups)
    QTimer.singleShot(2500, hub.bring_notes)
    every(2000, waybar.tell)
    every(60000, actions.awake)
    every(300000, facts().save)
    if win.reg_get(win.OWN_KEY, "AutoUpdate", 1):
        QTimer.singleShot(60_000, lambda: _safe(_updates))
    every(3 * 3600 * 1000, _updates)
    every(60_000, _install_update)
    # Bounded caches are cleared and freed arenas returned twice an hour, so long sessions stay flat.
    every(30 * 60 * 1000, perf.trim_memory)
    if wish:
        QTimer.singleShot(300, lambda: _safe(lambda: _heard(wish)))
    elif not os.path.exists(art("welcomed")):
        QTimer.singleShot(1800, lambda: _safe(_welcome))

    def stop(*_: Any) -> None:
        QTimer.singleShot(0, hub._leave)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    # Wake Python for signals through a socket pair instead of a timer firing twice a second forever.
    import socket

    signal_r, signal_w = socket.socketpair()
    signal_r.setblocking(False)
    signal_w.setblocking(False)
    old_wakeup = signal.set_wakeup_fd(signal_w.fileno())
    signal_watch = QSocketNotifier(signal_r.fileno(), QSocketNotifier.Type.Read)

    def woke(*_: Any) -> None:
        try:
            while signal_r.recv(512):
                pass
        except (BlockingIOError, OSError):
            pass

    signal_watch.activated.connect(woke)
    end = app.exec()
    signal_watch.setEnabled(False)
    try:
        signal.set_wakeup_fd(old_wakeup)
    except (ValueError, OSError):
        pass
    for line in (signal_r, signal_w):
        try:
            line.close()
        except OSError:
            pass
    from nebula_bar import power, sound

    for done in (shortcuts.now.close, facts().save, win.hang_up, lambda: power.hide_panel(False), waybar.quiet, lambda: sound.ears().stop() if hasattr(sound.ears(), "stop") else None, desk.desk().stop):
        _safe(done)
    del bars, keeper, over
    sys.stdout.flush()
    os._exit(end)  # threads that still wait for an answer don't hold it up


def _safe(call: Any) -> None:
    try:
        call()
    except Exception:
        log.exception("That did not work")


def _updates() -> None:
    from nebula_apps import win

    if win.reg_get(win.OWN_KEY, "AutoUpdate", 1):
        win.start_updater("auto", "check")


_began = time.monotonic()


def _install_update() -> None:
    """Right after you signed in, or when nobody has used the PC for 5 minutes. Never over a game, a video or an open window of ours."""
    from PyQt6.QtWidgets import QApplication

    from nebula_apps import win
    from nebula_apps.look import NebulaWindow
    from nebula_bar import idle

    if not win.reg_get(win.OWN_KEY, "AutoUpdate", 1) or win.update_state().get("state") != "ready":
        return
    if time.monotonic() - _began > 360 and idle.seconds() < 300:
        return
    if win.full_screen() or any(isinstance(w, NebulaWindow) and w.isVisible() for w in QApplication.topLevelWidgets()):
        return
    win.start_updater("auto", "install")


def _welcome() -> None:
    """Once, after the first start."""
    from nebula_apps import hub
    from nebula_apps.look import art, write_text
    from nebula_apps.keys import said
    from nebula_bar import desk, shortcuts, waybar

    write_text(art("welcomed"), "yes\n")
    here = desk.desk().name
    find = said(shortcuts.now.search if shortcuts.now else "alt+space")
    text = f"Ctrl+Alt+H opens the star menu, {find} the search, Ctrl+Alt+/ shows all shortcuts."
    if desk.wayland() and here == "xwayland":
        text = "Your desktop only shows us some windows. Log out and choose an X11 session, or GNOME or KDE, and everything works."
    if not desk.desk().own_bar:
        if waybar.there() and waybar.in_use():
            hub.card.emit("Ready on Waybar", "Our buttons are on Waybar. For keyboard shortcuts, run: nebula keys " + ("niri" if "niri" in here else here))
        elif waybar.there():
            hub.card.emit("Our bar did not start", "Run 'nebula doctor' to see why. Waybar still works with 'nebula waybar add', then 'nebula keys " + ("niri" if "niri" in here else here) + "'.")
        else:
            hub.card.emit("Our bar did not start", "Run 'nebula doctor' to see why. On niri the bar needs zwlr_layer_shell_v1, which niri has by default.")
        return
    hub.card.emit("Your bar is ready", text)
    if waybar.there():
        hub.card.emit("Waybar is here too", "Keep both, or only Waybar with our buttons on it: Settings > The bar.")
