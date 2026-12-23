"""The Reader page: text area with sentence highlighting, transport controls, speed and volume,
the 'Read what I copy' toggle, Open and Save to Audio."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QProgressBar, QSlider, QTextEdit, QVBoxLayout, QWidget)

from ..player import PAUSED, PLAYING, PREPARING, STOPPED
from ..sentences import sentence_at
from .theme.band import band_row
from .theme.flowlayout import FlowLayout
from .theme.layout import px
from .theme.manager import manager
from .theme.widgets import GlassCombo, GlassPanel, ToggleSwitch, button, ibutton, icon_only, label


class ReaderEdit(QTextEdit):
    """Editable text. A plain click (no drag) on a sentence asks to jump there."""
    clicked_at = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptRichText(False)
        self.setPlaceholderText("Paste or type text here, or open a .txt, .md, .pdf, .docx or .epub file.")
        self.setAccessibleName("Reader text")
        self._press = None

    def mousePressEvent(self, e):
        self._press = e.position().toPoint() if e.button() == Qt.LeftButton else None
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        if self._press is not None and e.button() == Qt.LeftButton:
            moved = (e.position().toPoint() - self._press).manhattanLength() > 4
            if not moved and not self.textCursor().hasSelection():
                self.clicked_at.emit(self.cursorForPosition(e.position().toPoint()).position())
        self._press = None


class ReaderPage(QWidget):
    open_requested = Signal()
    save_requested = Signal()
    clip_toggled = Signal(bool)

    def __init__(self, win):
        super().__init__()
        self.win = win
        p = win.player
        root = QVBoxLayout(self)
        m = px(18)
        root.setContentsMargins(m, px(12), m, px(8))
        root.setSpacing(px(10))

        # header: title + file buttons + clipboard toggle
        head = FlowLayout(spacing=px(8))
        self.title = label("Reader", "h2")
        head.addWidget(self.title)
        self.btn_open = ibutton("Open file", "folder")
        self.btn_open.setToolTip("Open a .txt, .md, .pdf, .docx or .epub file (Ctrl+O)")
        self.btn_open.clicked.connect(self.open_requested)
        self.btn_paste = ibutton("Paste", "paste")
        self.btn_paste.clicked.connect(self.paste)
        self.btn_clear = ibutton("Clear", "trash")
        self.btn_clear.clicked.connect(self.clear)
        self.btn_save = ibutton("Save to Audio", "save", "primary")
        self.btn_save.setToolTip("Save the text (or the selected text) as a .wav file")
        self.btn_save.clicked.connect(self.save_requested)
        for b in (self.btn_open, self.btn_paste, self.btn_clear, self.btn_save):
            head.addWidget(b)
        clip_box = QWidget()
        cl = QHBoxLayout(clip_box)
        cl.setContentsMargins(px(8), 0, 0, 0)
        cl.setSpacing(px(6))
        self.clip_switch = ToggleSwitch(win.settings.clip_enabled)
        self.clip_switch.setAccessibleName("Read what I copy")
        self.clip_switch.toggled.connect(self.clip_toggled)
        cl.addWidget(label("Read what I copy", "title"))
        cl.addWidget(self.clip_switch)
        clip_box.setToolTip("When on, text you copy anywhere is loaded here and read aloud.")
        head.addWidget(band_row(clip_box))
        root.addLayout(head)

        # text
        panel = GlassPanel("panel", 16)
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(px(8), px(8), px(8), px(8))
        self.edit = ReaderEdit()
        self.edit.setMinimumHeight(px(120))
        pv.addWidget(self.edit)
        root.addWidget(panel, 1)
        self.panel = panel

        # transport
        bar = GlassPanel("panel", 14)
        bv = QVBoxLayout(bar)
        bv.setContentsMargins(px(12), px(8), px(12), px(8))
        controls = FlowLayout(spacing=px(8))
        self.btn_prev = icon_only("prev", "Previous sentence")
        self.btn_play = ibutton("Play", "play", "primary")
        self.btn_stop = icon_only("stop", "Stop")
        self.btn_next = icon_only("next", "Next sentence")
        self.btn_prev.clicked.connect(p.prev)
        self.btn_play.clicked.connect(self.play_clicked)
        self.btn_stop.clicked.connect(p.stop)
        self.btn_next.clicked.connect(p.next)
        for b in (self.btn_prev, self.btn_play, self.btn_stop, self.btn_next):
            controls.addWidget(b)

        self.engine_combo = GlassCombo()
        self.engine_combo.setAccessibleName("Voice engine")
        self.voice_combo = GlassCombo()
        self.voice_combo.setAccessibleName("Voice")
        self.voice_combo.setMinimumWidth(px(150))
        controls.addWidget(self.engine_combo)
        controls.addWidget(self.voice_combo)

        sp = QWidget()
        sl = QHBoxLayout(sp)
        sl.setContentsMargins(px(6), 0, 0, 0)
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(50, 200)
        self.speed.setSingleStep(5)
        self.speed.setPageStep(25)
        self.speed.setValue(round(win.settings.speed * 100))
        self.speed.setFixedWidth(px(120))
        self.speed.setAccessibleName("Speed")
        self.speed_label = label("", "caption")
        self.speed_label.setMinimumWidth(px(44))
        sl.addWidget(label("Speed", "caption"))
        sl.addWidget(self.speed)
        sl.addWidget(self.speed_label)
        controls.addWidget(sp)

        vp = QWidget()
        vl = QHBoxLayout(vp)
        vl.setContentsMargins(px(6), 0, 0, 0)
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(win.settings.volume)
        self.volume.setFixedWidth(px(100))
        self.volume.setAccessibleName("Volume")
        self.volume_label = label("", "caption")
        self.volume_label.setMinimumWidth(px(40))
        vl.addWidget(label("Volume", "caption"))
        vl.addWidget(self.volume)
        vl.addWidget(self.volume_label)
        controls.addWidget(vp)
        bv.addLayout(controls)

        self.export_row = QWidget()
        er = QHBoxLayout(self.export_row)
        er.setContentsMargins(0, 0, 0, 0)
        self.export_label = label("", "caption")
        self.export_bar = QProgressBar()
        self.export_bar.setTextVisible(False)
        self.export_bar.setFixedHeight(px(6))
        self.btn_cancel_export = button("Cancel")
        er.addWidget(self.export_label)
        er.addWidget(self.export_bar, 1)
        er.addWidget(self.btn_cancel_export)
        self.export_row.hide()
        bv.addWidget(self.export_row)
        root.addWidget(bar)

        self.speed.valueChanged.connect(self._speed_changed)
        self.volume.valueChanged.connect(self._volume_changed)
        self.edit.clicked_at.connect(self._clicked)
        self._sync_timer = QTimer(self)
        self._sync_timer.setSingleShot(True)
        self._sync_timer.setInterval(250)
        self._sync_timer.timeout.connect(self._sync_text)
        self.edit.textChanged.connect(self._text_changed)
        self._loading = False
        self._update_speed_label()
        self._update_volume_label()

        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.open_requested)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self.save_requested)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.play_clicked)
        QShortcut(QKeySequence("Media Play"), self, activated=self.play_clicked)

    # ---- text ----------------------------------------------------------------------------------------
    def set_text(self, text: str) -> None:
        self._loading = True
        self.edit.setPlainText(text)
        self._loading = False
        self.win.player.set_text(text)

    def _text_changed(self) -> None:
        if not self._loading:
            self._sync_timer.start()

    def _sync_text(self) -> None:
        text = self.edit.toPlainText()
        if text != self.win.player.text:
            self.win.player.set_text(text)

    def flush_text(self) -> None:
        if self._sync_timer.isActive():
            self._sync_timer.stop()
        self._sync_text()

    def paste(self) -> None:
        from PySide6.QtWidgets import QApplication
        t = QApplication.clipboard().text()
        if t.strip():
            self.set_text(t)
            self.win.status("Pasted text from the clipboard.")

    def clear(self) -> None:
        self.set_text("")
        self.win.status("Cleared.")

    def selected_or_all_text(self) -> str:
        cur = self.edit.textCursor()
        if cur.hasSelection():
            return cur.selectedText().replace("\u2029", "\n")
        return self.edit.toPlainText()

    # ---- controls ------------------------------------------------------------------------------------
    def play_clicked(self) -> None:
        self.flush_text()
        self.win.player.toggle()

    def _speed_changed(self, v: int) -> None:
        self.win.set_speed(v / 100)
        self._update_speed_label()

    def _volume_changed(self, v: int) -> None:
        self.win.set_volume(v)
        self._update_volume_label()

    def _update_speed_label(self) -> None:
        self.speed_label.setText(f"{self.speed.value() / 100:.2f}×".replace(".00", ""))

    def _update_volume_label(self) -> None:
        self.volume_label.setText(f"{self.volume.value()}%")

    def _clicked(self, pos: int) -> None:
        self.flush_text()
        p = self.win.player
        idx = sentence_at(p.sentences, pos)
        if idx >= 0:
            p.jump(idx)

    # ---- refresh from player state -------------------------------------------------------------------
    def refresh(self) -> None:
        p = self.win.player
        if p.state in (PLAYING, PREPARING):
            self.btn_play.setLabel("Pause")
            setattr(self.btn_play, "_icon", "pause"); self.btn_play.update()
        elif p.state == PAUSED:
            self.btn_play.setLabel("Resume")
            setattr(self.btn_play, "_icon", "play"); self.btn_play.update()
        else:
            self.btn_play.setLabel("Play")
            setattr(self.btn_play, "_icon", "play"); self.btn_play.update()
        self.highlight()

    def highlight(self) -> None:
        p = self.win.player
        sels = []
        if p.sentences and (p.state != STOPPED or p.finished is False and p.index > 0):
            s = p.sentences[min(p.index, len(p.sentences) - 1)]
            t = manager().theme
            fmt = QTextCharFormat()
            c = QColor(t.accent)
            c.setAlpha(90)
            fmt.setBackground(c)
            sel = QTextEdit.ExtraSelection()
            cur = QTextCursor(self.edit.document())
            cur.setPosition(min(s.start, self.edit.document().characterCount() - 1))
            cur.setPosition(min(s.end, self.edit.document().characterCount() - 1), QTextCursor.KeepAnchor)
            sel.cursor = cur
            sel.format = fmt
            sels.append(sel)
            if p.state != STOPPED:
                self.edit.setTextCursor(self.edit.textCursor())  # keep user's cursor
        self.edit.setExtraSelections(sels)
        if sels and p.state != STOPPED:
            # scroll so the highlighted sentence is visible, without moving the text cursor
            r = self.edit.cursorRect(sels[0].cursor)
            if r.top() < 0 or r.bottom() > self.edit.viewport().height():
                sb = self.edit.verticalScrollBar()
                sb.setValue(sb.value() + r.top() - self.edit.viewport().height() // 3)
