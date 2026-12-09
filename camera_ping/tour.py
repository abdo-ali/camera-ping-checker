"""Guided tour: darkens the window and lights up one part at a time, with a
text bubble that explains it. Steps are given by the main window."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


@dataclass
class TourStep:
    title: str
    html: str
    target: Callable[[], QWidget | None] | None = None  # None: bubble in the centre
    on_enter: Callable[[], None] | None = None


class TourOverlay(QWidget):
    PAD = 6

    def __init__(self, window: QWidget, steps: list[TourStep], on_finish: Callable[[bool], None]):
        super().__init__(window)
        self.window_, self.steps, self.on_finish = window, steps, on_finish
        self.index = 0
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.setFocusPolicy(Qt.StrongFocus)

        self.bubble = QFrame(self)
        self.bubble.setObjectName("bubble")
        self.bubble.setStyleSheet(
            "#bubble { background: white; border: 2px solid #1565c0; border-radius: 10px; }"
            "QLabel { color: #222; background: transparent; }"
            "QPushButton { padding: 5px 14px; }"
        )
        self.bubble.setFixedWidth(430)
        lay = QVBoxLayout(self.bubble)
        lay.setContentsMargins(16, 14, 16, 12)
        self.lbl_step = QLabel()
        self.lbl_step.setStyleSheet("color: #1565c0; font-weight: bold;")
        self.lbl_title = QLabel()
        self.lbl_title.setStyleSheet("font-size: 16px; font-weight: bold;")
        self.lbl_title.setWordWrap(True)
        self.lbl_body = QLabel()
        self.lbl_body.setWordWrap(True)
        self.lbl_body.setTextFormat(Qt.RichText)
        lay.addWidget(self.lbl_step)
        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_body)

        row = QHBoxLayout()
        self.btn_skip = QPushButton("Skip tour")
        self.btn_back = QPushButton("◀ Back")
        self.btn_next = QPushButton("Next ▶")
        self.btn_next.setDefault(True)
        self.btn_next.setStyleSheet("background: #1565c0; color: white; font-weight: bold;")
        row.addWidget(self.btn_skip)
        row.addStretch()
        row.addWidget(self.btn_back)
        row.addWidget(self.btn_next)
        lay.addLayout(row)

        self.btn_skip.clicked.connect(lambda: self.finish(False))
        self.btn_back.clicked.connect(lambda: self.go(self.index - 1))
        self.btn_next.clicked.connect(self._next)

        window.installEventFilter(self)
        self.setGeometry(window.rect())
        self.show()
        self.raise_()
        self.go(0)

    # ---- navigation
    def _next(self) -> None:
        if self.index >= len(self.steps) - 1:
            self.finish(True)
        else:
            self.go(self.index + 1)

    def go(self, i: int) -> None:
        self.index = max(0, min(i, len(self.steps) - 1))
        step = self.steps[self.index]
        if step.on_enter:
            step.on_enter()
        self.lbl_step.setText(f"Step {self.index + 1} of {len(self.steps)}")
        self.lbl_title.setText(step.title)
        self.lbl_body.setText(step.html)
        self.btn_back.setEnabled(self.index > 0)
        last = self.index == len(self.steps) - 1
        self.btn_next.setText("Finish ✔" if last else "Next ▶")
        self.btn_skip.setVisible(not last)
        self._place()
        self.setFocus()

    def finish(self, completed: bool) -> None:
        self.window_.removeEventFilter(self)
        self.hide()
        self.deleteLater()
        self.on_finish(completed)

    # ---- geometry
    def _target_rect(self) -> QRect | None:
        step = self.steps[self.index]
        w = step.target() if step.target else None
        if w is None or not w.isVisible():
            return None
        top_left = w.mapTo(self.window_, QPoint(0, 0))
        return QRect(top_left, w.size()).adjusted(-self.PAD, -self.PAD, self.PAD, self.PAD)

    def _place(self) -> None:
        self.bubble.adjustSize()
        bw, bh = self.bubble.width(), self.bubble.height()
        area = self.rect().adjusted(10, 10, -10, -10)
        t = self._target_rect()
        if t is None:
            x, y = area.center().x() - bw // 2, area.center().y() - bh // 2
        else:
            gap = 14
            if t.bottom() + gap + bh <= area.bottom():  # below
                x, y = t.left(), t.bottom() + gap
            elif t.top() - gap - bh >= area.top():  # above
                x, y = t.left(), t.top() - gap - bh
            elif t.left() - gap - bw >= area.left():  # left
                x, y = t.left() - gap - bw, t.top()
            elif t.right() + gap + bw <= area.right():  # right
                x, y = t.right() + gap, t.top()
            else:  # big target: inside it, centred
                x, y = t.center().x() - bw // 2, t.center().y() - bh // 2
        x = max(area.left(), min(x, area.right() - bw))
        y = max(area.top(), min(y, area.bottom() - bh))
        self.bubble.move(x, y)
        self.update()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.window_ and event.type() == QEvent.Resize:
            self.setGeometry(self.window_.rect())
            self._place()
        return False

    # ---- drawing / input
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shade = QPainterPath()
        shade.setFillRule(Qt.OddEvenFill)  # the target rect becomes a hole
        shade.addRect(QRectF(self.rect()))
        t = self._target_rect()
        if t is not None:
            shade.addRoundedRect(QRectF(t), 8, 8)
        p.fillPath(shade, QColor(0, 0, 0, 150))
        if t is not None:
            p.setPen(QPen(QColor("#ffca28"), 3))
            p.drawRoundedRect(QRectF(t), 8, 8)

    def mousePressEvent(self, event) -> None:
        event.accept()  # block clicks on the app while the tour is open

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key == Qt.Key_Escape:
            self.finish(False)
        elif key in (Qt.Key_Right, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._next()
        elif key == Qt.Key_Left:
            self.go(self.index - 1)
        else:
            super().keyPressEvent(event)
