"""The pages of the settings that are about Windows itself. We do all of it on our own, so nothing here sends you to the
Settings app of Windows. The few things Windows lets nobody else do are together at the end of the last page."""

from collections.abc import Callable
from typing import Any

from nebula_apps import win
from nebula_apps.pages import CAPTURE, CONTENT, DESKTOP, GAMEBAR, PERSONAL, SLIDES, Page, Row, _colors, _folders, _minutes, _open, _power_mode, _power_modes, _set_power_mode, _set_slides, _snap, _sticky, access, head, run, system_slider, system_switch, value

EXPLORER = r"Software\Microsoft\Windows\CurrentVersion\Explorer"
ICONS = EXPLORER + r"\HideDesktopIcons\NewStartPanel"
TOUCHPAD = r"Software\Microsoft\Windows\CurrentVersion\PrecisionTouchPad"
SEARCH = r"Software\Microsoft\Windows\CurrentVersion\SearchSettings"
SPEECH = r"Software\Microsoft\Speech_OneCore\Settings"
UPDATE = r"SOFTWARE\Microsoft\WindowsUpdate\UX\Settings"

# Which page stands for an address of the Settings app of Windows. The longest beginning wins.
WHERE = {
    "": "home", "about": "system", "activation": "system", "appsfeatures": "apps", "appsforwebsites": "apps", "autoplay": "devices", "batterysaver": "power", "bluetooth": "devices", "camera": "privacy", "clipboard": "system", "colors": "look", "connecteddevices": "devices", "crossdevice": "system", "dateandtime": "time", "defaultapps": "apps", "delivery-optimization": "update", "developers": "system", "devices": "devices", "deviceencryption": "privacy", "display": "screen", "easeofaccess": "access", "energyrecommendations": "power", "fonts": "look", "gaming": "gaming", "keyboard": "time", "lockscreen": "look", "multitasking": "system", "network": "network", "network-wifi": "network", "nightlight": "screen", "notifications": "sound", "optionalfeatures": "apps", "otherusers": "accounts", "personalization": "look", "pen": "devices", "powersleep": "power", "printers": "devices", "privacy": "privacy", "quiethours": "sound", "recovery": "system", "region": "time", "remotedesktop": "system", "screenrotation": "screen", "search": "privacy", "signinoptions": "accounts", "sound": "sound", "speech": "time", "startupapps": "apps", "storage": "system", "taskbar": "look", "themes": "look", "troubleshoot": "care", "typing": "devices", "usb": "devices", "windowsdefender": "privacy", "windowsupdate": "update", "yourinfo": "accounts",
}


def page_for(address: str) -> str:
    """The page of our settings for something like ms-settings:network-wifi."""
    name = address.split(":", 1)[-1].split("?")[0].strip("/ ").lower()
    fits = [key for key in WHERE if key and name.startswith(key)]
    return WHERE[max(fits, key=len)] if fits else "home"


def _do() -> Any:
    from nebula_apps import winset

    return winset


def deep(title: str, path: str, name: str, on: int = 1, off: int = 0, start: int = 0, hint: str = "", words: str = "") -> Row:
    """A switch for the whole PC. Windows asks whether that is all right."""
    return Row(title, hint, "deep", more=(path, name, on, off, start), words=words)


def pick(title: str, path: str, name: str, choices: list[tuple[str, Any]], start: Any, hint: str = "", words: str = "", after: Callable[[], Any] | None = None) -> Row:
    def change(now: Any) -> None:
        win.reg_set(path, name, now)
        if after:
            after()

    return Row(title, hint, "choice", lambda: win.reg_get(path, name, start), change, choices, words)


def _pad(title: str, name: str, start: int, words: str) -> Row:
    """The touchpad. Windows writes on as the biggest number there is."""
    return Row(title, "It works after you sign in again.", "switch", lambda: win.reg_get(TOUCHPAD, name, start) != 0, lambda on: win.reg_set(TOUCHPAD, name, 0xFFFFFFFF if on else 0), words=words)


def _help(read: int, title: str, hint: str = "", words: str = "") -> Row:
    """Sticky keys and toggle keys themselves, not their shortcut."""
    return Row(title, hint, "switch", lambda: bool(win.key_help(read) & 1), lambda on: win.set_key_help(read, 1, on), words=words)


def _quiet(on: bool) -> None:
    from nebula_apps import extras

    extras._quiet("priority" if on else "disabled")


def _is_quiet() -> bool:
    from nebula_apps import extras

    return extras._quiet() not in ("", "disabled")


def _region(name: str, value_: str) -> None:
    _do()._region(**{name: value_})


