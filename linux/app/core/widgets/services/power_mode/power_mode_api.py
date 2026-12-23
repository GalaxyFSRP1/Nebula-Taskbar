from nebula_bar import power


def get_modes() -> list[tuple[str, str]]:
    return power.modes()


def is_mode_supported() -> bool:
    return bool(power.modes())


def get_active_mode() -> tuple[str, str] | None:
    now = power.mode()
    return (now, dict(power.MODES)[now]) if now else None


def set_mode(key: str) -> bool:
    power.set_mode(next((title for title, k in power.MODES if k == key), key))
    return True
