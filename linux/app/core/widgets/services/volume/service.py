"""The volume, with the names the apps know."""

from typing import Any

from nebula_bar.sound import sound


class _Level:
    def GetMasterVolumeLevelScalar(self) -> float:
        return sound().level / 100

    def SetMasterVolumeLevelScalar(self, value: float, _who: Any = None) -> None:
        sound().set_level(round(100 * value))

    def GetMute(self) -> int:
        return int(sound().mute)

    def SetMute(self, on: Any, _who: Any = None) -> None:
        sound().set_mute(bool(on))


class AudioOutputService:
    _volume_interface = None

    def get_volume_interface(self) -> Any:
        return _Level() if sound().sinks else None

    def get_all_devices(self) -> list[tuple[str, str]]:
        return [(str(s["name"]), str(s.get("description") or s["name"])) for s in sound().sinks]

    def get_default_device_id(self) -> str:
        return sound().out

    def set_default_device(self, key: str) -> None:
        sound().use(key)

    def _invalidate_cache(self) -> None: ...
