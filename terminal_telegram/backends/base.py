"""Abstract TerminalBackend contract — implement this to add any OS or terminal mode."""
from __future__ import annotations

from abc import ABC, abstractmethod
import pathlib


class TerminalBackend(ABC):
    """Platform adapter for focusing, pasting text, sending keys, and screenshotting a terminal."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable name of the target terminal (e.g., 'macOS Terminal', 'Windows Terminal')."""

    @abstractmethod
    def is_running(self) -> bool:
        """True if at least one target terminal window/process is open."""

    @abstractmethod
    def focus(self) -> str:
        """Bring the target terminal window to the foreground.

        Returns: 'ok' | 'not_front' | 'backend_failed'
        """

    @abstractmethod
    def inject(self, text: str) -> str:
        """Focus the terminal, paste `text` via clipboard (preserving user clipboard), and press Enter.

        Returns: 'pasted' | 'not_front' | 'backend_failed'
        """

    @abstractmethod
    def press_key(self, key_name: str, *, activate: bool = True) -> str:
        """Send a physical control key ('enter' | 'esc') to the target terminal.

        Returns: 'ok' | 'not_front' | 'backend_failed'
        """

    @abstractmethod
    def screenshot(self, dest: pathlib.Path) -> str:
        """Capture the main display to `dest` (PNG). Returns '' on success, or an error string."""
