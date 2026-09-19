import json
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
import tempfile
import unittest
import wave
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from vocal_separation import VERSION, cache_folder, cached_vocals, cached_mr, separate
from vocal_loader import VocalLoader

APP = QApplication.instance() or QApplication([])


class VocalTests(unittest.TestCase):
    def test_complete_cache_only_content_change_invalidates_and_offline_reuse(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/"source.wav"
            source.write_bytes(b"first content")
            folder = cache_folder(source,root/"cache")
            folder.mkdir(parents=True)
            path = folder/"vocals.wav"
            with wave.open(str(path),"wb") as out:
                out.setparams((1,2,8000,0,"NONE","not compressed"))
                out.writeframes(b"\0\0"*8000)
            self.assertIsNone(cached_vocals(source,root/"cache"))
            (folder/"instrumental.wav").write_bytes(path.read_bytes())
            (folder/"complete.json").write_text(json.dumps(dict(version=VERSION,size=path.stat().st_size,mr_size=path.stat().st_size)),encoding="utf-8")
            self.assertEqual(cached_mr(path),folder/"instrumental.wav")
            self.assertEqual(separate(source,root/"cache",lambda event:None),path)
            loader = VocalLoader(root/"cache")
            results = []
            loader.ready.connect(results.append)
            loader.load(source)
            self.assertIsNone(loader.process)
            self.assertEqual(results,[str(path.resolve())])
            (folder/"instrumental.wav").write_bytes(b"broken")
            self.assertIsNone(cached_mr(path))
            source.write_bytes(b"other content")
            self.assertIsNone(cached_vocals(source,root/"cache"))
            self.assertNotEqual(cache_folder(source,root/"cache"),folder)

    def test_cancel_worker_cannot_deliver_stale_result(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)/"source.wav"
            source.write_bytes(b"not cached")
            loader = VocalLoader(Path(temp)/"cache")
            results = []
            loader.ready.connect(results.append)
            loader.load(source)
            loader.cancel()
            QTest.qWait(100)
            self.assertIsNone(loader.process)
            self.assertEqual(results,[])
