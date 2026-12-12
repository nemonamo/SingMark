"""Semantic design tokens and Qt styling for both desktop themes."""

from dataclasses import dataclass

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QWidget


@dataclass(frozen=True)
class Colors:
    base: str
    surface: str
    inset: str
    ink: str
    muted: str
    edge: str
    accent: str
    on_accent: str
    selected: str
    danger: str
    focus: str
    shadow: str


LIGHT = Colors(
    "#eef0f6",
    "#ffffff",
    "#f0f1f7",
    "#202130",
    "#606273",
    "#dadce7",
    "#5842c6",
    "#ffffff",
    "#e9e5ff",
    "#ad3447",
    "#4e39be",
    "#190c0927",
)
DARK = Colors(
    "#111116",
    "#19191f",
    "#24242e",
    "#f6f6fc",
    "#b2b1c2",
    "#33333e",
    "#b5a4ff",
    "#19142b",
    "#342e50",
    "#ff9797",
    "#d1c3ff",
    "#55000000",
)
SMALL, BODY, TITLE, DISPLAY = 12, 13, 17, 40
XS, SM, MD, LG, XL = 4, 8, 12, 16, 24
RADIUS, SHADOW_BLUR, SHADOW_OFFSET = 6, 16, 3


def colors(dark: bool) -> Colors:
    return DARK if dark else LIGHT


def elevate(widget: QWidget, dark: bool) -> None:
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(SHADOW_BLUR)
    shadow.setOffset(0, SHADOW_OFFSET)
    shadow.setColor(QColor(colors(dark).shadow))
    widget.setGraphicsEffect(shadow)