def _region_pick(title: str, name: str, choices: list[tuple[str, str]], hint: str = "", words: str = "") -> Row:
    return Row(title, hint, "choice", lambda: str(win.reg_get(r"Control Panel\International", name, "")), lambda v: _region(name, v), choices, words)


def _press(*keys: int) -> None:
    win.tap(*keys)


def screen() -> list[Row]:
    return [
        Row("Screens", kind="screens", words="display monitor resolution refresh rate hz brightness hertz"),
        Row("Size, HDR and where your screens are", kind="scale", words="scale dpi hdr orientation rotate turn multiple displays project tv duplicate extend main screen"),
        head("Easier on your eyes"),
        Row("Night light", kind="night", words="blue light warm evening colors f.lux"),
        Row("Color filter", "For color blindness, or gray to stay calm.", "choice", lambda: _do().color_filter(), lambda v: _do().set_color_filter(int(v)), lambda: _do().FILTERS, "color blind grayscale gray invert"),
        head("Graphics"),
        Row("Graphics card", kind="gpu", words="gpu nvidia amd performance vrr variable refresh windowed games"),
        deep("The graphics card plans its own work", r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode", 2, 1, 1, "Can give games more frames. It works after a restart.", "hardware accelerated gpu scheduling hags"),
    ]


def sound() -> list[Row]:
    return [
        Row("Sound", kind="sound", words="volume speaker output device mute headphones audio"),
        Row("Microphone", kind="microphone", words="mic input record level mute"),
        Row("Sounds of Windows", "The ones when a message comes or a device is plugged in.", "switch", lambda: _do().sounds(), lambda on: win.in_background(lambda: _do().set_sounds(on)), words="system sounds beep"),
        head("Every program"),
        Row("Volume of every program", kind="mixer", words="mixer app volume louder quieter"),
        head("Messages"),
        value("Messages from programs", r"Software\Microsoft\Windows\CurrentVersion\PushNotifications", "ToastEnabled", hint="They come up in the corner of the screen.", words="notifications toast banner"),
        Row("Do not disturb", "Messages wait until this is off.", "switch", _is_quiet, _quiet, words="quiet focus assist notifications"),
        value("They make a sound", r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings", "NOC_GLOBAL_SETTING_ALLOW_NOTIFICATION_SOUND", words="notification sound"),
        value("Show them on the lock screen", r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings", "NOC_GLOBAL_SETTING_ALLOW_TOASTS_ABOVE_LOCK", words="notifications lock"),
        value("Tips from Windows", CONTENT, "SubscribedContent-338389Enabled", words="suggestions ads"),
        Row("Messages per program", kind="senders", words="notifications per app toast banner"),
    ]


def power() -> list[Row]:
    return [
        Row("Battery", kind="battery", words="health capacity cycles charge laptop"),
        Row("Power mode", "More battery, or more speed.", "choice", _power_mode, _set_power_mode, _power_modes, "performance efficiency balanced battery"),
        head("When nobody is here"),
        _minutes("SUB_VIDEO", "VIDEOIDLE", "monitor-timeout-ac", "Turn the screen off after", "When the PC is plugged in."),
        _minutes("SUB_SLEEP", "STANDBYIDLE", "standby-timeout-ac", "Go to sleep after", "When the PC is plugged in."),
        head("Buttons, lid and battery"),
        Row("Buttons and lid", kind="plan", words="lid close power button hibernate sleep usb suspend battery"),
        head("More"),
        deep("Start faster", r"SYSTEM\CurrentControlSet\Control\Session Manager\Power", "HiberbootEnabled", start=1, hint="Shutting down saves a part of Windows. Off fixes some problems with drivers and other systems.", words="fast startup boot"),
    ]


def system() -> list[Row]:
    remote = r"SYSTEM\CurrentControlSet\Control\Terminal Server"
    return [
        head("This PC"),
        Row("About this PC", kind="about", words="version build specs processor memory name graphics motherboard bios"),
        Row("Name of this PC", kind="name", words="rename computer name"),
        Row("Activation", kind="activated", words="product key license activate"),
        head("Storage"),
        Row("Drives", kind="drives", words="disk space storage free full ssd"),
        Row("Health of your drives", kind="disks", words="smart broken ssd hard drive health"),
        Row("What fills the drive", "Every folder as a block, as big as what is in it.", "button", set=lambda: _open("space"), more="Look", words="disk usage storage big files folder size"),
        value("Clean up by itself", r"Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", "01", start=0, hint="Temporary files go when the drive gets full.", words="storage sense clean"),
        head("Several windows at once"),
        Row("Snap windows", "Drag a window to an edge to give it that half.", "switch", lambda: str(win.reg_get(DESKTOP, "WindowArrangementActive", "1")) == "1", _snap, words="split half"),
        value("Suggest a window for the other half", win.ADVANCED, "SnapAssist", words="snap assist"),
        value("Layouts when you point at maximize", win.ADVANCED, "EnableSnapAssistFlyout", words="snap layouts"),
        value("Shake a window to minimize the others", win.ADVANCED, "DisallowShaking", on=0, off=1, start=1, words="title bar shake"),
        pick("Browser tabs in the Alt+Tab of Windows", win.ADVANCED, "MultiTaskingAltTabFilter", [("All of them", 0), ("The last 5", 1), ("The last 3", 2), ("None", 3)], 2, words="multitasking edge tabs"),
        pick("Windows' own bar shows windows of", win.ADVANCED, "VirtualDesktopTaskbarFilter", [("All desktops", 0), ("This desktop", 1)], 1, words="virtual desktop multitasking"),
        head("Clipboard"),
        value("Clipboard history", r"Software\Microsoft\Clipboard", "EnableClipboardHistory", start=0, hint="Windows remembers what you copied before.", words="copy paste win+v"),
        value("On your other devices too", r"Software\Microsoft\Clipboard", "CloudClipboardAutomaticUpload", start=0, hint="Sends what you copy to Microsoft, for devices with the same account.", words="clipboard sync cloud"),
        head("With other devices"),
        pick("Nearby sharing", r"Software\Microsoft\Windows\CurrentVersion\CDP", "NearShareChannelUserAuthzPolicy", [("Off", 0), ("My own devices", 1), ("Everybody near me", 2)], 0, "Send files to a PC in the same room.", "share send crossdevice"),
        deep("Remote Desktop", remote, "fDenyTSConnections", 0, 1, 1, "Use this PC from another one. Only with Windows Pro.", "rdp remote"),
        head("For people who make programs"),
        deep("Developer mode", r"SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock", "AllowDevelopmentWithoutDevLicense", hint="Install apps that don't come from the Store.", words="developer sideload"),
        deep("Long file names", r"SYSTEM\CurrentControlSet\Control\FileSystem", "LongPathsEnabled", hint="Paths may have more than 260 letters.", words="path length developer"),
        deep("sudo in the terminal", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Sudo", "Enabled", 3, 0, 0, "Like on Linux. Needs Windows 11 24H2.", "sudo administrator terminal"),
        Row("Environment variables", kind="variables", words="path java home environment"),
        head("If something is wrong"),
        Row("Hardware with a problem", kind="ill", words="device manager drivers broken unknown"),
        Row("What went wrong lately", kind="problems", words="event viewer errors crash log troubleshoot"),
        Row("Services", kind="services", words="background services start stop"),
        Row("Restore point", kind="restore", words="system restore backup recovery"),
        Row("Safe mode and repair", "Restarts into the blue screen where you can do that.", "button", set=_safe_mode, more="Restart", words="recovery safe mode uefi bios boot"),
        run("Reset this PC", "systemreset.exe", "Install Windows again and keep your files, or not. It asks before anything happens.", "-factoryreset", "recovery reinstall factory fresh"),
    ]


def _safe_mode() -> str:
    from PyQt6.QtWidgets import QApplication

    from nebula_apps.look import Ask

    if over := QApplication.activeWindow():
        Ask(over, "Restart now?", "Save your work first. The blue screen comes before Windows starts.", [("Restart", lambda: win.quiet("shutdown", "/r", "/o", "/t", "0")), ("Cancel", None)])
    return "quiet"


def devices() -> list[Row]:
    typing = r"Software\Microsoft\Input\Settings"
    return [
        Row("Radios", kind="radios", more="blue", words="bluetooth on off"),
        Row("Bluetooth devices", kind="bluetooth", words="pair connect headphones controller remove battery"),
        head("Printers"),
        Row("Printers", kind="printers", words="print scanner test page queue"),
        head("Mouse"),
        system_slider("Pointer speed", 0x70, 0x71, 1, 20, words="mouse sensitivity"),
        Row("Mouse acceleration", "Called enhance pointer precision. Many gamers turn it off.", "switch", win.precise_pointer, win.set_precise_pointer, words="enhance pointer precision"),
        Row("Lines per scroll step", "", "slider", lambda: win.spi_number(0x68), lambda v: win.spi_param(0x69, v), (1, 20, ""), "wheel mouse"),
        system_switch("Scroll the window under the mouse", 0x201C, 0x201D, "Also when you use another window.", "inactive windows wheel"),
        Row("Swap the left and right button", "", "switch", lambda: win.metric(23) != 0, lambda on: win.spi_param(0x21, int(on)), words="left handed primary button"),
        Row("Double-click speed", "Lower is faster.", "slider", win.double_click_time, lambda v: win.spi_param(0x20, v), (200, 900, " ms"), "mouse"),
        Row("Size of the pointer", "", "slider", lambda: _do().pointer_size(), lambda v: _do().set_pointer_size(int(v)), (1, 15, ""), "cursor bigger mouse"),
        system_slider("Trail behind the pointer", 0x5E, 0x5D, 0, 7, "0 is off.", words="mouse trails cursor"),
        system_switch("Ctrl shows where the pointer is", 0x101C, 0x101D, words="find mouse sonar locate"),
        head("Touchpad"),
        _pad("Tap to click", "TapsEnabled", 1, words="touchpad laptop"),
        _pad("Two fingers are a right-click", "TwoFingerTapEnabled", 1, words="touchpad"),
        _pad("Two fingers scroll", "PanEnabled", 1, words="touchpad"),
        _pad("Scroll the other way", "ScrollDirection", 0, words="touchpad natural reverse"),
        _pad("Pinch to zoom", "ZoomEnabled", 1, words="touchpad"),
        head("Keyboard"),
        Row("Repeat delay", "How long to hold a key before it repeats.", "slider", lambda: win.spi_number(0x16), lambda v: win.spi_param(0x17, v), (0, 3, ""), "keyboard"),
        Row("Repeat speed", "", "slider", lambda: win.spi_number(0x0A), lambda v: win.spi_param(0x0B, v), (0, 31, ""), "keyboard"),
        value("Suggest words while you type", typing, "EnableHwkbTextPrediction", start=0, words="typing prediction autocomplete"),
        value("Correct words while you type", typing, "EnableHwkbAutocorrection", start=0, words="typing autocorrect spelling"),
        value("Print Screen opens the snipping tool", r"Control Panel\Keyboard", "PrintScreenKeyForSnippingEnabled", words="screenshot capture"),
        head("USB sticks"),
        value("Ask what to do with it", r"Software\Microsoft\Windows\CurrentVersion\Explorer\AutoplayHandlers", "DisableAutoplay", on=0, off=1, start=0, hint="When you plug in a stick, a card or a camera.", words="autoplay usb stick"),
    ]


def network() -> list[Row]:
    return [
        Row("Radios", kind="radios", more="wifi", words="wifi wi-fi on off wireless"),
        Row("Wi-Fi", kind="wifi", words="wireless network password connect saved qr code hidden"),
        head("This PC in the network"),
        Row("Addresses", kind="addresses", words="ip address ipv4 connected speed"),
        Row("Adapters", kind="adapters", words="ethernet cable dns ip mac adapter private public reset advanced network"),
        Row("Forget old web addresses", "Fixes some websites that do not open.", "button", set=lambda: win.in_background(lambda: win.quiet("ipconfig", "/flushdns")), more="Clear DNS", words="dns flush cache"),
        head("Share and protect"),
        Row("Mobile hotspot", kind="hotspot", words="tethering share internet phone"),
        Row("VPN", kind="vpn", words="vpn tunnel"),
        Row("Proxy", kind="proxy", words="proxy server"),
    ]


def looks() -> list[Row]:
    start = win.ADVANCED
    return [
        Row("Wallpaper", kind="wallpaper", words="background picture desktop image"),
        Row("How it fits", "", "choice", lambda: _do().fit(), lambda v: _do().set_fit(str(v)), lambda: _do().FITS, "wallpaper fill stretch tile span"),
        Row("Change it by itself", "Takes a picture from the folder below, but never during a game.", "choice", lambda: win.reg_get(win.OWN_KEY, "Slides", 0), _set_slides, SLIDES, "wallpaper slideshow automatic"),
        Row("Make one in your colors", "Six kinds, and never the same twice. It can put up a new one every day.", "button", set=lambda: _open("walls"), more="Open", words="wallpaper maker generate daily"),
        Row("Folder with wallpapers", kind="slides", words="wallpaper slideshow"),
        head("Colors"),
        value("Dark mode in apps", PERSONAL, "AppsUseLightTheme", on=0, off=1, start=1, after=_colors, words="light theme"),
        value("Dark mode in Windows", PERSONAL, "SystemUsesLightTheme", on=0, off=1, start=1, after=_colors, words="light theme start"),
        Row("Accent color", kind="accent", words="accent colour highlight"),
        value("See-through Windows menus", PERSONAL, "EnableTransparency", after=_colors, words="transparency effects blur"),
        value("Color on title bars", r"Software\Microsoft\Windows\DWM", "ColorPrevalence", start=0, after=_colors, words="accent title bar border"),
        head("Lock screen"),
        Row("Lock screen", kind="lockpicture", words="lock screen picture sign in"),
        Row("Screen saver", "", "choice", lambda: _do().saver(), lambda v: _do().set_saver(str(v)), lambda: _do().savers(), "screensaver"),
        Row("It starts after", "", "slider", lambda: max(1, win.spi_number(0x0E) // 60), lambda v: win.spi_param(0x0F, int(v) * 60), (1, 60, " min"), "screensaver timeout"),
        head("Desktop"),
        Row("Icons on the desktop", "", "switch", lambda: win.reg_get(win.ADVANCED, "HideIcons", 0) == 0, lambda _: win.toggle_desktop_icons(), words="hide show desktop"),
        value("This PC", ICONS, "{20D04FE0-3AEA-1069-A2D8-08002B30309D}", on=0, off=1, start=1, hint="On the desktop.", after=_folders, words="desktop icon computer"),
        value("Recycle bin", ICONS, "{645FF040-5081-101B-9F08-00AA002F954E}", on=0, off=1, start=0, hint="On the desktop.", after=_folders, words="desktop icon trash"),
        value("Your folder", ICONS, "{59031a47-3f72-44a7-89c5-5595fe6b30ee}", on=0, off=1, start=1, hint="On the desktop.", after=_folders, words="desktop icon user"),
        head("Start menu and bar of Windows"),
        pick("Start menu shows", start, "Start_Layout", [("Both the same", 0), ("More pinned apps", 1), ("More recommended", 2)], 0, words="start layout pinned"),
        value("Recently added apps", r"Software\Microsoft\Windows\CurrentVersion\Start", "ShowRecentList", words="start menu"),
        value("Tips in the Start menu", start, "Start_IrisRecommendations", words="start ads recommended"),
        pick("The bar of Windows is", start, "TaskbarAl", [("On the left", 0), ("In the middle", 1)], 1, "For when you turn ours off.", "taskbar alignment"),
        value("End task when you right-click it", start + r"\TaskbarDeveloperSettings", "TaskbarEndTask", start=0, words="taskbar kill"),
        head("Letters"),
        Row("Fonts", "All of them, with your own words. You can add some too.", "button", set=lambda: _open("fonts"), more="Look", words="typeface install"),
    ]


def folders() -> list[Row]:
    return [
        value("Show the end of file names", win.ADVANCED, "HideFileExt", on=0, off=1, start=1, hint="Like .png and .exe.", after=_folders, words="extensions extension"),
        Row("Show hidden files", "", "switch", lambda: win.reg_get(win.ADVANCED, "Hidden", 2) == 1, lambda on: (win.reg_set(win.ADVANCED, "Hidden", 1 if on else 2), _folders()), words="hidden folders"),
        value("Show files of Windows itself", win.ADVANCED, "ShowSuperHidden", start=0, hint="Better leave them alone.", after=_folders, words="system protected hidden"),
        Row("File Explorer opens with", "", "choice", lambda: win.reg_get(win.ADVANCED, "LaunchTo", 2), lambda v: win.reg_set(win.ADVANCED, "LaunchTo", v), [("Home", 2), ("This PC", 1), ("Downloads", 3)], "start explorer"),
        value("Checkboxes next to files", win.ADVANCED, "AutoCheckSelect", start=0, after=_folders, words="select"),
        value("Less space between files", win.ADVANCED, "UseCompactMode", start=0, after=_folders, words="compact view"),
        value("Full path in the title", r"Software\Microsoft\Windows\CurrentVersion\Explorer\CabinetState", "FullPath", start=0, after=_folders),
        value("Each folder in its own process", win.ADVANCED, "SeparateProcess", start=0, hint="One that hangs does not take the others with it.", words="crash explorer"),
        value("Show recent files", EXPLORER, "ShowRecent", words="history quick access"),
        value("Show frequently used folders", EXPLORER, "ShowFrequent", words="history quick access"),
        value("Ads from OneDrive in the folders", win.ADVANCED, "ShowSyncProviderNotifications", words="ads onedrive"),
    ]


def apps() -> list[Row]:
    return [
        head("Which program opens it"),
        Row("Which program opens what", kind="defaults", words="default apps browser music player pictures pdf open with"),
        head("Start with Windows"),
        Row("Startup apps", kind="startup", words="startup autostart boot"),
        Row("Startup apps from the Store", kind="storestart", words="startup autostart store"),
        head("Newer versions"),
        Row("Updates for your programs", kind="programs", words="winget upgrade update programs"),
        head("Parts of Windows"),
        Row("Extra parts of Windows", kind="features", words="optional features hyper-v wsl sandbox .net directplay"),
        head("Installed"),
        Row("Apps from the Store", kind="storeapps", words="uninstall repair reset store apps"),
        Row("Installed apps", kind="installed", words="uninstall remove programs"),
    ]


def accounts() -> list[Row]:
    return [
        Row("You", kind="you", words="user name account"),
        head("People on this PC"),
        Row("Users", kind="users", words="add user remove administrator other users family password"),
        head("When you come back"),
        deep("Ctrl+Alt+Delete before signing in", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System", "DisableCAD", 0, 1, 1, words="sign in secure"),
        Row("Lock now", "Win+L does it too.", "button", set=lambda: win.lock(), more="Lock", words="lock screen"),
    ]


def time() -> list[Row]:
    return [
        Row("Clock", kind="clock", words="time date zone"),
        Row("Time zone and clock", kind="zone", words="time zone automatic sync internet set date"),
        head("How it looks"),
        Row("24 hours", "15:30 in place of 3:30 PM. Programs show it when you start them again.", "switch", lambda: _do().clock24(), lambda on: _do().set_clock24(on), words="24 hour am pm format"),
        value("Show seconds in the Windows clock", win.ADVANCED, "ShowSecondsInSystemClock", start=0),
        _region_pick("The week starts on", "iFirstDayOfWeek", [("Monday", "0"), ("Saturday", "5"), ("Sunday", "6")], words="first day calendar region"),
        _region_pick("Dates look like", "sShortDate", [("12/31/2026", "M/d/yyyy"), ("31/12/2026", "dd/MM/yyyy"), ("31.12.2026", "dd.MM.yyyy"), ("31-12-2026", "dd-MM-yyyy"), ("2026-12-31", "yyyy-MM-dd")], words="date format region"),
        _region_pick("Lengths and weights", "iMeasure", [("Metric", "0"), ("US", "1")], words="units meters inches region"),
        head("Keyboards and languages"),
        Row("Languages", kind="languages", words="keyboard layout input language add"),
    ]


def gaming() -> list[Row]:
    return [
        value("Game Mode", GAMEBAR, "AutoGameModeEnabled", hint="Gives a game more of your PC while you play."),
        value("Controller button opens Game Bar", GAMEBAR, "UseNexusForGameBarEnabled", words="xbox"),
        head("Record games"),
        value("Game recording", CAPTURE, "AppCaptureEnabled", hint="Win+Alt+R records the game.", words="game dvr capture"),
        value("Record what happened", CAPTURE, "HistoricalCaptureEnabled", start=0, hint="Keeps the last moments of a game. Win+Alt+G saves them.", words="background recording clips"),
        pick("How far back", CAPTURE, "HistoricalBufferLength", [("15 seconds", 15), ("30 seconds", 30), ("1 minute", 60), ("3 minutes", 180), ("5 minutes", 300), ("10 minutes", 600)], 30, words="clips buffer"),
        pick("Frames", CAPTURE, "VideoEncodingFrameRateMode", [("30 per second", 0), ("60 per second", 1)], 0, words="fps recording"),
        pick("Picture", CAPTURE, "VideoEncodingBitrateMode", [("Normal", 2), ("Better, bigger files", 1)], 2, words="quality bitrate"),
        value("With sound", CAPTURE, "AudioCaptureEnabled", words="recording audio"),
        value("With your microphone", CAPTURE, "MicrophoneCaptureEnabled", start=0, words="recording voice"),
        value("With the pointer", CAPTURE, "CursorCaptureEnabled", words="recording mouse"),
        head("Graphics"),
        Row("Graphics card", kind="gpu", words="gpu nvidia amd performance vrr"),
    ]


def easy() -> list[Row]:
    return [
        head("Seeing"),
        pick("Size of text", r"Software\Microsoft\Accessibility", "TextScaleFactor", [(f"{p}%", p) for p in range(100, 226, 25)], 100, "Only letters, not pictures. It works after you sign in again.", "bigger font text size"),
        system_switch("Animations", 0x1042, 0x1043, "Windows fade and slide.", "animation effects motion"),
        system_switch("Show window contents while dragging", 0x26, 0x25),
        Row("Always show scroll bars", "", "switch", lambda: win.reg_get(r"Control Panel\Accessibility", "DynamicScrollbars", 1) == 0, lambda on: win.reg_set(r"Control Panel\Accessibility", "DynamicScrollbars", int(not on)), words="scrollbar hide"),
        system_slider("Thickness of the text cursor", 0x2006, 0x2007, 1, 20, words="caret width"),
        Row("Color filter", "For color blindness, or gray to stay calm.", "choice", lambda: _do().color_filter(), lambda v: _do().set_color_filter(int(v)), lambda: _do().FILTERS, "color blind grayscale gray invert"),
        Row("Very high contrast", "Black, white and strong colors everywhere.", "switch", lambda: _do().contrast(), lambda on: _do().set_contrast(on), words="high contrast theme"),
        Row("Zoom in", "Ctrl+Alt+Shift+Z. The wheel makes the screen bigger.", "button", set=lambda: _open("zoom"), more="Zoom", words="magnifier"),
        run("Read the screen aloud", "narrator.exe", "Narrator. Ctrl+Win+Enter turns it off again.", words="narrator screen reader blind voice"),
        head("Hearing"),
        value("Both ears hear everything", r"Software\Microsoft\Multimedia\Audio", "AccessibilityMonoMixState", start=0, hint="It works after you sign in again.", words="mono audio one channel"),
        Row("Subtitles for all sound", "Words under everything that speaks. Win+Ctrl+L.", "button", set=lambda: _press(0x5B, 0x11, 0x4C), more="On or off", words="live captions deaf"),
        head("Typing and moving"),
        _help(0x3A, "Sticky keys", "Press Shift, Ctrl and Alt one after the other.", "sticky keys one hand"),
        _sticky(0x3A, "Shortcut for sticky keys", "Pressing Shift five times asks to turn them on. Off is nice for games."),
        _help(0x34, "Caps Lock makes a sound", "Num Lock and Scroll Lock too.", "toggle keys beep"),
        _sticky(0x34, "Shortcut for toggle keys", "Holding Num Lock for five seconds."),
        system_switch("Underline the letters in menus", 0x100A, 0x100B, words="access keys alt"),
        run("Keyboard on the screen", "osk.exe", "Type with the mouse.", words="on-screen keyboard touch"),
        Row("Speak and it types", "Press Win+H in a text field.", "note", words="voice typing dictation"),
    ]


def privacy() -> list[Row]:
    collect = r"SOFTWARE\Policies\Microsoft\Windows\DataCollection"
    return [
        head("Security"),
        Row("Virus protection and firewall", kind="guard", words="windows security defender antivirus scan firewall virus"),
        Row("Encryption", kind="encrypted", words="bitlocker device encryption drive"),
        head("What Windows shares"),
        deep("Send Microsoft only what it must have", collect, "AllowTelemetry", 1, 3, 3, "And not which programs and websites you use.", "telemetry diagnostics data"),
        value("Ads that follow you", r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled", hint="Apps may know what you like.", words="ads tracking advertising id"),
        value("Tips and ads from what you do", r"Software\Microsoft\Windows\CurrentVersion\Privacy", "TailoredExperiencesWithDiagnosticDataEnabled", words="tailored experiences"),
        value("Windows asks what you think", r"Software\Microsoft\Siuf\Rules", "NumberOfSIUFInPeriod", 1, 0, 1, words="feedback"),
        Row("Websites see your languages", "", "switch", lambda: win.reg_get(r"Control Panel\International\User Profile", "HttpAcceptLanguageOptOut", 0) == 0, lambda on: win.reg_set(r"Control Panel\International\User Profile", "HttpAcceptLanguageOptOut", int(not on))),
        value("Windows remembers which apps you open", win.ADVANCED, "Start_TrackProgs", words="track launches"),
        value("Suggestions in the settings", CONTENT, "SubscribedContent-338393Enabled", words="ads"),
        value("Your voice goes to Microsoft", SPEECH + r"\OnlineSpeechPrivacy", "HasAccepted", start=0, hint="Win+H needs this.", words="speech online voice"),
        value("Apps may listen for a word", SPEECH + r"\VoiceActivation\UserPreferenceForAllApps", "AgentActivationEnabled", words="voice activation cortana copilot"),
        head("Search of Windows"),
        value("Pictures and news in it", SEARCH, "IsDynamicSearchBoxEnabled", words="search highlights bing"),
        value("Remember what I looked for", SEARCH, "IsDeviceSearchHistoryEnabled", words="search history"),
        value("Look in my Microsoft account", SEARCH, "IsMSACloudSearchEnabled", words="cloud search onedrive outlook"),
        pick("Hide adult pages", SEARCH, "SafeSearchMode", [("No", 0), ("A little", 1), ("Yes", 2)], 1, words="safesearch"),
        head("Who used it"),
        Row("Who used the camera", "And when.", "used", more="webcam", words="camera webcam recent"),
        Row("Who used the microphone", "And when.", "used", more="microphone", words="recent recorded"),
        Row("Who asked where you are", "And when.", "used", more="location", words="location recent"),
        head("What apps may use"),
        *(access(title, name) for title, name in (("Camera", "webcam"), ("Microphone", "microphone"), ("Location", "location"), ("Notifications", "userNotificationListener"), ("Account info", "userAccountInformation"), ("Contacts", "contacts"), ("Calendar", "appointments"), ("Phone calls", "phoneCall"), ("Call history", "phoneCallHistory"), ("Email", "email"), ("Tasks", "userDataTasks"), ("Messages", "chat"), ("Radios", "radios"), ("Other devices", "bluetoothSync"), ("Info about other apps", "appDiagnostics"), ("Documents", "documentsLibrary"), ("Downloads", "downloadsFolder"), ("Music", "musicLibrary"), ("Pictures", "picturesLibrary"), ("Videos", "videosLibrary"), ("All files", "broadFileSystemAccess"))),
    ]


def update() -> list[Row]:
    return [
        Row("Windows Update", kind="winupdate", words="update check install drivers optional"),
        head("When and how"),
        Row("Pause and hours", kind="updateset", words="pause active hours restart history"),
        deep("Say when it wants to restart", UPDATE, "RestartNotificationsAllowed2", words="restart notification"),
        deep("Updates for Office and others too", UPDATE, "AllowMUUpdateService", words="microsoft products"),
        deep("Load on expensive internet too", UPDATE, "AllowAutoWindowsUpdateDownloadOverMeteredNetwork", hint="Like the hotspot of your phone.", words="metered"),
        deep("New things as soon as they are there", UPDATE, "IsContinuousInnovationOptedIn", words="latest updates early"),
        deep("Share updates with other PCs", r"SOFTWARE\Microsoft\Windows\CurrentVersion\DeliveryOptimization\Config", "DODownloadMode", 1, 0, 1, "Only in your own network. Saves internet.", "delivery optimization bandwidth"),
        head("Your programs"),
        Row("Updates for your programs", kind="programs", words="winget upgrade update programs"),
    ]


def tools() -> list[Row]:
    settings = "ms-settings:"
    return [
        run("Registry Editor", "regedit.exe"),
        run("Task Scheduler", "taskschd.msc"),
        run("Device Manager", "devmgmt.msc", words="drivers hardware"),
        run("Disk Management", "diskmgmt.msc", words="partition format"),
        run("Firewall rules", "wf.msc", words="firewall ports"),
        run("Resource Monitor", "resmon.exe"),
        run("System Information", "msinfo32.exe"),
        run("System Configuration", "msconfig.exe", words="boot safe mode"),
        run("System Restore", "rstrui.exe"),
        run("Control Panel", "control.exe"),
        head("Only Windows can do these"),
        Row("Windows lets no other program near your PIN, your face and your Microsoft account. These open its own window.", kind="note"),
        run("PIN, face and fingerprint", settings + "signinoptions", words="windows hello pin password sign in"),
        run("Microsoft account", settings + "yourinfo", words="email family work school onedrive sync"),
    ]


def pages() -> list[Page]:
    return [
        Page("screen", "Screen", "\ue7f4", screen()),
        Page("sound", "Sound and messages", "\ue767", sound()),
        Page("network", "Network and internet", "\ue701", network()),
        Page("devices", "Bluetooth and devices", "\ue772", devices()),
        Page("power", "Power and battery", "\ue83f", power()),
        Page("look", "Personalization", "\ue8b9", looks()),
        Page("apps", "Apps", "\ue71d", apps()),
        Page("folders", "Files and folders", "\ue8b7", folders()),
        Page("accounts", "Accounts", "\ue77b", accounts()),
        Page("time", "Time and language", "\ue823", time()),
        Page("gaming", "Gaming", "\ue7fc", gaming()),
        Page("access", "Accessibility", "\ue776", easy()),
        Page("privacy", "Privacy and security", "\uea18", privacy()),
        Page("update", "Windows Update", "\ue895", update()),
        Page("system", "This PC", "\ue7f9", system()),
        Page("tools", "Tools", "\ue90f", tools()),
    ]
