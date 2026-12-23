"""What the speakers play, with the names the desktop cards know."""

from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal

from nebula_bar.sound import RATE, ears


class AudioVisualizerCaptureService(QObject):
    format_changed = pyqtSignal(int)
    frame_ready = pyqtSignal()
    audio_stopped = pyqtSignal()
    it: Any = None
    sample_rate = RATE

    @classmethod
    def instance(cls, _device: str = "auto") -> "AudioVisualizerCaptureService":
        cls.it = cls.it or cls()
        return cls.it

    def __init__(self) -> None:
        super().__init__()
        ears().frame.connect(lambda: self.frame_ready.emit() if ears().loud else self.audio_stopped.emit())

    def magnitudes(self, _channel: str = "average") -> list[float]:
        return ears().tones
