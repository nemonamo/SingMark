"""Vector controls drawn at the display scale, with native keyboard behaviour."""

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QComboBox, QPushButton

from practice import MARK_KINDS, mark_symbol_color

from .design import colors

PATHS = {
    "brand": "M2 11v3 M6 6v13 M10 2v18 M14 8v14 M18 5v12 M22 9v3",
    "play": "M7 4L20 12L7 20Z",
    "pause": "M7 5h3v14H7z M15 5h3v14h-3z",
    "start": "M5 5v14 M19 5L9 12l10 7z",
    "next": "M19 5v14 M5 5l10 7-10 7z",
    "loop": "M18 2l3 3-3 3 M21 5H7q-4 0-4 5v2 M6 22l-3-3 3-3 M3 19h14q4 0 4-5v-2",
    "speaker": "M3 9h4l5-4v14l-5-4H3z M16 8q3 4 0 8 M19 5q5 7 0 14",
    "folder": "M3 18V5h7l2 3h9v3 M3 19l3-8h16l-3 8z",
    "plus": "M5 12h14 M12 5v14",
    "save": "M4 4h13l3 3v13H4z M8 4v6h8V4 M8 20v-6h8v6",
    "link": "M9 14l6-6 M7 10l-3 3a5 5 0 0 0 7 7l3-3 M10 7l3-3a5 5 0 0 1 7 7l-3 3",
    "list": "M3 4h18v16H3z M10 4v16 M6 8h1 M6 12h1",
    "pen": "M4 16L16 4q1-1 2 0l2 2q1 1 0 2L8 20l-5 1z M14 6l4 4",
    "edit": "M4 6V4h16v2 M12 4v16 M8 20h8",
    "mark": "M3 15h4l3-10 4 15 3-10 2 5h3",
    "focus": "M3 9V4h5 M16 4h5v5 M3 15v5h5 M16 20h5v-5",
    "note": "M9 17V6l11-2v11 M9 17a3.5 3 0 1 1-7 0a3.5 3 0 1 1 7 0 M20 15a3.5 3 0 1 1-7 0a3.5 3 0 1 1 7 0",
    "close": "M5 5l14 14 M5 19L19 5",
    "trash": "M4 6h16 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7",
    "sun": "M7 12a5 5 0 1 0 10 0a5 5 0 1 0-10 0 M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1 1 M18 18l1 1 M5 19l1-1 M18 6l1-1",
    "moon": "M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z",
    "down": "M6 9l6 6 6-6",
    "ellipse": "M3 12a9 8 0 1 0 18 0a9 8 0 1 0-18 0",
    "move": "M12 2v20 M2 12h20 M9 5l3-3 3 3 M9 19l3 3 3-3 M5 9l-3 3 3 3 M19 9l3 3-3 3",
    "arrow": "M4 20L20 4 M9 4h11v11",
    "line": "M4 20L20 4",
    "undo": "M9 5L3 11l6 6 M3 11h10q8 0 8 9",
    "redo": "M15 5l6 6-6 6 M21 11H11q-8 0-8 9",
    "sliders": "M3 7h4m4 0h10 M3 17h10m4 0h4 M7 4h4v6H7z M13 14h4v6h-4z",
}


@lru_cache(maxsize=160)
def vector(key: str, color: str) -> QIcon:
    fill = color if key in ("play", "pause") else "none"
    width = 3 if key == "brand" else 1.8
    svg = f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path stroke="{color}" fill="{fill}" stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round" d="{PATHS[key]}"/></svg>'
    pix = QPixmap(72, 72)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return QIcon(pix)


def glyph(button: QPushButton, key: str, size: int = 17, only: bool = False) -> QPushButton:
    button.setProperty("glyph", key)
    button.setIconSize(QSize(size, size))
    button.setToolTip(button.accessibleName())
    if only:
        button.setText("")
        button.setFixedSize(size + 16, size + 16)
    return button


def recolor(parent, dark: bool) -> None:
    c = colors(dark)
    for button in parent.findChildren(QPushButton):
        if key := button.property("glyph"):
            color = c.on_accent if button.objectName() in ("Play", "Primary") else c.ink
            button.setIcon(vector(key, color))


class Selector(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        vector("down", colors(getattr(self.window(), "dark", False)).muted).paint(
            p, self.width() - 21, (self.height() - 14) // 2, 14, 14
        )
        p.end()


class MarkKey(QPushButton):
    def __init__(self, key: str, slot):
        self.title, self.symbol, _ = MARK_KINDS[key]
        super().__init__(f"{self.symbol}   {self.title}")
        self.key = key
        self.setAccessibleName(self.text())
        self.setObjectName("Key")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(slot)
        self.setMinimumWidth(58)
        self.setToolTip(self.text())

    def sizeHint(self):
        return QSize(92, 64)

    def paintEvent(self, event):
        dark = self.window().dark
        c = colors(dark)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor(c.focus if self.hasFocus() else c.edge if self.underMouse() else "transparent"))
        p.setBrush(QColor(c.selected if self.isDown() else c.edge if self.underMouse() else c.inset))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 7, 7)
        font = QFont("Segoe UI")
        font.setPixelSize(22 if len(self.symbol) < 4 else 17)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor(mark_symbol_color(self.key, dark)))
        p.drawText(0, 2, self.width(), 32, Qt.AlignmentFlag.AlignCenter, self.symbol)
        font = QFont("Malgun Gothic")
        font.setPixelSize(12 if self.width() >= 85 or len(self.title) < 5 else 10)
        p.setFont(font)
        p.setPen(QColor(c.ink))
        p.drawText(0, 33, self.width(), 23, Qt.AlignmentFlag.AlignCenter, self.title)
        p.end()