def css(dark: bool) -> str:
    c = colors(dark)
    return f"""
    QWidget {{font-family:'Malgun Gothic';font-size:{BODY}px;color:{c.ink};}}
    QMainWindow,QDialog,QWidget#Root,QWidget#Desk,QScrollArea {{background:{c.base};}}
    QFrame#Header,QFrame#Rail,QFrame#Dock,QFrame#Sheet,QFrame#Song,QFrame#Paper,QFrame#Palette {{background:{c.surface};}}
    QFrame#Header,QFrame#Dock {{border-bottom:1px solid {c.edge};}}
    QFrame#Rail {{border-right:1px solid {c.edge};}}
    QFrame#Palette {{border-top:1px solid {c.edge};}}
    QSplitter::handle {{background:{c.edge};width:1px;}}
    QStatusBar {{background:{c.base};padding:2px 10px;}}
    QStatusBar::item {{border:0;}}
    QLabel {{background:transparent;}}
    QLabel#Brand,QLabel#Hero {{font-weight:700;font-size:{TITLE}px;}}
    QLabel#Eyebrow {{color:{c.accent};font-weight:700;}}
    QLabel#Muted,QStatusBar {{color:{c.muted};font-size:{SMALL}px;}}
    QLabel#Time {{font: bold 21px 'Consolas';color:{c.accent};}}
    QLabel#ContextLyric {{font-size:20px;color:{c.muted};}}
    QLabel#Error {{color:{c.danger};font-weight:600;}}
    QPushButton,QComboBox,QLineEdit,QTextEdit,QDoubleSpinBox {{
        background:{c.surface};border:1px solid {c.edge};border-radius:{RADIUS}px;
        padding:6px 10px;min-height:18px;selection-background-color:{c.accent};selection-color:{c.on_accent};
    }}
    QPushButton {{background:transparent;border-color:transparent;font-weight:600;padding:5px 8px;}}
    QPushButton#Small {{color:{c.muted};}}
    QLabel#Brand {{font:bold 19px 'Segoe UI';}}
    QLabel#Welcome {{font-size:26px;font-weight:bold;}}
    QLabel#Number {{font:bold 13px 'Consolas';color:{c.accent};}}
    QLineEdit#Clock {{font: bold 14px 'Consolas';padding:4px 6px;}}
    QPushButton#Play,QPushButton#Play:disabled {{background:{c.accent};border-radius:22px;border:none;padding:0;min-height:44px;min-width:44px;}}
    QPushButton#Play:disabled {{background:{c.muted};}}
    QPushButton#Play:hover {{background:{c.focus};}}
    QPushButton#Key {{padding:0;min-height:62px;}}
    QFrame#Palette QTabBar::tab {{padding:7px 13px;}}
    QPushButton#Play:focus {{border:2px solid {c.ink};}}
    QPushButton#Mode {{padding:7px 9px;color:{c.muted};}}
    QPushButton#Mode:checked {{background:{c.selected};color:{c.accent};border-color:transparent;}}
    QPushButton#Mode:hover {{background:{c.inset};color:{c.ink};}}
    QFrame#Mixer {{background:{c.inset};border-radius:{RADIUS}px;}}
    QPushButton#Channel {{padding:3px 10px;font-size:12px;color:{c.muted};}}
    QPushButton#Channel:checked {{background:{c.surface};color:{c.accent};border-color:{c.edge};}}
    QPushButton#Channel:disabled {{color:{c.muted};border-color:transparent;}}
    QPushButton#Channel:focus,QPushButton#Mode:focus {{border:2px solid {c.focus};}}
    QComboBox::down-arrow {{image:none;width:0px;}}
    QComboBox {{padding:4px 23px 4px 9px;}}
    QLabel#Separator {{background:{c.edge};}}
    QLabel#Source {{font-weight:600;font-size:14px;}}
    QLabel#Info {{font-size:12px;color:{c.muted};}}
    QPushButton#Small {{padding:4px 8px;font-size:{SMALL}px;}}
    QPushButton#Danger {{color:{c.danger};}}
    QPushButton:hover,QComboBox:hover {{background:{c.inset};border-color:{c.accent};}}
    QPushButton:checked,QPushButton:pressed {{background:{c.selected};color:{c.accent};border-color:{c.accent};}}
    QPushButton#Primary {{background:{c.accent};color:{c.on_accent};border-color:{c.accent};}}
    QPushButton#Primary:hover {{background:{c.ink};color:{c.surface};}}
    QPushButton:disabled,QPushButton#Primary:disabled,QComboBox:disabled,QLineEdit:disabled {{
        background:{c.inset};color:{c.muted};border-color:{c.edge};
    }}
    QLineEdit,QTextEdit,QComboBox,QDoubleSpinBox {{background:{c.inset};}}
    QComboBox {{padding-right:18px;}}
    QComboBox::drop-down {{border:0;width:18px;}}
    QAbstractItemView {{background:{c.surface};outline:none;border:1px solid transparent;
        selection-background-color:{c.selected};selection-color:{c.ink};}}
    QAbstractItemView::item {{padding:5px;}}
    QCheckBox {{color:{c.muted};font-size:12px;spacing:6px;padding:3px;border:1px solid transparent;}}
    QCheckBox:checked {{color:{c.ink};}}
    QCheckBox::indicator {{width:11px;height:11px;border-radius:6px;border:1px solid {c.muted};}}
    QCheckBox::indicator:checked {{background:{c.accent};border:2px solid {c.surface};width:11px;height:11px;}}
    QTabWidget::pane,QScrollArea {{border:0;}}
    QTabBar::tab {{padding:9px 15px;color:{c.muted};border-bottom:2px solid transparent;}}
    QTabBar::tab:selected {{font-weight:700;color:{c.accent};border-bottom-color:{c.accent};}}
    QSlider::groove:horizontal {{height:4px;background:{c.edge};border-radius:2px;}}
    QSlider::sub-page:horizontal {{background:{c.accent};}}
    QSlider::handle:horizontal {{background:{c.accent};width:14px;border-radius:7px;margin:-5px 0;}}
    QScrollBar:vertical {{width:8px;background:transparent;}}
    QScrollBar::handle:vertical {{background:{c.muted};min-height:24px;border-radius:4px;}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
    QToolTip {{background:{c.ink};color:{c.surface};padding:6px;border:none;}}
    QProgressBar {{background:{c.inset};border:none;max-height:4px;}}
    QProgressBar::chunk {{background:{c.accent};}}
    QPushButton:focus,QPushButton#Primary:focus,QComboBox:focus,QTextEdit:focus,QLineEdit:focus,
    QAbstractItemView:focus,QCheckBox:focus,QDoubleSpinBox:focus,QSlider:focus,QTabBar:focus {{
        border:2px solid {c.focus};}}
    """


def install(dark: bool) -> None:
    app = QApplication.instance()
    c = colors(dark)
    style = css(dark)
    if app.styleSheet() == style:
        return
    palette = app.style().standardPalette()
    for role, value in {
        "Window": c.base,
        "WindowText": c.ink,
        "Base": c.surface,
        "Text": c.ink,
        "Button": c.surface,
        "ButtonText": c.ink,
        "Highlight": c.accent,
        "HighlightedText": c.on_accent,
        "PlaceholderText": c.muted,
    }.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(value))
    app.setPalette(palette)
    app.setStyleSheet(style)
