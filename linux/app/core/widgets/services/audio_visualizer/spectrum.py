from typing import Any

from nebula_bar.sound import Bands


class SpectrumAnalyzer:
    def __init__(self, bands: int = 34, **_more: Any):
        self._bands = Bands(bands)

    def set_sample_rate(self, _rate: int) -> None: ...

    def map_bands(self, tones: list[float], _gone: float) -> list[float]:
        return list(self._bands.feed(tones))
