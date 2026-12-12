from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from practice import format_time

from .design import BODY, LG, SM, SMALL, colors
from .icons import Selector


class TrackLabel(QLabel):
    def paintEvent(self, event):
        p = QPainter(self)
        p.setPen(self.palette().windowText().color())
        p.drawText(
            self.rect(),
            Qt.AlignmentFlag.AlignVCenter,
            self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width()),
        )
        p.end()


def caption(value: str = "", role: str = "Muted", wrap: bool = False) -> QLabel:
    label = TrackLabel(value) if role in ("Info", "Source") else QLabel(value)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName(role)
    label.setWordWrap(wrap)
    return label


def action(name: str, slot: Callable | None = None, role: str = "", toggle: bool = False) -> QPushButton:
    b = QPushButton(name)
    b.setAccessibleName(name)
    b.setObjectName(role)
    b.setCheckable(toggle)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if slot:
        b.clicked.connect(slot)
    return b


def horizontal(*items: QWidget | None) -> QHBoxLayout:
    line = QHBoxLayout()
    line.setSpacing(SM)
    for item in items:
        if item is None:
            line.addStretch()
        else:
            line.addWidget(item)
    return line


def stack(parent: QWidget, margin: int = LG, gap: int = SM) -> QVBoxLayout:
    layout = QVBoxLayout(parent)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    return layout


def choice(name: str, options: list, index: int = 0) -> QComboBox:
    combo = Selector()
    combo.setAccessibleName(name)
    for item in options:
        if isinstance(item, tuple):
            combo.addItem(*item)
        else:
            combo.addItem(item)
    combo.setCurrentIndex(index)
    return combo


class CueDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index) -> QSize:
        return QSize(180, 64)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        data = index.data(Qt.ItemDataRole.UserRole + 1)
        if not data:
            super().paint(painter, option, index)
            return
        title, span, preview = data
        c = colors(self.parent().window().dark)
        r = option.rect
        selected = option.state & QStyle.StateFlag.State_Selected
        hover = option.state & QStyle.StateFlag.State_MouseOver
        painter.save()
        painter.fillRect(r, QColor(c.selected if selected else c.inset if hover else c.surface))
        if selected:
            painter.fillRect(r.left(), r.top() + 9, 3, 46, QColor(c.accent))
        painter.setPen(QColor(c.edge))
        painter.drawLine(r.bottomLeft(), r.bottomRight())

        def put(
            x: int, y: int, width: int, text: str, color: str, bold: bool = False, size: int = SMALL
        ):
            font = QFont(option.font)
            font.setPixelSize(size)
            font.setBold(bold)
            painter.setFont(font)
            painter.setPen(QColor(color))
            value = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, max(1, width))
            painter.drawText(
                QRect(r.x() + x, r.y() + y, width, 22), Qt.AlignmentFlag.AlignVCenter, value
            )

        if selected:
            painter.setPen(QPen(QColor(c.accent), 2))
            for i, h in enumerate((4, 9, 6, 3)):
                painter.drawLine(r.x() + 15 + 4 * i, r.y() + 32 - h, r.x() + 15 + 4 * i, r.y() + 32 + h)
        else:
            put(12, 21, 35, f"{index.row() + 1:02}", c.muted, False)
        put(42, 8, r.width() - 60, preview or title, c.ink, True, BODY + 1)
        put(42, 32, r.width() - 60, span, c.muted)
        painter.restore()


