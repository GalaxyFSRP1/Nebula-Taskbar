"""Keyboard input for the native Wayland popups.

The compositor sends the keymap chosen for the seat (through libxkbcommon on disk) and key codes. We turn them
into the same key numbers and text Qt gives widgets on X11, so text fields, lists and Escape keep working even
though the popup is a Wayland layer surface and never an active Qt window. When libxkbcommon cannot be loaded
a small US-layout table still covers letters, numbers, arrows, Enter, Escape and Backspace."""

import ctypes
import ctypes.util
from typing import Any

# Qt key numbers (stable Qt 6 ABI; PyQt enums are not needed here)
QT_ESCAPE = 0x01000000
QT_TAB = 0x01000001
QT_BACKTAB = 0x01000002
QT_BACKSPACE = 0x01000003
QT_RETURN = 0x01000004
QT_INSERT = 0x01000006
QT_DELETE = 0x01000007
QT_HOME = 0x01000010
QT_END = 0x01000011
QT_LEFT = 0x01000012
QT_UP = 0x01000013
QT_RIGHT = 0x01000014
QT_DOWN = 0x01000015
QT_PAGEUP = 0x01000016
QT_PAGEDOWN = 0x01000017
QT_F1 = 0x01000030

SPECIAL: dict[int, int] = {
    0xFF1B: QT_ESCAPE,
    0xFF09: QT_TAB,
    0xFE20: QT_BACKTAB,
    0xFF08: QT_BACKSPACE,
    0xFF0D: QT_RETURN,
    0xFF8D: QT_RETURN,
    0xFF63: QT_INSERT,
    0xFFFF: QT_DELETE,
    0xFF50: QT_HOME,
    0xFF57: QT_END,
    0xFF51: QT_LEFT,
    0xFF52: QT_UP,
    0xFF53: QT_RIGHT,
    0xFF54: QT_DOWN,
    0xFF55: QT_PAGEUP,
    0xFF56: QT_PAGEDOWN,
}

# Shift, Control, Alt, Meta, Caps Lock and level shifts are reported through wl_keyboard.modifiers; pressing
# them alone should not insert anything or move the focus in a text field.
SKIP = {
    0xFFE1, 0xFFE2, 0xFFE3, 0xFFE4, 0xFFE5, 0xFFE7, 0xFFE8, 0xFFE9, 0xFFEA, 0xFFEB, 0xFFEC, 0xFF7F, 0xFF14,
    0xFE03, 0xFE11, 0xFE13,
}  # fmt: skip

KP = {
    0xFF80: (" ", 0x20),
    0xFFAA: ("*", 0x2A),
    0xFFAB: ("+", 0x2B),
    0xFFAC: (",", 0x2C),
    0xFFAD: ("-", 0x2D),
    0xFFAE: (".", 0x2E),
    0xFFAF: ("/", 0x2F),
    0xFFB0: ("0", 0x30),
    0xFFB1: ("1", 0x31),
    0xFFB2: ("2", 0x32),
    0xFFB3: ("3", 0x33),
    0xFFB4: ("4", 0x34),
    0xFFB5: ("5", 0x35),
    0xFFB6: ("6", 0x36),
    0xFFB7: ("7", 0x37),
    0xFFB8: ("8", 0x38),
    0xFFB9: ("9", 0x39),
}

# evdev key codes -> (plain character, shifted character) or a Qt key number
FALLBACK_CHARS: dict[int, tuple[str, str]] = {
    2: ("1", "!"), 3: ("2", "@"), 4: ("3", "#"), 5: ("4", "$"), 6: ("5", "%"), 7: ("6", "^"),
    8: ("7", "&"), 9: ("8", "*"), 10: ("9", "("), 11: ("0", ")"), 12: ("-", "_"), 13: ("=", "+"),
    15: ("q", "Q"), 16: ("w", "W"), 17: ("e", "E"), 18: ("r", "R"), 19: ("t", "T"), 20: ("y", "Y"),
    21: ("u", "U"), 22: ("i", "I"), 23: ("o", "O"), 24: ("p", "P"), 25: ("[", "{"), 26: ("]", "}"),
    27: ("\\", "|"), 30: ("a", "A"), 31: ("s", "S"), 32: ("d", "D"), 33: ("f", "F"), 34: ("g", "G"),
    35: ("h", "H"), 36: ("j", "J"), 37: ("k", "K"), 38: ("l", "L"), 39: (";", ":"), 40: ("'", '"'),
    41: ("`", "~"), 43: ("\\", "|"), 44: ("z", "Z"), 45: ("x", "X"), 46: ("c", "C"), 47: ("v", "V"),
    48: ("b", "B"), 49: ("n", "N"), 50: ("m", "M"), 51: (",", "<"), 52: (".", ">"), 53: ("/", "?"),
    55: ("*", "*"), 57: (" ", " "),
}  # fmt: skip

FALLBACK_KEYS: dict[int, int] = {
    14: QT_TAB, 28: QT_RETURN, 96: QT_RETURN, 1: QT_ESCAPE,
    59: QT_F1, 60: QT_F1 + 1, 61: QT_F1 + 2, 62: QT_F1 + 3, 63: QT_F1 + 4, 64: QT_F1 + 5,
    65: QT_F1 + 6, 66: QT_F1 + 7, 67: QT_F1 + 8, 68: QT_F1 + 9, 87: QT_F1 + 10, 88: QT_F1 + 11,
    102: QT_HOME, 103: QT_UP, 104: QT_PAGEUP, 105: QT_LEFT, 106: QT_RIGHT, 107: QT_END,
    108: QT_DOWN, 109: QT_PAGEDOWN, 110: QT_INSERT, 111: QT_DELETE,
}  # fmt: skip


