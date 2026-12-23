"""What a result of the search is."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProviderResult:
    title: str
    description: str = ""
    icon_char: str = ""
    provider: str = ""
    action_data: dict[str, Any] = field(default_factory=dict)


class BaseProvider:
    name = ""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}

    def get_query_text(self, text: str) -> str:
        return text.strip()
