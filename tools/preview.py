"""Render the app's own widgets for visual QA without modifying a user session."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase, QFont
from PySide6.QtTest import QTest
from app import PracticeWindow, SegmentDialog, STYLE
from practice import Segment, VocalMark

app = QApplication([])
for font in ("malgun.ttf","malgunbd.ttf","seguisym.ttf"):
    QFontDatabase.addApplicationFont(str(Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"/font))
app.setFont(QFont("Malgun Gothic",10))
app.setStyle("Fusion")
app.setStyleSheet(STYLE)
window = PracticeWindow(autosave=None,restore=False,auto_separate=False)
window.resize(1280,940)
segment = Segment("후렴 · 호흡과 소리 연결",12000,22000,
    "Sing a little softer, let your voice fly",
    "싱 어 리틀 소프터, 렛 유어 보이스 플라이",
    "조금 더 부드럽게 노래해, 네 목소리가 날아가게",
    marks=[VocalMark("pronunciation",0,0,"breath"),VocalMark("pronunciation",5,11,"soft"),
           VocalMark("pronunciation",14,22,"head","목에 힘을 빼고 가볍게"),VocalMark("pronunciation",23,25,"vibrato")],
    directing_note="앞부분은 작게 시작하고, 끝음에서만 비브라토.")
window.project.segments = [segment,Segment("다음 소절",22000,32000,"One more time","원 모어 타임","한 번 더")]
window.select_segment(segment.id)
window.song_name.setText("나의 연습곡.mp3")
window.song_info.setText("미리보기 · 보컬 디렉팅 예시")
window.duration = window.timeline.duration = 180000
window.duration_label.setText("3:00.00")
window.render_range()
window.show()
app.processEvents()
QTest.qWait(120)
out = Path(__file__).resolve().parents[1]/".test-artifacts"
out.mkdir(exist_ok=True)
window.grab().save(str(out/"main.png"))
window.main_edit_button.click()
QTest.qWait(120)
window.grab().save(str(out/"inline-edit.png"))
window.main_edit_button.click()
window.only_button.click()
window.project.segments.insert(0,Segment("이전 소절",0,12000,pronunciation="조용히 숨을 고르고"))
window.render_lyrics()
app.processEvents()
QTest.qWait(120)
window.grab().save(str(out/"pronunciation.png"))
window.apply_theme(True)
app.processEvents()
QTest.qWait(120)
window.grab().save(str(out/"pronunciation-dark.png"))
window.segment_list.set_insertion(1)
app.processEvents()
window.grab().save(str(out/"insertion.png"))
segment.free_notes = [
    dict(kind="ellipse",color="#e07766",width=3,points=[[180,182],[430,250]]),
    dict(kind="arrow",color="#719dcc",width=3,points=[[665,160],[765,120]]),
    dict(kind="pen",color="#b58ad3",width=3,points=[[730,264],[748,255],[766,266],[784,255],[802,266],[820,255]]),
    dict(kind="text",color="#e07766",width=1,size=23,text="여기서 짧게 숨",points=[[230,120]]),
    dict(kind="text",color="#719dcc",width=1,size=23,text="가볍게 올리기",points=[[690,80]]),
    dict(kind="text",color="#b58ad3",width=1,size=23,text="끝음만 떨기",points=[[730,290]]),
]
window.render_lyrics()
app.processEvents()
window.grab().save(str(out/"free-notes-dark.png"))
window.apply_theme(False)
app.processEvents()
window.grab().save(str(out/"free-notes-light.png"))
window.free_button.setChecked(False)
app.processEvents()
window.grab().save(str(out/"symbols-only.png"))
dialog = SegmentDialog(window,segment,180000)
dialog.show()
app.processEvents()
dialog.grab().save(str(out/"editor.png"))
print(f"main={window.width()}x{window.height()} editor={dialog.width()}x{dialog.height()}")
dialog.close()
window.close()
