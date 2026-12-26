"""The bar's AirPods part and its popup, on top of the shared librepods status model."""

from typing import Any

from PyQt6.QtCore import Qt

from nebula_apps import pods as model
from nebula_apps.pods import PodsState, PodsView
from nebula_bar.popups import Popup

_state: PodsState | None = None


def pods() -> PodsState:
    """One status watcher for the bar part and its popup."""
    global _state
    if _state is None:
        _state = PodsState()
    return _state


def use(state: PodsState | None) -> None:
    """Lets tests swap in a status reader with a temporary path."""
    global _state
    _state = state


class PodsPanel(Popup):
    wide = 380
    title = "AirPods"

    def build(self) -> None:
        self.view = PodsView(pods(), compact=True, on_layout=self.fresh, app_link=self._open_app)
        self.page.addWidget(self.view)

    def _open_app(self) -> None:
        from nebula_apps.hub import open_app

        self.leave()
        open_app("pods")

    def gone(self) -> None:
        self.view.detach()

    def keyPressEvent(self, a0: Any) -> None:
        key = a0.key()
        if key == Qt.Key.Key_Escape:
            self.leave()
            return
        if a0.modifiers() & (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier
        ):
            super().keyPressEvent(a0)
            return
        now = pods()
        text = (a0.text() or "").lower()
        if text == "r":
            now.refresh(force=True)
            a0.accept()
            return
        if not now.has_airpods:
            super().keyPressEvent(a0)
            return
        if text == "o":
            now.set_noise_mode(model.NOISE_OFF)
        elif text == "t":
            now.set_noise_mode(model.NOISE_TRANSPARENCY)
        elif text == "n":
            now.set_noise_mode(model.NOISE_ANC)
        elif text == "a":
            now.set_noise_mode(model.NOISE_ADAPTIVE)
        elif text == "c" and now.supports_conversational_awareness:
            now.set_conversational_awareness(not now.conversational_awareness)
        elif text == "b" and now.supports_one_bud_anc:
            now.set_one_bud_anc(not now.one_bud_anc)
        elif text == "e":
            now.cycle_ear_detection()
        elif key == Qt.Key.Key_Left and now.supports_adaptive and now.noise_mode == model.NOISE_ADAPTIVE:
            now.set_adaptive(now.adaptive_noise_level - 5)
        elif key == Qt.Key.Key_Right and now.supports_adaptive and now.noise_mode == model.NOISE_ADAPTIVE:
            now.set_adaptive(now.adaptive_noise_level + 5)
        else:
            super().keyPressEvent(a0)
            return
        a0.accept()
