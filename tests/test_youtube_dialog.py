import json
import os
from pathlib import Path
import tempfile
import time
import unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import QProcess
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from youtube_dialog import YouTubeDialog

APP = QApplication.instance() or QApplication([])
VIDEO_ID = "YE7VzlLtp-4"
URL = f"https://www.youtube.com/watch?v={VIDEO_ID}"


def wait_for(predicate,seconds=5):
    until = time.monotonic()+seconds
    while time.monotonic()<until:
        APP.processEvents()
        if predicate(): return True
        QTest.qWait(20)
    return False


class DialogTests(unittest.TestCase):
    def test_real_helper_process_uses_existing_cache_and_emits_source(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/VIDEO_ID/"best-audio-v2"
            target.mkdir(parents=True)
            (target/"song.m4a").write_bytes(b"cached test audio")
            (target/"audio.json").write_text(json.dumps(dict(url=URL,title="테스트",filename="song.m4a",size=17)),encoding="utf-8")
            dialog = YouTubeDialog(None,Path(folder),URL)
            result = []
            dialog.audio_ready.connect(lambda *args:result.append(args))
            dialog.start_download()
            self.assertTrue(wait_for(lambda:dialog.process is None),dialog.status.text())
            self.assertEqual(len(result),1,dialog.status.text())
            self.assertEqual(result[0][1:],("테스트",URL))
            dialog.deleteLater()

    def test_invalid_link_does_not_start_process(self):
        dialog = YouTubeDialog(None,Path("unused"),"https://example.com")
        dialog.start_download()
        self.assertIsNone(dialog.process)
        self.assertTrue(dialog.start_button.isEnabled())
        self.assertIn("youtube.com",dialog.status.text())
        dialog.deleteLater()

    def test_immediate_cancel_cleans_up_helper_without_loading_audio(self):
        with tempfile.TemporaryDirectory() as folder:
            dialog = YouTubeDialog(None,Path(folder),URL)
            result = []
            dialog.audio_ready.connect(lambda *args:result.append(args))
            dialog.start_download()
            dialog.reject()
            self.assertTrue(wait_for(lambda:dialog.process is None))
            self.assertFalse(result)
            dialog.deleteLater()

    def test_worker_failure_preserves_retry_controls(self):
        dialog = YouTubeDialog(None,Path("unused"),URL)
        dialog.handle_event({"type":"error","message":"접근할 수 없습니다."})
        dialog.download_finished(1,QProcess.ExitStatus.NormalExit)
        self.assertTrue(dialog.start_button.isEnabled())
        self.assertTrue(dialog.url_edit.isEnabled())
        self.assertIn("접근",dialog.status.text())
        dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
