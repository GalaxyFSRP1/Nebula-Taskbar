"""How bright the screens are, with the names the apps know."""

import threading
from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal

from nebula_bar import power


class BrightnessService(QObject):
    brightness_changed = pyqtSignal(int, object)
    it: Any = None

    @classmethod
    def instance(cls) -> "BrightnessService":
        cls.it = cls.it or cls()
        return cls.it

    def get_monitors(self) -> list[tuple[str, str]]:
        return power.screens()

    def get_brightness(self, key: str) -> int | None:
        return power.bright(key)

    def set_brightness(self, key: str, value: int) -> None:
        threading.Thread(target=power.set_bright, args=(key, value), daemon=True).start()
