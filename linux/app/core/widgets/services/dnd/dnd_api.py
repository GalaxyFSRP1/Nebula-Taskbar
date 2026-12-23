from nebula_bar import power


class DndService:
    @classmethod
    def get_status(cls) -> str:
        return "priority" if power.quiet() else "disabled"

    @classmethod
    def set_status(cls, mode: str) -> None:
        power.set_quiet(mode != "disabled")
