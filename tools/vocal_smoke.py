"""Verify cached real vocals, waveform and source switching without changing user data."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtMultimedia import QMediaPlayer
from app import PracticeWindow, STYLE

app = QApplication([])
for name in ("malgun.ttf","malgunbd.ttf","seguisym.ttf"):
    QFontDatabase.addApplicationFont("C:/Windows/Fonts/"+name)
app.setStyleSheet(STYLE)
window = PracticeWindow(autosave=None,restore=False)
window.output.setMuted(True)
window.resize(1280,940)
window.show()

def wait(predicate,seconds=15):
    until = time.monotonic()+seconds
    while not predicate() and time.monotonic()<until:
        QTest.qWait(20)
    assert predicate(),window.vocal_status.text()

try:
    source = Path(sys.argv[1]).resolve()
    window.load_audio(source)
    wait(lambda:window.vocal_path and window.timeline.peaks and window.duration)
    assert window.waveform_choice.currentIndex() == 1
    assert window.listen_choice.currentIndex() == 0
    window.range_start,window.range_end = 12000,18000
    window.render_range()
    window.seek(14000)
    window.play()
    wait(lambda:window.player.position()>14200)
    position = window.player.position()
    print("before switch",position,flush=True)
    window.listen_choice.setCurrentIndex(1)
    wait(lambda:window._audio_switch is None and window.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState)
    print("after switch",window.player.position(),window.player.mediaStatus(),window.player.duration(),flush=True)
    QTest.qWait(1500)
    print("after settling",window.player.position(),window.player.mediaStatus(),window.player.playbackState(),window.player.errorString(),flush=True)
    wait(lambda:window.player.position()>position+200)
    assert (window.range_start,window.range_end)==(12000,18000)
    assert window.project.audio_path==str(source)
    assert window.mr_path
    position = window.player.position()
    window.listen_choice.setCurrentIndex(2)
    wait(lambda:window._audio_switch is None and window.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState)
    wait(lambda:window.player.position()>position+200)
    assert Path(window.player.source().toLocalFile()) == Path(window.mr_path)
    assert (window.range_start,window.range_end)==(12000,18000)
    window.player.pause()
    window.listen_choice.setCurrentIndex(0)
    wait(lambda:window._audio_switch is None)
    window.set_player_expanded(False)
    QTest.qWait(200)
    Path(".test-artifacts").mkdir(exist_ok=True)
    window.grab().save(".test-artifacts/vocals.png")
    print(f"VOCAL_SMOKE_OK duration={window.duration} peaks={len(window.timeline.peaks)} position={window.player.position()}")
finally:
    window.close()
