"""Windows Terminal / PowerShell / cmd.exe backend using pure Python stdlib ctypes (Win32 API).

Zero third-party packages required:
  - Window discovery & focus: user32.EnumWindows + ShowWindow + SetForegroundWindow
  - Clipboard save/restore: user32 OpenClipboard / CF_UNICODETEXT (full UTF-16 / Thai support)
  - Physical key injection: user32.SendInput with virtual-key codes (Ctrl+V / Ctrl+Shift+V, Enter, Esc)
  - Screenshot: built-in PowerShell (.NET System.Windows.Forms + System.Drawing)
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import pathlib
import subprocess
import sys
import time

from ..config import WindowsConfig
from .base import TerminalBackend

# Win32 constants
_CF_UNICODETEXT = 13
_GMEM_MOVEABLE = 0x0002
_SW_RESTORE = 9
_INPUT_KEYBOARD = 1
_KEYEVENTF_KEYUP = 0x0002
_VK_RETURN = 0x0D
_VK_SHIFT = 0x10
_VK_CONTROL = 0x11
_VK_ESCAPE = 0x1B
_VK_V = 0x56

_KEY_VK = {"enter": _VK_RETURN, "esc": _VK_ESCAPE}


class WindowsTerminalBackend(TerminalBackend):
    def __init__(self, cfg: WindowsConfig | None = None) -> None:
        self.cfg = cfg or WindowsConfig()

    @property
    def name(self) -> str:
        return "Windows Terminal"

    def _require_windows(self) -> bool:
        return sys.platform == "win32"

    def _find_window(self) -> int | None:
        """Return HWND of the first visible window whose title matches `window_title_hints`."""
        if not self._require_windows():
            return None
        user32 = ctypes.windll.user32
        hints = [h.casefold() for h in self.cfg.window_title_hints if h.strip()]
        matches: list[tuple[int, int]] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _enum_cb(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.casefold()
            for rank, hint in enumerate(hints):
                if hint in title:
                    matches.append((rank, hwnd))
                    break
            return True

        user32.EnumWindows(_enum_cb, 0)
        if not matches:
            return None
        matches.sort(key=lambda pair: pair[0])
        return matches[0][1]

    def is_running(self) -> bool:
        return self._find_window() is not None

    def focus(self) -> str:
        if not self._require_windows():
            return "backend_failed"
        hwnd = self._find_window()
        if not hwnd:
            return "not_front"
        user32 = ctypes.windll.user32
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, _SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.25)
        return "ok" if user32.GetForegroundWindow() == hwnd else "not_front"

    @staticmethod
    def _clipboard_get() -> str | None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        if not user32.OpenClipboard(0):
            return None
        try:
            handle = user32.GetClipboardData(_CF_UNICODETEXT)
            if not handle:
                return None
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                return None
            try:
                return ctypes.wstring_at(ptr)
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()

    @staticmethod
    def _clipboard_set(text: str) -> bool:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        data = text.encode("utf-16-le") + b"\x00\x00"
        if not user32.OpenClipboard(0):
            return False
        try:
            user32.EmptyClipboard()
            hmem = kernel32.GlobalAlloc(_GMEM_MOVEABLE, len(data))
            if not hmem:
                return False
            ptr = kernel32.GlobalLock(hmem)
            if not ptr:
                kernel32.GlobalFree(hmem)
                return False
            ctypes.memmove(ptr, data, len(data))
            kernel32.GlobalUnlock(hmem)
            return bool(user32.SetClipboardData(_CF_UNICODETEXT, hmem))
        finally:
            user32.CloseClipboard()

    @staticmethod
    def _send_vk_combo(vks: list[int]) -> bool:
        """Press all keys in `vks` down, then release in reverse order via Win32 SendInput."""
        user32 = ctypes.windll.user32

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", wintypes.WORD),
                ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
            ]

        class _INPUT_UNION(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]

        events: list[INPUT] = []
        for vk in vks:
            events.append(INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(wVk=vk, dwFlags=0))))
        for vk in reversed(vks):
            events.append(INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(wVk=vk, dwFlags=_KEYEVENTF_KEYUP))))

        arr = (INPUT * len(events))(*events)
        sent = user32.SendInput(len(events), ctypes.byref(arr), ctypes.sizeof(INPUT))
        return sent == len(events)

    def inject(self, text: str) -> str:
        st = self.focus()
        if st != "ok":
            return st
        old_clip = self._clipboard_get()
        if not self._clipboard_set(text):
            return "backend_failed"
        try:
            combo = [_VK_CONTROL, _VK_SHIFT, _VK_V] if self.cfg.paste_shortcut == "ctrl+shift+v" else [_VK_CONTROL, _VK_V]
            if not self._send_vk_combo(combo):
                return "backend_failed"
            time.sleep(self.cfg.paste_delay_seconds)
            if not self._send_vk_combo([_VK_RETURN]):
                return "backend_failed"
            return "pasted"
        finally:
            time.sleep(0.25)
            if old_clip is not None:
                self._clipboard_set(old_clip)

    def press_key(self, key_name: str, *, activate: bool = True) -> str:
        vk = _KEY_VK.get(key_name.lower())
        if vk is None or not self._require_windows():
            return "backend_failed"
        if activate:
            st = self.focus()
            if st != "ok":
                return st
        return "ok" if self._send_vk_combo([vk]) else "backend_failed"

    def screenshot(self, dest: pathlib.Path) -> str:
        if not self._require_windows():
            return "Windows screenshot backend requires win32."
        ps_dest = str(dest).replace("'", "''")
        script = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
            "$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
            "$bmp = New-Object System.Drawing.Bitmap($b.Width, $b.Height); "
            "$g = [System.Drawing.Graphics]::FromImage($bmp); "
            "$g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size); "
            f"$bmp.Save('{ps_dest}', [System.Drawing.Imaging.ImageFormat]::Png); "
            "$g.Dispose(); $bmp.Dispose()"
        )
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if r.returncode != 0 or not dest.is_file() or dest.stat().st_size == 0:
            return f"Windows screenshot failed: {r.stderr.strip()[:120]}"
        return ""
