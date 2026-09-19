"""Inspect a real file in the app without touching the user's session."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from app import PracticeWindow, STYLE

app = QApplication([])
for name in ("malgun.ttf","malgunbd.ttf"):
    QFontDatabase.addApplicationFont("C:/Windows/Fonts/"+name)
app.setStyleSheet(STYLE)
window = PracticeWindow(autosave=None,restore=False,auto_separate=False)
window.output.setMuted(True)
window.resize(1280,940)
window.show()
window.load_audio(Path(sys.argv[1]))
deadline = time.monotonic()+15
while (not window.timeline.peaks or not window.duration) and time.monotonic()<deadline:
    QTest.qWait(20)
assert window.timeline.peaks and window.duration,window.timeline.waveform_status
window.play()
QTest.qWait(1200)
assert window.player.position()>200
assert window.player.error().value == 0
window.player.pause()
out = Path(".test-artifacts/waveform.png")
out.parent.mkdir(exist_ok=True)
window.grab().save(str(out))
print(f"duration={window.duration} peaks={len(window.timeline.peaks)} playback={window.player.position()} pitch={window.player.pitchCompensation()}")
window.close()
