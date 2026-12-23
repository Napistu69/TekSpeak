"""Soft dark band behind text that sits straight on a bright window background (Jungle, Dec 17, 2026).

Napistu asked for "a soft dark band behind the text that sits on the Jungle green". The theme colours are not
changed. The band is painted only when the theme's text would fall under 4.5:1 on the brightest part of its
background (Jungle); every other built-in theme keeps its look exactly. It hugs the text (or the row of
text and flat buttons), with rounded corners and a feathered edge, and is never a full-width panel.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QLabel, QLayout, QPushButton, QWidget

from .colour import contrast


def might_be_rich(txt: str) -> bool:
    return "<" in txt and ">" in txt
from .manager import manager as mgr
from .widgets import ShrinkLabel

TEXT_MIN = 4.5          # the same requirement as the theme readability check; never lowered
BAND_ALPHA = 140        # about 55 %: soft, yet white and secondary text on it are well over 4.5:1
FEATHER = ((7, 22), (5, 34), (3, 50))   # (extra pixels, alpha) rings that soften the edge
PAD_X, PAD_Y = 10, 4


def band_colour(t) -> str:
    """The theme's own darkest background shade, so the band belongs to the theme."""
    return t.base_bottom


def needs_band(t) -> bool:
    return contrast(t.text, t.base_top) < TEXT_MIN


def _over(top: str, alpha: int, bottom: str) -> str:
    a = alpha / 255
    f = [int(top[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(bottom[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(round(a * x + (1 - a) * y) for x, y in zip(f, b))


def band_surface(t) -> str:
    """The colour the text sits on: the band over the brightest background, or the background itself."""
    return _over(band_colour(t), BAND_ALPHA, t.base_top) if needs_band(t) else t.base_top


def paint_band(p: QPainter, rect: QRectF) -> None:
    t = mgr().theme
    if not needs_band(t) or rect.isEmpty():
        return
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    base = QColor(band_colour(t))
    for extra, alpha in FEATHER:
        c = QColor(base)
        c.setAlpha(alpha)
        p.setBrush(c)
        r = rect.adjusted(-extra, -extra, extra, extra)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
    c = QColor(base)
    c.setAlpha(BAND_ALPHA)
    p.setBrush(c)
    p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
    p.restore()


def text_rect(lb: QLabel) -> QRect:
    """Where the label's text is drawn (a wrapped label can be much wider than its words)."""
    fm = lb.fontMetrics()
    flags = int(lb.alignment()) | (Qt.TextWordWrap if lb.wordWrap() else 0)
    r = lb.contentsRect()
    m = lb.margin()
    if m > 0:
        r = r.adjusted(m, m, -m, -m)
    txt = lb.text()
    if lb.textFormat() == Qt.RichText or (lb.textFormat() == Qt.AutoText and might_be_rich(txt)):
        from PySide6.QtGui import QTextDocument
        doc = QTextDocument()
        doc.setDefaultFont(lb.font())
        doc.setDocumentMargin(0)
        doc.setHtml(txt)
        t = QRect(r.left(), r.top(), round(doc.idealWidth()) + 1, round(doc.size().height()))
        return t.intersected(lb.rect())
    t = fm.boundingRect(r, flags, txt)
    if lb.wordWrap():
        hfw = lb.heightForWidth(r.width())
        if hfw > 0:
            t.setHeight(min(t.height(), hfw))
    return t.intersected(lb.rect())


def band_rect_for_label(lb: QLabel, k: float) -> QRectF:
    return QRectF(text_rect(lb)).adjusted(-PAD_X * k, -PAD_Y * k, PAD_X * k, PAD_Y * k)


class BandLabel(ShrinkLabel):
    """A label that paints the soft band behind its own text when the background is bright.
    Same sizing rules as the ordinary labels (ShrinkLabel)."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setProperty("band", True)

    def paintEvent(self, ev):
        if self.text():
            p = QPainter(self)
            paint_band(p, band_rect_for_label(self, mgr().base_px / 14))
            p.end()
        super().paintEvent(ev)


def _visible_items(lay: QLayout):
    for i in range(lay.count()):
        it = lay.itemAt(i)
        w = it.widget()
        if w is not None:
            if w.isVisibleTo(w.parentWidget()) or not w.isHidden():
                yield w
        elif it.layout() is not None:
            yield from _visible_items(it.layout())


class _RowBands(QObject):
    """Paints one soft band behind each line of a row of labels and flat buttons."""

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.host = host
        host.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if obj is self.host and ev.type() == QEvent.Paint and needs_band(mgr().theme):
            k = mgr().base_px / 14
            rects = []
            for w in _visible_items(self.host.layout()):
                if isinstance(w, QLabel) and (not w.text() or w.isHidden()):
                    continue
                if isinstance(w, QPushButton) and w.isHidden():
                    continue
                if isinstance(w, QLabel):
                    r = text_rect(w).translated(w.mapTo(self.host, w.rect().topLeft()) - w.rect().topLeft())
                elif isinstance(w, QPushButton):
                    r = w.geometry()
                else:
                    continue
                rects.append(QRectF(r))
            # join items on the same line into one band
            lines: list[QRectF] = []
            for r in sorted(rects, key=lambda r: r.center().y()):
                for ln in lines:
                    if abs(ln.center().y() - r.center().y()) < max(ln.height(), r.height()) * 0.6:
                        lines[lines.index(ln)] = ln.united(r)
                        break
                else:
                    lines.append(QRectF(r))
            p = QPainter(self.host)
            for ln in lines:
                paint_band(p, ln.adjusted(-PAD_X * k, -PAD_Y * k, PAD_X * k, PAD_Y * k))
            p.end()
        return False


def band_row(host: QWidget) -> QWidget:
    """Mark a widget whose layout holds a row of text and flat buttons straight on the background."""
    host.setProperty("band_row", True)
    host._band_filter = _RowBands(host)
    return host
