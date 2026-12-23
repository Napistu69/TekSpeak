"""The status strip along the bottom of the window. It shows at most 3 lines, so a long message at 28 pt and
200 % scale can never squeeze the reader above it. A long path is shortened in the middle ("...") and the
full message is in the tooltip. Same fix as TekLedger 0.4.2."""
from __future__ import annotations

import re

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from .theme.band import band_row
from .theme.layout import pad, px
from .theme.widgets import ElidedLabel, label

STATUS_LINES = 3


def breakable(text: str) -> str:
    """Let long paths wrap after each folder separator."""
    return re.sub(r"([\\/])", lambda m: m.group(1) + "\u200b", text)


def fit_lines(text: str, fm: QFontMetrics, width: int, lines: int) -> str:
    limit = lines * fm.lineSpacing()

    def fits(t: str) -> bool:
        return fm.boundingRect(QRect(0, 0, width, 1 << 20), int(Qt.TextWordWrap), breakable(t)).height() <= limit

    if fits(text):
        return text
    parts = re.split(r"(?<=[\\/])", text)
    if len(parts) >= 4:
        head, middle, tail = parts[0], parts[1:-2], parts[-2:]
        sep = head[-1]
        while middle:
            middle.pop(len(middle) // 2)
            half = len(middle) // 2
            t = head + "".join(middle[:half]) + "…" + sep + "".join(middle[half:]) + "".join(tail)
            if fits(t):
                return t
    room = width * lines
    while room > 0:
        t = fm.elidedText(text, Qt.ElideMiddle, room)
        if fits(t):
            return t
        room -= max(1, width // 4)
    return "…"


class StatusStrip(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.left = ElidedLabel("")
        self.left.setProperty("role", "caption")
        self.left.setAccessibleName("Open document")
        self.status = label("", "caption", wrap=True)
        self.status.setAccessibleName("Status")
        self.right = label("", "caption")
        self.right.setAccessibleName("Reading position")
        row = QHBoxLayout(self)
        m = min(pad(24), 40)
        row.setContentsMargins(m, px(6), m, px(8))
        row.setSpacing(px(14))
        row.addWidget(self.left, 2)
        row.addWidget(self.status, 5)
        row.addWidget(self.right, 0)
        band_row(self)
        self._full = ""

    def set_status(self, text: str) -> None:
        self._full = text
        self._fit()

    def set_left(self, text: str) -> None:
        self.left.setText(text)
        self.left.setToolTip(text)

    def set_right(self, text: str) -> None:
        self.right.setText(text)

    def _fit(self) -> None:
        fm = QFontMetrics(self.status.font())
        width = max(40, self.status.width() - 4)
        fitted = fit_lines(self._full, fm, width, STATUS_LINES)
        self.status.setText(breakable(fitted))
        self.status.setToolTip(self._full if fitted != self._full else "")
        self.setMaximumHeight(self._cap_height())

    def _cap_height(self) -> int:
        fm = QFontMetrics(self.status.font())
        lay = self.layout()
        m = lay.contentsMargins()
        return STATUS_LINES * fm.lineSpacing() + m.top() + m.bottom() + 4

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def shown_lines(self) -> int:
        fm = QFontMetrics(self.status.font())
        h = fm.boundingRect(QRect(0, 0, max(40, self.status.width() - 4), 1 << 20), int(Qt.TextWordWrap),
                            self.status.text()).height()
        return max(1, round(h / fm.lineSpacing()))