class Keys:
    """Translates evdev key codes into Qt key numbers and text using the compositor's keymap."""

    def __init__(self, data: bytes = b""):
        self.xkb = False
        self.lib: Any = None
        self.ctx: Any = None
        self.keymap: Any = None
        self.state: Any = None
        self.mods = (0, 0, 0, 0)
        if data:
            try:
                self._open(data)
            except Exception:
                self._close_xkb()

    def _open(self, data: bytes) -> None:
        name = ctypes.util.find_library("xkbcommon") or "libxkbcommon.so.0"
        lib = ctypes.CDLL(name)
        lib.xkb_context_new.argtypes = [ctypes.c_int]
        lib.xkb_context_new.restype = ctypes.c_void_p
        lib.xkb_keymap_new_from_string.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        lib.xkb_keymap_new_from_string.restype = ctypes.c_void_p
        lib.xkb_state_new.argtypes = [ctypes.c_void_p]
        lib.xkb_state_new.restype = ctypes.c_void_p
        lib.xkb_state_update_mask.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
        lib.xkb_state_update_mask.restype = ctypes.c_int
        lib.xkb_state_key_get_one_sym.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.xkb_state_key_get_one_sym.restype = ctypes.c_uint32
        lib.xkb_state_key_get_utf8.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t]
        lib.xkb_state_key_get_utf8.restype = ctypes.c_int
        lib.xkb_state_unref.argtypes = [ctypes.c_void_p]
        lib.xkb_keymap_unref.argtypes = [ctypes.c_void_p]
        lib.xkb_context_unref.argtypes = [ctypes.c_void_p]
        ctx = lib.xkb_context_new(0)
        if not ctx:
            raise RuntimeError("xkbcommon could not make a context")
        keymap = lib.xkb_keymap_new_from_string(ctx, bytes(data).split(b"\0", 1)[0], 1, 0)  # XKB_KEYMAP_FORMAT_TEXT_V1
        if not keymap:
            lib.xkb_context_unref(ctx)
            raise RuntimeError("xkbcommon could not read the keymap")
        state = lib.xkb_state_new(keymap)
        if not state:
            lib.xkb_keymap_unref(keymap)
            lib.xkb_context_unref(ctx)
            raise RuntimeError("xkbcommon could not make a key state")
        self.lib, self.ctx, self.keymap, self.state = lib, ctx, keymap, state
        self.xkb = True

    def _close_xkb(self) -> None:
        lib = self.lib
        if lib is not None:
            try:
                if self.state:
                    lib.xkb_state_unref(self.state)
                if self.keymap:
                    lib.xkb_keymap_unref(self.keymap)
                if self.ctx:
                    lib.xkb_context_unref(self.ctx)
            except Exception:
                pass
        self.lib = self.ctx = self.keymap = self.state = None
        self.xkb = False

    def close(self) -> None:
        self._close_xkb()

    def set_mods(self, depressed: int, latched: int, locked: int, group: int) -> None:
        self.mods = (int(depressed), int(latched), int(locked), int(group))
        if self.xkb and self.state:
            try:
                self.lib.xkb_state_update_mask(self.state, self.mods[0], self.mods[1], self.mods[2], 0, 0, self.mods[3])
            except Exception:
                pass

    def key(self, code: int) -> tuple[int, str]:
        depressed, latched, locked, group = self.mods
        shift = bool(depressed & 0x01)
        ctrl = bool(depressed & 0x04)
        alt = bool(depressed & 0x08)
        meta = bool(depressed & 0x40)
        quiet = ctrl or alt or meta
        if self.xkb and self.state:
            try:
                xkb_code = int(code) + 8
                sym = int(self.lib.xkb_state_key_get_one_sym(self.state, xkb_code))
                buf = ctypes.create_string_buffer(64)
                count = int(self.lib.xkb_state_key_get_utf8(self.state, xkb_code, buf, 64))
                text = buf.value[:count].decode("utf-8", "ignore") if count > 0 else ""
            except Exception:
                return self._fallback(code, shift, quiet)
            if sym in SKIP:
                return 0, ""
            if sym in SPECIAL:
                return SPECIAL[sym], ""
            if sym in KP:
                ch, number = KP[sym]
                return number, "" if quiet else ch
            if 0xFFBE <= sym <= 0xFFE0:  # F1 .. F35
                return QT_F1 + (sym - 0xFFBE), ""
            if sym & 0xFF000000 == 0x01000000:  # Unicode keysym
                point = sym & 0x00FFFFFF
                if 0x20 <= point <= 0x10FFFF and not 0xD800 <= point <= 0xDFFF:
                    return point, "" if quiet else chr(point)
                return 0, ""
            if 0x20 <= sym <= 0x7E:
                char = chr(sym)
                key = ord(char.upper()) if "a" <= char <= "z" else sym
                return key, ("" if quiet else char)
            if text:
                point = ord(text[0])
                return (point if 0x20 <= point <= 0x10FFFF and not 0xD800 <= point <= 0xDFFF else 0), ("" if quiet else text)
            return 0, ""
        return self._fallback(code, shift, quiet)

    def _fallback(self, code: int, shift: bool, quiet: bool) -> tuple[int, str]:
        if code in SKIP or code in (29, 42, 54, 56, 58, 97, 100, 125, 126):
            return 0, ""
        if code in FALLBACK_CHARS:
            plain, upper = FALLBACK_CHARS[code]
            char = upper if shift else plain
            key = ord(char.upper()) if "a" <= char <= "z" else ord(char)
            return key, ("" if quiet else char)
        if code in FALLBACK_KEYS:
            return FALLBACK_KEYS[code], ""
        return 0, ""
