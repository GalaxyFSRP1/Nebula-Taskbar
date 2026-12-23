from typing import Any

from nebula_bar.sound import ears


class _ReaderToken:
    def __init__(self, *_all: Any):
        self.on = False

    def attach(self) -> None:
        if not self.on:
            self.on = True
            ears().want(True)

    def detach(self) -> None:
        if self.on:
            self.on = False
            ears().want(False)
