import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from app import PracticeWindow, SegmentDialog
from practice import Project, Segment, VocalMark, mark_symbol_color
from PySide6.QtGui import QTextCursor
from note_data import validate_notes
from free_notes import FreeNotes

APP = QApplication.instance() or QApplication([])


class FreeNotesTests(unittest.TestCase):
    def test_free_sheet_retains_inline_colored_symbols_and_drawings(self):
        window = PracticeWindow(autosave=None,restore=False,auto_separate=False)
        try:
            drawing = dict(kind="line",color="#e07766",width=3,points=[[100,200],[300,220]])
            segment = Segment("1",0,1000,pronunciation="가🎵나",marks=[VocalMark("pronunciation",1,1,"quick_breath"),VocalMark("pronunciation",3,4,"bend")],free_notes=[drawing])
            window.project.segments = [segment]
            window.select_segment(segment.id)
            for dark in (False,True):
                window.apply_theme(dark)
                window.free_button.setChecked(False)
                expected = window.lyric_labels["pronunciation"].toPlainText()
                window.free_button.setChecked(True)
                doc = window.free_canvas.lyric_documents["pronunciation"]
                self.assertEqual(doc.toPlainText(),expected)
                self.assertEqual(expected,"가'🎵↗나")
                cursor = QTextCursor(doc)
                cursor.setPosition(1)
                cursor.setPosition(2,QTextCursor.MoveMode.KeepAnchor)
                self.assertEqual(cursor.charFormat().foreground().color().name(),mark_symbol_color("quick_breath",dark))
                self.assertEqual(window.free_canvas.notes,[drawing])
            window.apply_theme(False)
        finally:
            window.close()

    def test_right_drag_erases_crossed_objects_and_undo_restores_whole_gesture(self):
        canvas = FreeNotes()
        canvas.resize(1000,240)
        notes = [dict(kind="line",color="#e07766",width=3,points=[[x,80],[x,240]]) for x in (200,450,700)]
        notes.append(dict(kind="text",color="#719dcc",width=1,size=23,text="메모",points=[[550,140]]))
        notes.append(dict(kind="line",color="#e07766",width=3,points=[[900,300],[950,300]]))
        canvas.set_sheet("song",notes,{},"","","",False)
        canvas.show()
        APP.processEvents()
        def screen(x,y):
            return QPoint(round(canvas.page_offset().x()+x*canvas.scale_factor()),round(y*canvas.scale_factor()))
        try:
            QTest.mousePress(canvas,Qt.MouseButton.RightButton,pos=screen(100,160))
            QTest.mouseMove(canvas,screen(800,160))
            self.assertEqual(len(canvas.notes),1)
            QTest.mouseRelease(canvas,Qt.MouseButton.RightButton,pos=screen(800,160))
            self.assertEqual(canvas.notes,[notes[-1]])
            self.assertEqual(canvas.tool,"pen")
            self.assertEqual(len(canvas.histories["song"][0]),1)
            canvas.undo()
            self.assertEqual(canvas.notes,notes)
            canvas.redo()
            self.assertEqual(canvas.notes,[notes[-1]])
            self.assertEqual(canvas.height(),240)
        finally:
            canvas.close()

    def test_draw_text_move_undo_and_persist_per_segment(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"session.json"
            window = PracticeWindow(path,restore=False,auto_separate=False)
            first,second = Segment("1",0,1000,pronunciation="노래"),Segment("2",1000,2000)
            window.project.segments = [first,second]
            window.select_segment(first.id)
            window.show()
            APP.processEvents()
            canvas = window.free_canvas
            try:
                QTest.mousePress(canvas,Qt.MouseButton.LeftButton,pos=QPoint(100,100))
                QTest.mouseMove(canvas,QPoint(170,140))
                QTest.mouseRelease(canvas,Qt.MouseButton.LeftButton,pos=QPoint(170,140))
                self.assertEqual(len(first.free_notes),1)
                canvas.set_tool("text")
                with patch("free_notes.QInputDialog.getMultiLineText",return_value=("짧게 숨",True)):
                    QTest.mouseClick(canvas,Qt.MouseButton.LeftButton,pos=QPoint(220,80))
                self.assertEqual(first.free_notes[-1]["text"],"짧게 숨")
                before = deepcopy(first.free_notes)
                canvas.set_tool("move")
                QTest.mousePress(canvas,Qt.MouseButton.LeftButton,pos=QPoint(225,85))
                QTest.mouseMove(canvas,QPoint(255,105))
                QTest.mouseRelease(canvas,Qt.MouseButton.LeftButton,pos=QPoint(255,105))
                self.assertNotEqual(first.free_notes[-1]["points"],before[-1]["points"])
                canvas.undo()
                self.assertEqual(first.free_notes,before)
                canvas.redo()
                moved = deepcopy(first.free_notes)
                window.select_segment(second.id)
                self.assertEqual(canvas.notes,[])
                window.select_segment(first.id)
                self.assertEqual(canvas.notes,moved)
                window.save_session()
                loaded = Project.load(path)
                self.assertEqual(loaded.segments[0].free_notes,moved)
                self.assertEqual(loaded.segments[1].free_notes,[])
                dialog = SegmentDialog(window,first,0)
                dialog.commit()
                self.assertEqual(dialog.result_segment.free_notes,moved)
                dialog.close()
            finally:
                window.close()

    def test_old_projects_and_invalid_note_data(self):
        old = Project(segments=[Segment("1",0,1000)]).to_dict()
        del old["segments"][0]["free_notes"]
        self.assertEqual(Project.from_dict(old).segments[0].free_notes,[])
        note = dict(kind="pen",color="#e07766",width=3,points=[[100,200],[300,220]])
        self.assertEqual(validate_notes([note]),[note])
        for change in (dict(points=[[float("nan"),0]]),dict(points=[[1001,0]]),dict(width=-1),dict(kind="script")):
            with self.assertRaises(ValueError):
                validate_notes([{**note,**change}])
