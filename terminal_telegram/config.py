"""Cross-platform configuration and secret loading for Terminal_Telegram.

Never prints or logs bot tokens or passcode hashes.
Token resolution order:
  1. Environment variable (default: TERMINAL_TELEGRAM_BOT_TOKEN)
  2. macOS Keychain (when on darwin)
  3. Config file fallback (`bot_token` field, discouraged for shared machines)
"""
from __future__ import annotations

from dataclasses import dataclass, field
import getpass
import json
import os
import pathlib
import subprocess
import sys
from typing import Any


def default_data_dir() -> pathlib.Path:
    """Return platform-appropriate per-user state/config directory."""
    env = os.environ.get("TERMINAL_TELEGRAM_HOME", "").strip()
    if env:
        return pathlib.Path(env).expanduser()
    if sys.platform == "win32":
        appdata = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if appdata:
            return pathlib.Path(appdata) / "Terminal_Telegram"
    return pathlib.Path.home() / ".local" / "share" / "terminal_telegram"


def default_config_path() -> pathlib.Path:
    env = os.environ.get("TERMINAL_TELEGRAM_CONFIG", "").strip()
    if env:
        return pathlib.Path(env).expanduser()
    return default_data_dir() / "config.json"


@dataclass
class MacOSConfig:
    terminal_app: str = "Terminal"
    paste_delay_seconds: float = 0.6


@dataclass
class WindowsConfig:
    window_title_hints: list[str] = field(
        default_factory=lambda: ["Windows Terminal", "PowerShell", "Command Prompt", "cmd.exe"]
    )
    paste_shortcut: str = "ctrl+v"  # "ctrl+v" or "ctrl+shift+v"
    paste_delay_seconds: float = 0.4


@dataclass
class BridgeConfig:
    mode: str = "auto"  # "auto" | "macos" | "windows"
    chat_id: str = ""
    bot_token_env: str = "TERMINAL_TELEGRAM_BOT_TOKEN"
    keychain_service: str = "terminal-telegram-bot-token"
    bot_token_fallback: str = ""
    reply_command: str = "terminal-telegram-reply"
    channel_label: str = "Terminal channel"
    max_age_seconds: int = 120
    max_text_length: int = 1500
    passcode_enabled: bool = False
    passcode_hash: str = ""
    passcode_keychain_service: str = "terminal-telegram-passcode"
    passcode_idle_seconds: float = 7200.0
    cutout_file: str = ""
    data_dir: pathlib.Path = field(default_factory=default_data_dir)
    macos: MacOSConfig = field(default_factory=MacOSConfig)
    windows: WindowsConfig = field(default_factory=WindowsConfig)

    @property
    def inbox_dir(self) -> pathlib.Path:
        return self.data_dir / "inbox"

    @property
    def state_dir(self) -> pathlib.Path:
        return self.data_dir / "state"

    @property
    def offset_file(self) -> pathlib.Path:
        return self.state_dir / "offset"

    @property
    def log_file(self) -> pathlib.Path:
        return self.state_dir / "bridge.log"

    def resolved_mode(self, platform_name: str | None = None) -> str:
        m = (self.mode or "auto").strip().lower()
        if m in ("macos", "darwin", "mac"):
            return "macos"
        if m in ("windows", "win", "win32"):
            return "windows"
        plat = (platform_name or sys.platform).lower()
        if plat.startswith("darwin"):
            return "macos"
        if plat.startswith("win"):
            return "windows"
        raise RuntimeError(
            f"Unsupported platform '{plat}' for mode='auto'. "
            "Set mode='macos' or mode='windows' (or implement a custom TerminalBackend)."
        )

    def load_bot_token(self) -> str:
        tok = os.environ.get(self.bot_token_env, "").strip()
        if tok:
            return tok
        if sys.platform == "darwin" and self.keychain_service:
            tok = _macos_keychain_get(self.keychain_service)
            if tok:
                return tok
        if self.bot_token_fallback.strip():
            return self.bot_token_fallback.strip()
        raise RuntimeError(
            f"Telegram bot token not found. Set env var {self.bot_token_env} "
            f"(or store it in macOS Keychain service '{self.keychain_service}')."
        )

    def load_passcode_hash(self) -> str:
        env = os.environ.get("TERMINAL_TELEGRAM_PASSCODE_HASH", "").strip()
        if env:
            return env
        if self.passcode_hash.strip():
            return self.passcode_hash.strip()
        if sys.platform == "darwin" and self.passcode_keychain_service:
            return _macos_keychain_get(self.passcode_keychain_service)
        return ""

    def require_chat_id(self) -> str:
        cid = (os.environ.get("TERMINAL_TELEGRAM_CHAT_ID") or self.chat_id or "").strip()
        if not cid or not cid.lstrip("-").isdigit():
            raise RuntimeError(
                "Owner chat_id not configured. Set TERMINAL_TELEGRAM_CHAT_ID or 'chat_id' in config.json."
            )
        return cid


