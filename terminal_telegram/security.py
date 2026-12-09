"""Security primitives: PBKDF2 passcode gate (idle lock + lockout) and optional fail-closed cutout file."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import pathlib
import re
import stat
import sys
from typing import Callable

PASSCODE_PATTERN = re.compile(r"\d{4,8}")


def passcode_hash(code: str, salt: bytes | None = None, iters: int = 200_000) -> str:
    salt = salt if salt is not None else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), salt, iters)
    return f"pbkdf2_sha256${iters}${salt.hex()}${digest.hex()}"


def passcode_matches(code: str, stored: str) -> bool:
    try:
        scheme, iters, salt, digest = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(calc.hex(), digest)
    except Exception:
        return False


class PasscodeGate:
    """In-memory idle lock + brute-force limiter. Every bridge restart starts locked when enabled."""

    def __init__(
        self,
        *,
        enabled: bool = False,
        idle_s: float = 7200.0,
        max_fail: int = 5,
        lockout_s: float = 1800.0,
        load_hash: Callable[[], str] = lambda: "",
    ) -> None:
        self.enabled = enabled
        self.idle_s = idle_s
        self.max_fail = max_fail
        self.lockout_s = lockout_s
        self._load = load_hash
        self._last: float | None = None
        self._fails = 0
        self._locked_until = 0.0
        self._notified_lock = False

    def state(self, now: float) -> str:
        """Return 'open' | 'locked' | 'lockout'."""
        if not self.enabled:
            return "open"
        if now < self._locked_until:
            return "lockout"
        if self._last is None or now - self._last >= self.idle_s:
            return "locked"
        return "open"

    def touch(self, now: float) -> None:
        self._last = now
        self._notified_lock = False

    def consume_lock_notice(self, now: float) -> bool:
        if not self.enabled or self._last is None or self._notified_lock or now - self._last < self.idle_s:
            return False
        self._notified_lock = True
        return True

    def lockout_minutes(self, now: float) -> int:
        return max(1, int((self._locked_until - now) / 60) + 1)

    def tries_left(self) -> int:
        return self.max_fail - self._fails

    def try_code(self, text: str, now: float) -> str:
        """Return 'ok' | 'bad' | 'lockout' | 'unset'."""
        if now < self._locked_until:
            return "lockout"
        stored = self._load()
        if not stored:
            return "unset"
        if passcode_matches(text.strip(), stored):
            self._fails = 0
            return "ok"
        self._fails += 1
        if self._fails >= self.max_fail:
            self._fails = 0
            self._locked_until = now + self.lockout_s
            return "lockout"
        return "bad"


class CutoutGate:
    """Optional fail-closed switch file (`{"enabled": true}` -> ON, anything else -> OFF).

    When `cutout_file` is empty, the gate is always open.
    """

    def __init__(self, cutout_file: str = "", notice_interval_s: float = 600.0) -> None:
        self.path = pathlib.Path(cutout_file).expanduser() if cutout_file.strip() else None
        self.notice_interval_s = notice_interval_s
        self._last_notice: float | None = None

    def is_enabled(self) -> bool:
        if self.path is None:
            return True
        if not self._trusted(self.path):
            return False
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return False
        return isinstance(raw, dict) and raw.get("enabled") is True

    @staticmethod
    def _trusted(path: pathlib.Path) -> bool:
        try:
            st_file = path.lstat()
            st_dir = path.parent.lstat()
        except OSError:
            return False
        if not (stat.S_ISREG(st_file.st_mode) and stat.S_ISDIR(st_dir.st_mode)):
            return False
        if sys.platform != "win32" and hasattr(os, "getuid"):
            uid = os.getuid()
            if st_file.st_uid != uid or st_dir.st_uid != uid:
                return False
            if (st_file.st_mode & 0o022) or (st_dir.st_mode & 0o022):
                return False
        return True

    def notice_due(self, now: float) -> bool:
        if self._last_notice is not None and now - self._last_notice < self.notice_interval_s:
            return False
        self._last_notice = now
        return True
