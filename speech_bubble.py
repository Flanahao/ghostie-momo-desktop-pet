from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class SpeechBubbleWidget(QWidget):
    """Frameless always-on-top click-through speech bubble above the pet."""

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

        self._text = ""
        self._font = QFont("Microsoft YaHei UI", 9)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def show_message(self, text: str, anchor_x: int, anchor_y: int, duration_ms: int = 3600) -> None:
        self._text = text.strip()
        if not self._text:
            self.hide()
            return
        fm = QFontMetrics(self._font)
        max_text_w = 210
        rect = fm.boundingRect(0, 0, max_text_w, 200, Qt.TextWordWrap, self._text)
        w = max(72, rect.width() + 26)
        h = max(36, rect.height() + 26)
        self.resize(w, h)
        self.reposition(anchor_x, anchor_y)
        self.show()
        self.raise_()
        if duration_ms > 0:
            self._hide_timer.start(duration_ms)
        else:
            self._hide_timer.stop()
        self.update()

    def reposition(self, anchor_x: int, anchor_y: int) -> None:
        if not self.isVisible() and not self._text:
            return
        x = anchor_x - self.width() // 2
        y = anchor_y - self.height() - 4
        if self.screen():
            avail = self.screen().availableGeometry()
            x = max(avail.left() + 8, min(x, avail.right() - self.width() - 8))
            y = max(avail.top() + 8, y)
        self.move(x, y)

    def paintEvent(self, _event) -> None:
        if not self._text:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        w = float(self.width())
        h = float(self.height())
        tail_h = 8.0
        box = QRectF(2.0, 2.0, w - 4.0, h - tail_h - 4.0)

        path = QPainterPath()
        path.addRoundedRect(box, 12.0, 12.0)

        # Speech tail pointing down to pet head
        cx = w / 2.0
        tail = QPainterPath()
        tail.moveTo(cx - 6.0, box.bottom() - 1.0)
        tail.lineTo(cx, h - 2.0)
        tail.lineTo(cx + 6.0, box.bottom() - 1.0)
        tail.closeSubpath()
        path = path.united(tail)

        p.setPen(QPen(QColor("#dec5c8"), 1.6))
        p.setBrush(QColor(255, 250, 246, 248))
        p.drawPath(path)

        p.setPen(QColor("#5a4b4f"))
        p.setFont(self._font)
        p.drawText(
            box.adjusted(10.0, 6.0, -10.0, -6.0),
            Qt.AlignCenter | Qt.TextWordWrap,
            self._text,
        )