def _macos_keychain_get(service: str) -> str:
    try:
        r = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", service, "-a", getpass.getuser(), "-w"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def macos_keychain_set(service: str, secret: str) -> bool:
    """Store or update a secret in the current user's macOS login Keychain."""
    try:
        r = subprocess.run(
            [
                "/usr/bin/security",
                "add-generic-password",
                "-U",
                "-s",
                service,
                "-a",
                getpass.getuser(),
                "-w",
                secret,
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return r.returncode == 0
    except Exception:
        return False


def load_config(path: pathlib.Path | str | None = None) -> BridgeConfig:
    cfg_path = pathlib.Path(path).expanduser() if path else default_config_path()
    raw: dict[str, Any] = {}
    if cfg_path.is_file():
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))

    mac_raw = raw.get("macos") or {}
    win_raw = raw.get("windows") or {}

    data_dir = pathlib.Path(raw["data_dir"]).expanduser() if raw.get("data_dir") else default_data_dir()
    return BridgeConfig(
        mode=str(raw.get("mode") or os.environ.get("TERMINAL_TELEGRAM_MODE") or "auto"),
        chat_id=str(raw.get("chat_id") or os.environ.get("TERMINAL_TELEGRAM_CHAT_ID") or ""),
        bot_token_env=str(raw.get("bot_token_env") or "TERMINAL_TELEGRAM_BOT_TOKEN"),
        keychain_service=str(raw.get("keychain_service") or "terminal-telegram-bot-token"),
        bot_token_fallback=str(raw.get("bot_token") or ""),
        reply_command=str(raw.get("reply_command") or "terminal-telegram-reply"),
        channel_label=str(raw.get("channel_label") or "Terminal channel"),
        max_age_seconds=int(raw.get("max_age_seconds") or 120),
        max_text_length=int(raw.get("max_text_length") or 1500),
        passcode_enabled=bool(raw.get("passcode_enabled", False)),
        passcode_hash=str(raw.get("passcode_hash") or ""),
        passcode_keychain_service=str(raw.get("passcode_keychain_service") or "terminal-telegram-passcode"),
        passcode_idle_seconds=float(raw.get("passcode_idle_seconds") or 7200.0),
        cutout_file=str(raw.get("cutout_file") or os.environ.get("TERMINAL_TELEGRAM_CUTOUT_FILE") or ""),
        data_dir=data_dir,
        macos=MacOSConfig(
            terminal_app=str(mac_raw.get("terminal_app") or os.environ.get("TERMINAL_TELEGRAM_MAC_APP") or "Terminal"),
            paste_delay_seconds=float(mac_raw.get("paste_delay_seconds", 0.6)),
        ),
        windows=WindowsConfig(
            window_title_hints=list(
                win_raw.get("window_title_hints")
                or ["Windows Terminal", "PowerShell", "Command Prompt", "cmd.exe"]
            ),
            paste_shortcut=str(win_raw.get("paste_shortcut") or "ctrl+v").lower(),
            paste_delay_seconds=float(win_raw.get("paste_delay_seconds", 0.4)),
        ),
    )
