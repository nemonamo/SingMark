"""A fixed-coordinate lyric sheet for pen strokes, shapes and movable text."""
from copy import deepcopy
import math
from PySide6.QtCore import Qt, Signal, QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPainterPathStroker, QPen, QFontMetricsF, QTextDocument
from PySide6.QtWidgets import QWidget, QInputDialog
from practice import marked_html


class FreeNotes(QWidget):
    edited = Signal(str,list)
    interaction = Signal()
    history_changed = Signal(bool,bool)
    WIDTH,HEIGHT = 1000,460

    def __init__(self):
        super().__init__()
        self.setFixedHeight(240)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("자유 보컬 노트 · 펜으로 그리거나 텍스트 메모 추가")
        self.identity = None
        self.notes = []
        self.tool = "pen"
        self.color = "#e07766"
        self.stroke_width = 3
        self.text_size = 23
        self.dark = False
        self.lyrics = {}
        self.previous = self.following = self.legacy = ""
        self.selected = None
        self.draft = None
        self.anchor = None
        self.before = None
        self.histories = {}
        self.erasing = False
        self.erase_previous = None
        self.lyric_documents = {}
        self._lyric_signature = None

    def scale_factor(self):
        return min(self.width()/self.WIDTH,self.height()/self.HEIGHT)

    def page_offset(self):
        return QPointF((self.width()-self.WIDTH*self.scale_factor())/2,0)

    def page_point(self,position):
        scale = self.scale_factor()
        position = position-self.page_offset()
        return QPointF(max(0,min(self.WIDTH,position.x()/scale)),max(0,min(self.HEIGHT,position.y()/scale)))

    def set_sheet(self,identity,notes,lyrics,previous,following,legacy,dark,marks=None):
        if self.identity != identity:
            self.finish_gesture()
            self.identity = identity
            self.selected = None
        self.notes = deepcopy(notes)
        self.lyrics,self.previous,self.following,self.legacy,self.dark = lyrics,previous,following,legacy,dark
        marks = marks or []
        signature = (tuple(lyrics.items()),tuple((m.line,m.start,m.end,m.kind,m.note) for m in marks),dark)
        if signature != self._lyric_signature:
            self._lyric_signature = signature
            self.lyric_documents = {}
            for key,size in (("original",22),("pronunciation",34),("meaning",20)):
                if not lyrics.get(key):
                    continue
                document = QTextDocument()
                document.setDocumentMargin(0)
                font = QFont("Malgun Gothic")
                font.setPixelSize(size)
                font.setBold(key == "pronunciation")
                document.setDefaultFont(font)
                color = ("#d8efcb" if dark else "#31583b") if key == "pronunciation" else ("#839888" if dark else "#939f8b")
                document.setDefaultStyleSheet(f"body {{ color:{color}; }}")
                document.setHtml(f'<div align="center" style="color:{color};">{marked_html(lyrics[key],marks,key,dark)}</div>')
                document.setTextWidth(930)
                self.lyric_documents[key] = document
        self.update_history()
        self.update()

    def set_tool(self,tool):
        self.finish_gesture()
        self.tool = tool
        self.setCursor(Qt.CursorShape.ArrowCursor if tool == "move" else Qt.CursorShape.CrossCursor)

    def update_history(self):
        undo,redo = self.histories.get(self.identity,([],[]))
        self.history_changed.emit(bool(undo),bool(redo))

    def commit(self,before):
        if before == self.notes or not self.identity:
            return
        undo,redo = self.histories.setdefault(self.identity,([],[]))
        undo.append(before)
        del undo[:-60]
        redo.clear()
        self.edited.emit(self.identity,deepcopy(self.notes))
        self.update_history()
        self.update()

    def undo(self):
        self.finish_gesture()
        undo,redo = self.histories.get(self.identity,([],[]))
        if undo:
            self.interaction.emit()
            redo.append(deepcopy(self.notes))
            self.notes = undo.pop()
            self.selected = None
            self.edited.emit(self.identity,deepcopy(self.notes))
            self.update_history()
            self.update()

    def redo(self):
        undo,redo = self.histories.get(self.identity,([],[]))
        if redo:
            self.interaction.emit()
            undo.append(deepcopy(self.notes))
            self.notes = redo.pop()
            self.selected = None
            self.edited.emit(self.identity,deepcopy(self.notes))
            self.update_history()
            self.update()

    def path_for(self,note):
        path = QPainterPath()
        points = [QPointF(*point) for point in note["points"]]
        if note["kind"] == "ellipse":
            path.addEllipse(QRectF(points[0],points[-1]).normalized())
        else:
            path.moveTo(points[0])
            for point in points[1:]:
                path.lineTo(point)
            if len(points) == 1:
                path.lineTo(points[0]+QPointF(0.1,0.1))
            if note["kind"] == "arrow" and len(points)>1:
                end,start = points[-1],points[0]
                angle = math.atan2(end.y()-start.y(),end.x()-start.x())
                for offset in (-0.5,0.5):
                    path.moveTo(end-QPointF(math.cos(angle+offset)*18,math.sin(angle+offset)*18))
                    path.lineTo(end)
        return path

    def note_rect(self,note):
        if note["kind"] == "text":
            font = QFont("Malgun Gothic")
            font.setPixelSize(note["size"])
            metrics = QFontMetricsF(font)
            lines = note["text"].split("\n")
            return QRectF(*note["points"][0],max(metrics.horizontalAdvance(line) for line in lines)+12,metrics.height()*len(lines)+8)
        return self.path_for(note).boundingRect().adjusted(-8,-8,8,8)

    def hit(self,point):
        for i in range(len(self.notes)-1,-1,-1):
            note = self.notes[i]
            if note["kind"] == "text":
                if self.note_rect(note).contains(point):
                    return i
            else:
                stroke = QPainterPathStroker()
                stroke.setWidth(max(14,note["width"]+10))
                if stroke.createStroke(self.path_for(note)).contains(point):
                    return i
        return None

    def mousePressEvent(self,event):
        if not self.identity or event.button() not in (Qt.MouseButton.LeftButton,Qt.MouseButton.RightButton):
            return
        self.finish_gesture()
        self.interaction.emit()
        self.setFocus()
        point = self.page_point(event.position())
        self.before = deepcopy(self.notes)
        if event.button() == Qt.MouseButton.RightButton:
            self.erasing = True
            self.selected = None
            self.erase_previous = point
            self.erase_sweep(point,point)
            event.accept()
            return
        if self.tool == "text":
            self.before = None
            self.edit_text(point)
        elif self.tool == "move":
            self.selected = self.hit(point)
            if self.selected is not None:
                self.anchor = point
        else:
            self.draft = dict(kind=self.tool,color=self.color,width=self.stroke_width,points=[[point.x(),point.y()]])
            if self.tool != "pen":
                self.draft["points"].append([point.x(),point.y()])
        self.update()

    def mouseMoveEvent(self,event):
        if self.erasing and event.buttons() & Qt.MouseButton.RightButton:
            point = self.page_point(event.position())
            self.erase_sweep(self.erase_previous,point)
            self.erase_previous = point
            event.accept()
            return
        if not event.buttons() & Qt.MouseButton.LeftButton:
            return
        point = self.page_point(event.position())
        if self.draft:
            if self.tool == "pen":
                if len(self.draft["points"]) < 10000:
                    self.draft["points"].append([point.x(),point.y()])
            else:
                self.draft["points"][-1] = [point.x(),point.y()]
        elif self.anchor is not None and self.selected is not None:
            dx,dy = point.x()-self.anchor.x(),point.y()-self.anchor.y()
            note = self.notes[self.selected]
            xs,ys = zip(*note["points"])
            dx = max(-min(xs),min(self.WIDTH-max(xs),dx))
            dy = max(-min(ys),min(self.HEIGHT-max(ys),dy))
            note["points"] = [[x+dx,y+dy] for x,y in note["points"]]
            self.anchor = point
        self.update()

    def erase_sweep(self,start,end):
        path = QPainterPath(start)
        path.lineTo(end if start != end else end+QPointF(0.01,0.01))
        brush = QPainterPathStroker()
        brush.setWidth(16/self.scale_factor())
        brush.setCapStyle(Qt.PenCapStyle.RoundCap)
        swept = brush.createStroke(path)
        remaining = []
        for note in self.notes:
            if note["kind"] == "text":
                shape = QPainterPath()
                shape.addRect(self.note_rect(note))
            else:
                stroke = QPainterPathStroker()
                stroke.setWidth(note["width"])
                shape = stroke.createStroke(self.path_for(note))
            if not swept.intersects(shape):
                remaining.append(note)
        self.notes = remaining
        self.update()

    def finish_gesture(self):
        if self.before is None:
            return
        if self.draft and len(self.notes)<1000:
            self.notes.append(self.draft)
        before = self.before
        self.draft = self.before = self.anchor = None
        self.erasing = False
        self.erase_previous = None
        self.commit(before)

    def mouseReleaseEvent(self,event):
        if self.erasing and event.button() != Qt.MouseButton.RightButton:
            return
        if self.erasing:
            self.erase_sweep(self.erase_previous,self.page_point(event.position()))
        self.finish_gesture()

    def contextMenuEvent(self,event):
        event.accept()

    def edit_text(self,point,index=None):
        initial = self.notes[index]["text"] if index is not None else ""
        text,ok = QInputDialog.getMultiLineText(self,"자유 메모","메모를 입력하세요 · 이동 도구로 옮기고 더블클릭으로 수정",initial)
        if ok and text.strip() and len(text)<=5000:
            before = deepcopy(self.notes)
            if index is None and len(self.notes)<1000:
                self.notes.append(dict(kind="text",color=self.color,width=1,size=self.text_size,text=text,points=[[point.x(),point.y()]]))
            elif index is not None:
                self.notes[index]["text"] = text
            self.commit(before)

    def mouseDoubleClickEvent(self,event):
        if event.button() == Qt.MouseButton.RightButton:
            self.mousePressEvent(event)
            return
        if self.tool != "move":
            return
        point = self.page_point(event.position())
        index = self.hit(point)
        if index is not None and self.notes[index]["kind"] == "text":
            self.finish_gesture()
            self.interaction.emit()
            self.edit_text(point,index)

    def delete_selected(self):
        if self.selected is not None:
            before = deepcopy(self.notes)
            self.notes.pop(self.selected)
            self.selected = None
            self.commit(before)

    def keyPressEvent(self,event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_Z:
            self.undo()
        elif event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_Y:
            self.redo()
        elif event.key() in (Qt.Key.Key_Delete,Qt.Key.Key_Backspace):
            self.delete_selected()
        else:
            super().keyPressEvent(event)

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor("#19251e" if self.dark else "#fffdf5"))
        p.translate(self.page_offset())
        p.scale(self.scale_factor(),self.scale_factor())
        p.setPen(QPen(QColor("#293b30" if self.dark else "#e8e7da"),1))
        for y in range(90,440,60):
            p.drawLine(20,y,980,y)

        def text(value,y,size,muted=False,bold=False):
            font = QFont("Malgun Gothic")
            font.setPixelSize(size)
            font.setBold(bold)
            p.setFont(font)
            p.setPen(QColor(("#839888" if self.dark else "#939f8b") if muted else ("#d8efcb" if self.dark else "#31583b")))
            p.drawText(QRectF(35,y,930,90),Qt.AlignmentFlag.AlignCenter|Qt.TextFlag.TextWordWrap,value)
        text(self.previous,0,20,True)
        for key,y in (("original",95),("pronunciation",175),("meaning",260)):
            document = self.lyric_documents.get(key)
            if document:
                p.save()
                p.translate(35,y+max(0,(90-document.size().height())/2))
                document.drawContents(p)
                p.restore()
        if not self.identity:
            text("노래의 소절을 선택해 주세요",175,34,bold=True)
        text(self.following,335,20,True)
        for i,note in enumerate(self.notes+([self.draft] if self.draft else [])):
            p.setPen(QPen(QColor(note["color"]),note["width"],Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
            if note["kind"] == "text":
                font = QFont("Malgun Gothic")
                font.setPixelSize(note["size"])
                p.setFont(font)
                p.drawText(self.note_rect(note),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop,note["text"])
            else:
                p.drawPath(self.path_for(note))
            if i == self.selected:
                p.setPen(QPen(QColor("#85aecc"),1,Qt.PenStyle.DashLine))
                p.drawRect(self.note_rect(note))
