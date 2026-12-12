"""Selectable lyric rendering with stable positions beneath inline vocal symbols."""
import math

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor, QTextOption
from PySide6.QtWidgets import QTextEdit
from practice import MARK_KINDS, utf16_length, utf16_slice, mark_symbol_color
from singmark.design import colors


class MarkedLyricLine(QTextEdit):
    location_changed = Signal(str)
    lyric_edited = Signal(str,str)

    def __init__(self,key,size,color):
        super().__init__()
        self.key,self.pixel_size,self.color = key,size,color
        self.light_color = color
        self.dark = False
        self.raw_text = ""
        self.offsets = [0]
        self._signature = None
        self.setReadOnly(True)
        self.setAcceptRichText(False)
        self.setFrameShape(QTextEdit.Shape.NoFrame)
        self.setStyleSheet("QTextEdit { background:transparent; border:0; padding:0; selection-background-color:#b8d895; }")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setMinimumWidth(100)
        self.setFixedHeight(40)
        self.setAccessibleName({"original":"원어 가사 마킹","pronunciation":"발음 가사 마킹","meaning":"한국어 뜻 마킹"}[key])
        self.cursorPositionChanged.connect(lambda:self.location_changed.emit(self.key))
        self.textChanged.connect(self.on_text_edited)

    def on_text_edited(self):
        if self.isReadOnly():
            return
        self.raw_text = self.toPlainText()
        self.offsets = list(range(utf16_length(self.raw_text)+1))
        self.lyric_edited.emit(self.key,self.raw_text)
        self.fit_height()

    def set_edit_mode(self,enabled):
        if enabled == (not self.isReadOnly()):
            return
        self._signature = None
        self.setReadOnly(not enabled)
        self.update_style()

    def update_style(self):
        enabled = not self.isReadOnly()
        c = colors(self.dark)
        background = c.inset if enabled else "transparent"
        edge = c.edge if enabled else "transparent"
        self.setStyleSheet(f"QTextEdit {{ background:{background};border:1px solid {edge};padding:0;selection-background-color:{c.accent};selection-color:{c.on_accent}; }} QTextEdit:focus {{border-color:{c.focus};}}")

    def set_theme(self,dark):
        self.dark = dark
        self.color = colors(dark).ink if self.key=="pronunciation" else colors(dark).muted
        self.update_style()
        if not self.isReadOnly():
            self.blockSignals(True)
            cursor = QTextCursor(self.document())
            cursor.select(QTextCursor.SelectionType.Document)
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(self.color))
            cursor.mergeCharFormat(fmt)
            self.blockSignals(False)

    def text(self):
        return self.toPlainText()

    def focusInEvent(self,event):
        super().focusInEvent(event)
        self.location_changed.emit(self.key)

    def mouseReleaseEvent(self,event):
        super().mouseReleaseEvent(event)
        self.location_changed.emit(self.key)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        QTimer.singleShot(0,self.fit_height)

    def fit_height(self):
        height = max(33,min(220,math.ceil(self.document().size().height())+4))
        if self.height() != height:
            self.setFixedHeight(height)

    def raw_selection(self):
        cursor = self.textCursor()
        start = min(cursor.selectionStart(),len(self.offsets)-1)
        end = min(cursor.selectionEnd(),len(self.offsets)-1)
        return self.offsets[start],self.offsets[end]

    def select_raw(self,start,end):
        cursor = self.textCursor()
        # Last matching position skips prefix symbols before the selected lyric.
        first = max((i for i,p in enumerate(self.offsets) if p == start),default=0)
        last = max((i for i,p in enumerate(self.offsets) if p == end),default=first)
        cursor.setPosition(first)
        cursor.setPosition(last,QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cursor)

    def set_content(self,text,marks,identity=None):
        active = [m for m in marks if m.line == self.key]
        signature = (identity,text,tuple((m.start,m.end,m.kind,m.note) for m in active),self.color,self.pixel_size)
        if not self.isReadOnly():
            self.blockSignals(True)
            if self._signature is None or self._signature[0] != identity or self.toPlainText() != text:
                self.setPlainText(text)
                font = QFont("Malgun Gothic")
                font.setPixelSize(self.pixel_size)
                font.setBold(self.key == "pronunciation")
                self.setFont(font)
                cursor = QTextCursor(self.document())
                cursor.select(QTextCursor.SelectionType.Document)
                fmt = QTextCharFormat()
                fmt.setFont(font)
                fmt.setForeground(QColor(self.color))
                cursor.setCharFormat(fmt)
                self.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._signature = signature
            self.raw_text = text
            self.offsets = list(range(utf16_length(text)+1))
            selections = []
            for mark in active:
                selection = QTextEdit.ExtraSelection()
                selection.cursor = QTextCursor(self.document())
                selection.cursor.setPosition(mark.start)
                selection.cursor.setPosition(mark.end,QTextCursor.MoveMode.KeepAnchor)
                selection.format.setBackground(QColor(MARK_KINDS[mark.kind][2]))
                selection.format.setForeground(QColor("#273b30"))
                selection.format.setFontUnderline(True)
                selections.append(selection)
            self.setExtraSelections(selections)
            self.blockSignals(False)
            self.fit_height()
            return
        if signature == self._signature:
            return
        same_lyric = self._signature is not None and self._signature[:2] == signature[:2]
        selection = self.raw_selection() if same_lyric else (0,0)
        self._signature = signature
        self.raw_text = text
        self.blockSignals(True)
        self.setExtraSelections([])
        self.clear()
        self.offsets = [0]
        cursor = self.textCursor()
        block = cursor.blockFormat()
        block.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cursor.setBlockFormat(block)
        boundaries = sorted({0,utf16_length(text),*(m.start for m in active),*(m.end for m in active)})
        for index,start in enumerate(boundaries):
            for m in active:
                if m.start == start:
                    name,symbol,color = MARK_KINDS[m.kind]
                    token = symbol
                    fmt = QTextCharFormat()
                    font = QFont("Malgun Gothic")
                    font.setPixelSize(self.pixel_size)
                    font.setBold(True)
                    fmt.setFont(font)
                    fmt.setForeground(QColor(mark_symbol_color(m.kind,self.dark)))
                    fmt.setToolTip(m.note or name)
                    cursor.insertText(token,fmt)
                    self.offsets.extend([start]*utf16_length(token))
            if index == len(boundaries)-1:
                break
            end = boundaries[index+1]
            fmt = QTextCharFormat()
            font = QFont("Malgun Gothic")
            font.setPixelSize(self.pixel_size)
            font.setBold(self.key == "pronunciation")
            fmt.setFont(font)
            fmt.setForeground(QColor(self.color))
            covering = [m for m in active if m.start <= start and m.end >= end]
            if covering:
                fmt.setBackground(QColor(MARK_KINDS[covering[-1].kind][2]))
                fmt.setForeground(QColor("#273b30"))
                fmt.setFontUnderline(True)
            cursor.insertText(utf16_slice(text,start,end),fmt)
            self.offsets.extend(range(start+1,end+1))
        self.select_raw(*selection)
        self.blockSignals(False)
        self.fit_height()
