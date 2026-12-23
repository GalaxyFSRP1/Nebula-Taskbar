"""The microphone, with the names the apps know."""

from typing import Any

from nebula_bar.sound import sound


class _Level:
    def GetMasterVolumeLevelScalar(self) -> float:
        return sound().mic_level / 100

    def SetMasterVolumeLevelScalar(self, value: float, _who: Any = None) -> None:
        sound().set_mic(round(100 * value))

    def GetMute(self) -> int:
        return int(sound().mic_mute)

    def SetMute(self, on: Any, _who: Any = None) -> None:
        if bool(on) != sound().mic_mute:
            sound().flip_mic()


class AudioInputService:
    def get_microphone_interface(self) -> Any:
        return _Level() if sound().mic else None

    def get_all_devices(self) -> list[tuple[str, str]]:
        return [(str(s["name"]), str(s.get("description") or s["name"])) for s in sound().sources]

    def get_default_device_id(self) -> str:
        return sound().into

    def set_default_device(self, key: str) -> bool:
        sound().use_mic(key)
        return True

    def _invalidate_cache(self) -> None: ...
