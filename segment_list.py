"""A navigation list with explicit insertion cursors between its cards."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QListWidget


class SegmentList(QListWidget):
    insertion_changed = Signal(object)

    def __init__(self):
        super().__init__()
        self.insertion_index = None
        self.hover_index = None
        self.setMouseTracking(True)
        self.setToolTip("카드: 해당 소절 재생 · 카드 사이: 구간 삽입 위치 선택 · Esc: 삽입 취소")

    def boundary_at(self,point):
        if not self.count():
            return 0
        item = self.itemAt(point)
        if item:
            rect = self.visualItemRect(item)
            index = self.row(item)
            if point.y() >= rect.bottom()-10:
                return index+1
            if point.y() <= rect.top()+3:
                return index
            return None
        for i in range(self.count()):
            if self.visualItemRect(self.item(i)).top() > point.y():
                return i
        return self.count()

    def set_insertion(self,index):
        self.insertion_index = index
        self.insertion_changed.emit(index)
        self.viewport().update()

    def mousePressEvent(self,event):
        if event.button() == Qt.MouseButton.LeftButton:
            index = self.boundary_at(event.position().toPoint())
            self.set_insertion(index)
            if index is not None:
                self.setFocus()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        if self.insertion_index is not None:
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self,event):
        if self.boundary_at(event.position().toPoint()) is not None:
            self.mousePressEvent(event)
            return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self,event):
        self.hover_index = self.boundary_at(event.position().toPoint())
        self.viewport().setCursor(Qt.CursorShape.IBeamCursor if self.hover_index is not None else Qt.CursorShape.ArrowCursor)
        self.viewport().update()
        super().mouseMoveEvent(event)

    def leaveEvent(self,event):
        self.hover_index = None
        self.viewport().update()
        super().leaveEvent(event)

    def keyPressEvent(self,event):
        if event.key() == Qt.Key.Key_Escape:
            self.set_insertion(None)
            event.accept()
            return
        if self.insertion_index is not None and event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter):
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self,event):
        super().paintEvent(event)
        index = self.insertion_index if self.insertion_index is not None else self.hover_index
        if index is None or not 0 <= index <= self.count():
            return
        if not self.count():
            y = 5
        elif index == 0:
            y = self.visualItemRect(self.item(0)).top()+1
        else:
            y = self.visualItemRect(self.item(index-1)).bottom()-3
        painter = QPainter(self.viewport())
        painter.setPen(QPen(self.palette().highlight().color(),3 if self.insertion_index is not None else 1))
        painter.drawLine(4,y,self.viewport().width()-5,y)
        painter.drawLine(4,y-3,4,y+3)
        painter.drawLine(self.viewport().width()-5,y-3,self.viewport().width()-5,y+3)
