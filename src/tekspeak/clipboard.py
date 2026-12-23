"""'Read what I copy' rules. Pure logic, no Qt: the window feeds it clipboard text changes."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ClipDecision:
    accept: bool
    text: str = ""
    reason: str = ""


class ClipboardWatch:
    def __init__(self, enabled: bool = False, autoplay: bool = True, ignore_duplicates: bool = True,
                 min_chars: int = 3):
        self.enabled = enabled
        self.autoplay = autoplay
        self.ignore_duplicates = ignore_duplicates
        self.min_chars = max(1, int(min_chars))
        self._last: str | None = None
        self.own_copies: set[str] = set()    # text TekSpeak itself put on the clipboard is not re-read

    def configure(self, *, enabled=None, autoplay=None, ignore_duplicates=None, min_chars=None) -> None:
        if enabled is not None:
            self.enabled = bool(enabled)
        if autoplay is not None:
            self.autoplay = bool(autoplay)
        if ignore_duplicates is not None:
            self.ignore_duplicates = bool(ignore_duplicates)
        if min_chars is not None:
            self.min_chars = max(1, int(min_chars))

    def consider(self, text: str | None) -> ClipDecision:
        if not self.enabled:
            return ClipDecision(False, reason="off")
        t = (text or "").strip()
        if not t:
            return ClipDecision(False, reason="empty")
        if t in self.own_copies:
            self.own_copies.discard(t)
            return ClipDecision(False, reason="own copy")
        if sum(1 for c in t if c.isalnum()) < self.min_chars:
            return ClipDecision(False, reason="too short")
        if self.ignore_duplicates and t == self._last:
            return ClipDecision(False, reason="duplicate")
        self._last = t
        return ClipDecision(True, t)
