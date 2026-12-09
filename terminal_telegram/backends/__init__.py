"""Backend factory: resolves 'auto' | 'macos' | 'windows' into a TerminalBackend."""
from __future__ import annotations

from ..config import BridgeConfig
from .base import TerminalBackend
from .macos import MacOSTerminalBackend
from .windows import WindowsTerminalBackend

__all__ = ["TerminalBackend", "MacOSTerminalBackend", "WindowsTerminalBackend", "create_backend"]


def create_backend(cfg: BridgeConfig, *, platform_name: str | None = None) -> TerminalBackend:
    mode = cfg.resolved_mode(platform_name=platform_name)
    if mode == "macos":
        return MacOSTerminalBackend(cfg.macos)
    if mode == "windows":
        return WindowsTerminalBackend(cfg.windows)
    raise ValueError(f"Unsupported backend mode: {mode!r}")
