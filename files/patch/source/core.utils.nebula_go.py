"""Our own settings in place of those of Windows, wherever the taskbar would open them."""

import logging

# Pages of the old Control Panel that we have too
_PANEL = {
    "networkandsharingcenter": "network", "sound": "sound", "poweroptions": "power", "personalization": "look", "programsandfeatures": "apps", "defaultprograms": "apps defaults",
    "useraccounts": "accounts", "dateandtime": "time", "regionandlanguage": "time", "region": "time", "mouse": "devices", "keyboard": "devices", "devicesandprinters": "devices printers",
    "system": "system", "windowsfirewall": "privacy", "easeofaccesscenter": "access", "folderoptions": "folders", "display": "screen", "fonts": "look", "autoplay": "devices", "bluetoothdevices": "devices bluetooth",
}


def ours(file: str, parameters: str | None = None) -> str:
    """The same address, or the page of our settings that does what it would open."""
    try:
        name = file.lower()
        page = ""
        if name.startswith("ms-settings:"):
            from nebula_apps.win_pages import page_for

            page = page_for(name)
        elif name.endswith("control.exe") and (parameters or "").lower().startswith("/name microsoft."):
            page = _PANEL.get((parameters or "")[16:].strip().lower(), "")
        return "nebula:settings%20" + page.replace(" ", "%20") if page else file
    except Exception:
        logging.exception("Our settings do not know %s", file)
        return file
