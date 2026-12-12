"""Capture the real application with original demo text and synthetic waveform."""
import math
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase, QFont
from app import PracticeWindow
from practice import Segment, VocalMark

app = QApplication([])
for name in ("malgun.ttf", "malgunbd.ttf", "seguisym.ttf"):
    QFontDatabase.addApplicationFont(str(Path(os.environ.get("WINDIR", "C:/Windows"))/"Fonts"/name))
app.setFont(QFont("Malgun Gothic", 10))
app.setStyle("Fusion")
window = PracticeWindow(autosave=None, restore=False, auto_separate=False)
window.resize(1600, 1080)
window.project_path = Path("SingMark — 소리에 남기는 나의 노트.json")
demo = [
    ("Let this quiet note begin", "렛 디스 콰이엇 노트 비긴", "이 조용한 음을 시작해"),
    ("Draw a circle in the sound", "드로 어 서클 인 더 사운드", "소리 안에 동그라미를 그려"),
    ("Leave a little room to breathe", "리브 어 리틀 룸 투 브리드", "숨 쉴 작은 여백을 남겨"),
    ("Keep the final vowel warm", "킵 더 파이널 바월 웜", "마지막 모음을 따뜻하게 유지해"),
    ("Lift the ending like a wave", "리프트 디 엔딩 라이크 어 웨이브", "끝음을 물결처럼 올려"),
    ("Try the gentle phrase again", "트라이 더 젠틀 프레이즈 어겐", "부드러운 소절을 다시 불러"),
    ("Let the pencil follow sound", "렛 더 펜슬 팔로 사운드", "연필이 소리를 따라가게 해"),
]
window.project.segments = [Segment(f"구간 {i+1}", 12000+i*9000, 21000+i*9000, *lines) for i, lines in enumerate(demo)]
current = window.project.segments[1]
current.marks = [VocalMark("pronunciation",0,0,"breath"), VocalMark("pronunciation",6,6,"bend"), VocalMark("pronunciation",18,18,"vibrato")]
window.select_segment(current.id)
window.duration = window.timeline.duration = 180000
window.timeline.position = current.start
window.timeline.peaks = [(.18+.65*abs(math.sin(i*.028))**.6)*(.42+.5*abs(math.sin(i*.19))+.08*math.cos(i*2)) if i%230>25 and i%399>26 else .025 for i in range(1600)]
window.duration_label.setText("3:00.00")
window.current_label.setText("0:21.00")
window.song_name.setText("SingMark · 공개용 데모")
window.vocal_status.setText("공개용 데모 · 직접 작성한 예시 가사와 합성 파형")

window.only_pronunciation(True)
window.free_button.setChecked(False)
window.apply_theme(True)
window.render_project()
window.set_player_expanded(False)
window.workspace.audio_visible(True)
window.play_button.setEnabled(True)
window.show()
window.saved_label.setText("●  데모 화면 · 사용자 데이터 미사용")
for _ in range(6): app.processEvents()
out = ROOT/"docs"/"assets"
out.mkdir(parents=True,exist_ok=True)
window.grab().save(str(out/"practice-dark.png"))
window.apply_theme(False)
for _ in range(6): app.processEvents()
window.grab().save(str(out/"practice-light.png"))
window.apply_theme(True)
current.free_notes = [
    dict(kind="ellipse",color="#e07766",width=3,points=[[200,185],[440,247]]),
    dict(kind="arrow",color="#719dcc",width=3,points=[[690,145],[785,190]]),
    dict(kind="text",color="#e07766",width=1,size=23,text="짧게 숨, 부드럽게 시작",points=[[190,117]]),
    dict(kind="text",color="#719dcc",width=1,size=23,text="끝음은 가볍게",points=[[670,90]]),
]
window.free_button.setChecked(True)
window.render_lyrics()
for _ in range(6): app.processEvents()
window.grab().save(str(out/"free-notes-dark.png"))
window.close()
print("Public demo screenshots rendered")
