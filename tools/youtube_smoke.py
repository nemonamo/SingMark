"""Opt-in live YouTube import / Qt playback smoke. Uses only test artifacts."""
import json
import os
from pathlib import Path
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from app import PracticeWindow, STYLE
from practice import Project, Segment
from youtube_dialog import YouTubeDialog

app = QApplication([])
for name in ("malgun.ttf","malgunbd.ttf","seguisym.ttf"):
    QFontDatabase.addApplicationFont(str(Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"/name))
app.setFont(QFont("Malgun Gothic",10))
app.setStyle("Fusion")
app.setStyleSheet(STYLE)
artifacts = ROOT/".test-artifacts"
artifacts.mkdir(exist_ok=True)
window = PracticeWindow(artifacts/"youtube-smoke-session.json",restore=False,auto_separate=False)
window.output.setMuted(True)
window.show()
url = "https://www.youtube.com/watch?v=YE7VzlLtp-4"
dialog = YouTubeDialog(window,artifacts/"youtube-ui",url)
dialog.audio_ready.connect(lambda path,title,source:window.load_audio(Path(path),title,source))


def wait_for(predicate,timeout=30):
    until = time.monotonic()+timeout
    while time.monotonic()<until:
        app.processEvents()
        if predicate(): return
        QTest.qWait(20)
    raise AssertionError("Timed out: "+dialog.status.text())


try:
    dialog.show()
    app.processEvents()
    dialog.grab().save(str(artifacts/"youtube-dialog.png"))
    dialog.start_download()
    wait_for(lambda:dialog.process is None,90)
    assert dialog.pending_result,dialog.status.text()
    wait_for(lambda:window.duration>0)
    duration = window.duration
    segment = Segment("유튜브 구간 재생 검증",1000,1800,"Playback test","플레이백 테스트","재생 확인")
    window.project.segments.append(segment)
    window.select_segment(segment.id)
    window.speed_combo.setCurrentIndex(2)
    window.loop_button.setChecked(True)
    window.play()
    wait_for(lambda:window.loop_count>=2,10)
    loops = window.loop_count
    window.loop_button.setChecked(False)
    wait_for(lambda:window.player.position()>2100,5)
    assert window.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState
    window.player.pause()
    window.save_session()
    saved = Project.load(window.autosave_path)
    assert saved.source_url==url and saved.audio_title=="Big Buck Bunny"
    app.processEvents()
    window.grab().save(str(artifacts/"youtube-loaded.png"))
    cached = YouTubeDialog(window,artifacts/"youtube-ui",url)
    cached.start_download()
    wait_for(lambda:cached.process is None,10)
    assert cached.pending_result and cached.pending_result["cached"]
    result = {"title":saved.audio_title,"duration_ms":duration,"loops":loops,"speed":window.player.playbackRate(),
              "continuous_position_ms":window.player.position(),"source_saved":True,"cache_reused":True}
    (artifacts/"youtube-smoke-result.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False))
finally:
    if dialog.process is not None:
        dialog.reject()
        wait_for(lambda:dialog.process is None,5)
    dialog.close()
    window.close()