class Timeline(QWidget):
    seek = Signal(int)
    trimmed = Signal(int, int)
    trim_started = Signal()

    def __init__(self):
        super().__init__()
        self.duration = self.position = self.start = self.end = 0
        self.dark = False
        self.peaks: list[float] = []
        self.waveform_status = ""
        self._cache = QPixmap()
        self._key = None
        self._source = None
        self.setFixedHeight(90)
        self.cues = ()
        self.drag_edge = None
        self.preview = None
        self.scrubbing = False
        self.setMouseTracking(True)
        self.setToolTip("클릭으로 이동 · 위쪽 양 끝 핸들을 드래그해 구간 조절")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("재생 위치 · 좌우 방향키로 1초 이동")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _x(self, ms: int) -> int:
        return 6 + round((self.width() - 12) * max(0, min(ms, self.duration)) / max(1, self.duration))

    def _draw_track(self) -> None:
        c = colors(self.dark)
        scale = self.devicePixelRatioF()
        self._cache = QPixmap(self.size() * scale)
        self._cache.setDevicePixelRatio(scale)
        self._cache.fill(QColor(c.surface))
        p = QPainter(self._cache)
        track = self.rect().adjusted(5, 21, -5, -4)
        p.fillRect(track, QColor(c.inset))
        start, end = self.preview or (self.start, self.end)
        a, b = self._x(start), self._x(end)
        if b > a:
            p.fillRect(a, 21, b - a, track.height(), QColor(c.selected))
            p.fillRect(a, 21, b - a, 2, QColor(c.accent))
            for x in (a, b):
                p.fillRect(x, 21, 1, track.height(), QColor(c.accent))
                p.fillRect(x - 2, 21, 5, 7, QColor(c.accent))
        if self.duration:
            for ms in self.cues:
                if 0 <= ms < self.duration:
                    x = self._x(ms)
                    p.fillRect(x, 22, 1, 6, QColor(c.muted))
                    p.fillRect(x, 80, 1, 6, QColor(c.muted))
        n = len(self.peaks)
        if n and self.duration:
            count = max(1, track.width() // 3)
            for i in range(count):
                p.setPen(
                    QPen(
                        QColor(
                            c.accent if a <= 6 + 3 * i <= b else "#8879c5" if self.dark else "#9186c4"
                        ),
                        2,
                    )
                )
                first = i * n // count
                v = max(self.peaks[first : max(first + 1, (i + 1) * n // count)], default=0)
                height = max(1, min(28, round(v * 29)))
                p.drawLine(6 + 3 * i, 54 - height, 6 + 3 * i, 54 + height)
        else:
            p.setPen(QColor(c.muted))
            p.drawText(
                track,
                Qt.AlignmentFlag.AlignCenter,
                self.waveform_status
                or ("파형 대기 중" if self.duration else "음원 파일을 이 창에 끌어놓으세요"),
            )
        if self.duration:
            p.setPen(QColor(c.muted))
            p.setFont(QFont("Consolas", 9))
            ticks = max(2, self.width() // 145)
            for i in range(ticks + 1):
                ms = round(self.duration * i / ticks)
                x = min(self.width() - 60, max(0, self._x(ms) - 30))
                p.drawText(
                    QRect(x, 0, 60, 18), Qt.AlignmentFlag.AlignCenter, format_time(ms).split(".")[0]
                )
        p.end()

    def paintEvent(self, event):
        key = (
            self.size(),
            self.devicePixelRatioF(),
            self.duration,
            self.start,
            self.end,
            self.dark,
            self.waveform_status,
            self.cues,
            self.preview,
            len(self.peaks),
        )
        if key != self._key or self._source is not self.peaks:
            self._draw_track()
            self._key, self._source = key, self.peaks
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cache)
        c = colors(self.dark)
        if self.duration:
            x = self._x(self.position)
            pointer = QColor("#ff957d" if self.dark else "#cc3c25")
            if self.preview:
                value = self.preview[self.drag_edge]
                tx = max(0, min(self.width() - 86, self._x(value) - 43))
                p.fillRect(tx, 0, 86, 19, QColor(c.accent))
                p.setPen(QColor(c.on_accent))
                p.drawText(QRect(tx, 0, 86, 19), Qt.AlignmentFlag.AlignCenter, format_time(value))
            p.fillRect(x - 1, 17, 2, 71, pointer)
            for offset in range(5):
                p.fillRect(x - 5 + offset, 16 + offset, 10 - 2 * offset, 1, pointer)
        if self.hasFocus():
            p.setPen(QPen(QColor(c.focus), 2))
            p.drawRect(self.rect().adjusted(1, 1, -1, -1))
        p.end()

    def move_to(self, x: float) -> None:
        if self.duration:
            ratio = (x - 6) / max(1, self.width() - 12)
            self.seek.emit(round(self.duration * min(1, max(0, ratio))))

    def handle_at(self, point):
        if not self.duration or self.end <= self.start or not 15 <= point.y() <= 35:
            return None
        edges = (
            (abs(self._x(v) - point.x()), i)
            for i, v in enumerate((self.start, self.end))
            if v <= self.duration
        )
        dist, edge = min(edges, default=(100, None))
        return edge if dist <= 7 else None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.cancel_drag()
            return
        self.drag_edge = (
            self.handle_at(event.position()) if event.button() == Qt.MouseButton.LeftButton else None
        )
        if self.drag_edge is not None:
            self.trim_started.emit()
            self.preview = (self.start, self.end)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.scrubbing = True
            self.move_to(event.position().x())

    def mouseMoveEvent(self, event):
        if self.drag_edge is not None:
            ms = round(self.duration * (event.position().x() - 6) / max(1, self.width() - 12))
            if self.drag_edge == 0:
                self.preview = (max(0, min(ms, self.end - 100, self.duration - 1)), self.end)
            else:
                self.preview = (self.start, max(self.start + 100, min(ms, self.duration)))
            self.update()
            return
        self.setCursor(
            Qt.CursorShape.SizeHorCursor
            if self.handle_at(event.position()) is not None
            else Qt.CursorShape.PointingHandCursor
        )
        if self.scrubbing and event.buttons() & Qt.MouseButton.LeftButton:
            self.move_to(event.position().x())

    def cancel_drag(self) -> None:
        self.preview = None
        self.drag_edge = None
        self.update()

    def mouseReleaseEvent(self, event):
        self.scrubbing = False
        if event.button() == Qt.MouseButton.LeftButton and self.preview:
            bounds = self.preview
            self.cancel_drag()
            if bounds != (self.start, self.end):
                self.trimmed.emit(*bounds)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.cancel_drag()
            return
        step = {Qt.Key.Key_Left: -1000, Qt.Key.Key_Right: 1000}.get(event.key())
        if step:
            self.seek.emit(min(self.duration, max(0, self.position + step)))
        else:
            super().keyPressEvent(event)
