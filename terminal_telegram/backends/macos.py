"""macOS Terminal backend (default: built-in Terminal.app; works with iTerm, Warp, Ghostty, WezTerm).

Uses clipboard paste + physical macOS key code 9 (Cmd+V) so non-US keyboard layouts
(e.g., Thai Kedmanee/Pattachote) never break paste into Cmd+A or garbled ASCII.
"""
from __future__ import annotations

import pathlib
import subprocess
import time

from ..config import MacOSConfig
from .base import TerminalBackend

_KEY_CODES = {"enter": 36, "esc": 53}


def _escape_applescript(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


class MacOSTerminalBackend(TerminalBackend):
    def __init__(self, cfg: MacOSConfig | None = None) -> None:
        self.cfg = cfg or MacOSConfig()

    @property
    def name(self) -> str:
        return f"macOS {self.cfg.terminal_app}"

    def _frontmost(self) -> str:
        r = subprocess.run(
            ["osascript", "-e", 'tell application "System Events" to get name of first process whose frontmost is true'],
            capture_output=True,
            text=True,
        )
        return r.stdout.strip()

    def is_running(self) -> bool:
        app = _escape_applescript(self.cfg.terminal_app)
        r = subprocess.run(
            ["osascript", "-e", f'tell application "System Events" to exists process "{app}"'],
            capture_output=True,
            text=True,
        )
        return r.stdout.strip().lower() == "true"

    def focus(self) -> str:
        if not self.is_running():
            return "not_front"
        subprocess.run(["open", "-a", self.cfg.terminal_app], check=False)
        time.sleep(0.5)
        front = self._frontmost()
        if front.casefold() != self.cfg.terminal_app.casefold():
            return "not_front"
        return "ok"

    def inject(self, text: str) -> str:
        st = self.focus()
        if st != "ok":
            return st
        utf8_env = {"LANG": "en_US.UTF-8"}
        old_clip = subprocess.run(["pbpaste"], capture_output=True).stdout
        subprocess.run(["pbcopy"], input=text.encode("utf-8"), env=utf8_env, check=False)

        paste_script = (
            'tell application "System Events"\n'
            "key code 9 using command down\n"
            f"delay {self.cfg.paste_delay_seconds:.2f}\n"
            "key code 36\n"
            "end tell"
        )
        rc = 1
        try:
            for _attempt in (1, 2):
                # System Events may quit while idle (-600); wake it and retry once.
                subprocess.run(["open", "-g", "-a", "System Events"], check=False)
                time.sleep(0.4)
                r = subprocess.run(["osascript", "-e", paste_script], capture_output=True, text=True)
                rc = r.returncode
                if rc == 0:
                    break
        finally:
            time.sleep(0.35)
            subprocess.run(["pbcopy"], input=old_clip, env=utf8_env, check=False)

        return "pasted" if rc == 0 else "backend_failed"

    def press_key(self, key_name: str, *, activate: bool = True) -> str:
        code = _KEY_CODES.get(key_name.lower())
        if code is None:
            return "backend_failed"
        if activate:
            st = self.focus()
            if st != "ok":
                return st
        elif self._frontmost().casefold() != self.cfg.terminal_app.casefold():
            return "not_front"

        for _attempt in (1, 2):
            subprocess.run(["open", "-g", "-a", "System Events"], check=False)
            time.sleep(0.25)
            r = subprocess.run(
                ["osascript", "-e", f'tell application "System Events" to key code {int(code)}'],
                capture_output=True,
                text=True,
            )
            if r.returncode == 0:
                return "ok"
        return "backend_failed"

    def screenshot(self, dest: pathlib.Path) -> str:
        r = subprocess.run(["/usr/sbin/screencapture", "-x", str(dest)], capture_output=True, text=True)
        if r.returncode != 0 or not dest.is_file() or dest.stat().st_size == 0:
            return "Screenshot failed (grant Screen Recording permission to Python in System Settings)."
        return ""
