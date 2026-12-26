import logging
import uuid
from contextlib import suppress

from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QScreen
from PyQt6.QtWidgets import QApplication
from qt_css_engine import TransitionEngine, extract_rules

from core.bar import Bar
from core.bar_helper import GlobalState
from core.config import get_config, get_stylesheet
from core.events.service import EventService
from core.utils.controller import reload_application
from core.utils.utilities import get_screen_by_name
from core.utils.widget_builder import WidgetBuilder
from core.utils.win32.hotkeys import (
    HotkeyBinding,
    HotkeyDispatcher,
    HotkeyListener,
    collect_widget_keybindings,
)
from core.validation.bar import BarConfig
from core.validation.config import YasbConfig
from core.utils import nebula_fullscreen, nebula_keys


class BarManager(QObject):
    styles_modified = pyqtSignal()
    config_modified = pyqtSignal()

    def __init__(self, config: YasbConfig, stylesheet: str):
        super().__init__()
        self.config = config
        self.stylesheet, self.rules = extract_rules(stylesheet)
        self.animation_engine = TransitionEngine(self.rules)
        GlobalState.set_stylesheet(self.stylesheet)
        GlobalState.set_tooltip_options(self.config.tooltip)
        self.event_service = EventService()
        self.widget_event_listeners: set[type[QThread]] = set()
        self.bars: list[Bar] = []
        self.config.bars = {n: bar for n, bar in self.config.bars.items() if bar.enabled}
        self._threads: dict[type[QThread], QThread] = {}
        self._active_listeners = {}
        self._widget_builder = WidgetBuilder(self.config.widgets)
        self._prev_listeners: set[type[QThread]] = set()
        self._hotkey_listener: HotkeyListener | None = None
        self._hotkey_dispatcher: HotkeyDispatcher | None = None
        self._collected_keybindings: list[HotkeyBinding] = []
        self._registered_hotkey_widgets: set[tuple[str, str]] = set()  # (widget_name, screen_name)

        self.styles_modified.connect(self.on_styles_modified)
        self.config_modified.connect(self.on_config_modified)
        app = QApplication.instance()
        if not isinstance(app, QApplication):
            raise RuntimeError("BarManager requires a running QApplication")
        self._app = app
        self._app.installEventFilter(self.animation_engine)
        self._app.aboutToQuit.connect(self.stop_listener_threads)
        self._app.screenAdded.connect(self.on_screens_update)
        self._app.screenRemoved.connect(self.on_screens_update)
        # Windows misses some full-screen windows (borderless games, F11, shell apps).
        # Poll the visible windows and hide every bar whose screen is completely covered,
        # so clicks near the bottom edge reach the app instead of the taskbar.
        self._nebula_fullscreen_timer = QTimer(self)
        self._nebula_fullscreen_timer.setInterval(200)
        self._nebula_fullscreen_timer.timeout.connect(self._check_fullscreen)
        self._nebula_fullscreen_timer.start()

    def _disconnect_reload_signals(self):
        if getattr(self, "_nebula_fullscreen_timer", None) is not None:
            self._nebula_fullscreen_timer.stop()
        with suppress(TypeError):
            self._app.screenAdded.disconnect(self.on_screens_update)
            self._app.screenRemoved.disconnect(self.on_screens_update)
            self.config_modified.disconnect(self.on_config_modified)

    @pyqtSlot()
    def on_styles_modified(self):
        stylesheet = get_stylesheet(show_error_dialog=True)
        if stylesheet and (stylesheet != self.stylesheet):
            self.stylesheet, new_rules = extract_rules(stylesheet)
            GlobalState.set_stylesheet(self.stylesheet)
            self.animation_engine.reload_rules(new_rules)
            for bar in self.bars:
                bar.setStyleSheet(self.stylesheet)

    @pyqtSlot()
    def on_config_modified(self):
        try:
            config = get_config(show_error_dialog=True)
        except Exception as e:
            logging.error("Error loading config: %s", e)
            return
        if config and (config != self.config):
            # Fields that don't trigger a full application reload
            exclude = {"watch_config", "watch_stylesheet"}

            if config.model_dump(exclude=exclude) != self.config.model_dump(exclude=exclude):
                self.config = config
                self._disconnect_reload_signals()
                reload_application("Reloading Application because of config change.")
            else:
                self.config = config
                logging.info("Configuration updated (no reload required).")
            logging.info("Successfully loaded updated config and re-initialised all bars.")

    @pyqtSlot(QScreen)
    def on_screens_update(self, _screen: QScreen) -> None:
        logging.info("Screens updated. Re-initialising all bars.")
        self._disconnect_reload_signals()
        reload_application("Reloading Application because of screen update.")

    def run_listeners_in_threads(self):
        for listener in self.widget_event_listeners:
            logging.info("Starting %s...", listener.__name__)
            thread = listener()
            thread.start()
            self._threads[listener] = thread

    def stop_listener_threads(self):
        if getattr(self, "_nebula_fullscreen_timer", None) is not None:
            self._nebula_fullscreen_timer.stop()
            self._nebula_fullscreen_timer = None
        # Stop hotkey listener first
        if self._hotkey_listener is not None:
            logging.info("Stopping HotkeyListener...")
            with suppress(Exception):
                self._hotkey_listener.stop()
                self._hotkey_listener.wait(1000)
            self._hotkey_listener = None
            self._hotkey_dispatcher = None

        for listener in self.widget_event_listeners:
            logging.info("Stopping %s...", listener.__name__)
            with suppress(KeyError):
                thread = self._threads[listener]
                stop = getattr(thread, "stop", None)
                if callable(stop):
                    try:
                        stop()
                    except Exception as e:
                        logging.debug("Thread stop() raised for %s: %s", listener.__name__, e)
                try:
                    thread.quit()
                except Exception:
                    pass
                thread.wait(1000)
        self._threads.clear()
        self.widget_event_listeners.clear()

    def initialize_bars(self, init: bool = False) -> None:
        self._widget_builder = WidgetBuilder(self.config.widgets)
        primary_screen = QApplication.primaryScreen()
        primary_screen_name = primary_screen.name() if primary_screen else None

        available_screens = QApplication.screens()
        available_screen_names = [screen.name() for screen in available_screens]

        # Collect explicitly assigned screens
        assigned_screens: set[str] = set()
        for bar_config in self.config.bars.values():
            if bar_config.screens != ["*"] and bar_config.screens != ["**"]:
                for screen in bar_config.screens:
                    resolved_name = primary_screen_name if screen == "primary" else screen
                    if resolved_name not in available_screen_names:
                        logging.warning("Screen '%s' from config not found among connected screens.", resolved_name)
                        continue
                    assigned_screens.add(resolved_name)

        # Create bars
        initialized_screens: set[str] = set()
        for bar_name, bar_config in self.config.bars.items():
            if bar_config.screens == ["*"]:
                for screen in available_screens:
                    if screen.name() in assigned_screens:
                        continue
                    self.create_bar(bar_config, bar_name, screen, init)
                    initialized_screens.add(screen.name())
            elif bar_config.screens == ["**"]:
                for screen in available_screens:
                    self.create_bar(bar_config, bar_name, screen, init)
                    initialized_screens.add(screen.name())
            else:
                for screen_name in bar_config.screens:
                    resolved_name = primary_screen_name if screen_name == "primary" else screen_name
                    if resolved_name not in available_screen_names:
                        logging.warning("Screen '%s' from config not found among connected screens.", resolved_name)
                        continue
                    screen = get_screen_by_name(resolved_name)
                    if screen:
                        self.create_bar(bar_config, bar_name, screen, init)
                        initialized_screens.add(screen.name())

        self._initialized_screens = initialized_screens
        self._collect_keybindings()
        self._start_hotkey_listener()
        self.run_listeners_in_threads()
        self._widget_builder.raise_alerts_if_errors_present()

    def _collect_keybindings(self) -> None:
        """Collect keybindings from widget configurations used in enabled bars."""
        self._collected_keybindings.clear()

        active_widget_names: set[str] = set()
        for bar_config in self.config.bars.values():
            if bar_config.enabled:
                widgets = bar_config.widgets
                active_widget_names.update(widgets.left + widgets.center + widgets.right)

        pending = list(active_widget_names)
        while pending:
            widget_config = self.config.widgets.get(pending.pop(), {})
            if not isinstance(widget_config, dict):
                continue
            if widget_config.get("type", "").endswith("grouper.GrouperWidget"):
                for child in widget_config.get("options", {}).get("widgets", []):
                    if child not in active_widget_names:
                        active_widget_names.add(child)
                        pending.append(child)

        self._nebula_active = active_widget_names
        self._collected_keybindings.extend(nebula_keys.collect(self.config.widgets, active_widget_names))

    def _start_hotkey_listener(self) -> None:
        """Start the hotkey listener. Keys can be chosen later, so it also runs without any."""

        self._hotkey_dispatcher = HotkeyDispatcher()
        self._hotkey_dispatcher.nebula = self
        self._hotkey_listener = HotkeyListener(
            self._collected_keybindings,
            self._hotkey_dispatcher,
            self._initialized_screens,
        )
        self._hotkey_listener.nebula = (self.config.widgets, self._nebula_active)
        self._hotkey_listener.start()
        logging.info("Starting HotkeyListener...")

    def create_bar(self, config: BarConfig, name: str, screen: QScreen, init: bool = False) -> None:
        screen_name = screen.name().replace("\\", "").replace(".", "")
        bar_id = f"{name}_{screen_name}_{str(uuid.uuid4())[:8]}"
        bar_widgets, widget_event_listeners = self._widget_builder.build_widgets(config.widgets.model_dump())

        # Set screen_name on all widgets and disable duplicate hotkey handlers
        widgets_with_keybindings = {
            name
            for name, cfg in self.config.widgets.items()
            if isinstance(cfg, dict) and cfg.get("options", {}).get("keybindings")
        }
        for widget_list in bar_widgets.values():
            for widget in widget_list:
                widget.screen_name = screen.name()
                if widget.widget_name in widgets_with_keybindings:
                    key = (widget.widget_name, screen.name())
                    if key in self._registered_hotkey_widgets:
                        widget.hotkey_enabled = False
                        logging.info(
                            "%s on screen %s already has hotkey handler registered from another bar.",
                            widget.widget_name,
                            screen.name(),
                        )
                    else:
                        self._registered_hotkey_widgets.add(key)

        self.widget_event_listeners = self.widget_event_listeners.union(widget_event_listeners)
        self.bars.append(
            Bar(
                bar_id=bar_id,
                bar_name=name,
                bar_screen=screen,
                stylesheet=self.stylesheet,
                widgets=bar_widgets,
                config=config,
                init=init,
            )
        )

    def _check_fullscreen(self) -> None:
        """Hides the bar on a monitor while a full-screen window covers it, and brings it back after."""
        try:
            covered = nebula_fullscreen.fullscreen_monitors()
        except Exception as e:
            logging.debug("Fullscreen check failed: %s", e)
            return
        for bar in list(self.bars):
            try:
                flags = getattr(bar, "window_flags", None) or {}
                enabled = bool(flags.get("hide_on_fullscreen", False))
                monitor = getattr(bar, "monitor_hwnd", None)
                if not monitor:
                    monitor = nebula_fullscreen.monitor_of_window(int(bar.winId()))
                hidden = bool(getattr(bar, "_nebula_fs_hidden", False))
                if enabled and monitor in covered:
                    if not hidden:
                        bar._nebula_fs_restore = bool(bar.isVisible())
                        bar._nebula_fs_hidden = True
                        logging.info("Hiding the taskbar for a full-screen app on %s", getattr(bar, "bar_id", "?"))
                    if bar.isVisible():
                        bar.hide()
                elif hidden:
                    restore = bool(getattr(bar, "_nebula_fs_restore", False))
                    bar._nebula_fs_hidden = False
                    bar._nebula_fs_restore = False
                    if restore and not bar.isVisible():
                        bar.show()
                    logging.info("Showing the taskbar again after full screen on %s", getattr(bar, "bar_id", "?"))
            except RuntimeError:
                continue
            except Exception as e:
                logging.debug("Fullscreen bar check failed: %s", e)
