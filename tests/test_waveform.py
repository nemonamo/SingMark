import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import struct
import tempfile
import time
import unittest
import wave
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from waveform import PeakEnvelope, WaveformLoader

APP = QApplication.instance() or QApplication([])


class WaveformTests(unittest.TestCase):
    def test_chunk_boundaries_silence_and_opposite_stereo_channels(self):
        pcm = struct.pack("<"+"h"*322,*([0]*160+[16384,-16384]*80+[8192,-8192]))
        envelope = PeakEnvelope()
        for i in range(0,len(pcm),13):
            envelope.feed(pcm[i:i+13])
        envelope.feed(b"",final=True)
        self.assertEqual(envelope.peaks,[0,0.5,0.25])

    def test_real_decode_and_replacement_discard_old_result(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder)/"first.wav",Path(folder)/"second.wav"]
            for path,level in zip(paths,(16000,4000)):
                with wave.open(str(path),"wb") as out:
                    out.setparams((2,2,8000,0,"NONE","not compressed"))
                    out.writeframes(struct.pack("<hh",level,-level)*8000)
            loader = WaveformLoader()
            results = []
            loader.ready.connect(lambda data:results.append(data) if data else None)
            try:
                loader.load(paths[0])
                loader.load(paths[1])
                deadline = time.monotonic()+5
                while not results and time.monotonic()<deadline:
                    QTest.qWait(20)
                self.assertEqual(len(results),1)
                self.assertEqual(len(results[0]),100)
                self.assertAlmostEqual(max(results[0]),4000/32768,places=3)
            finally:
                loader.cancel()
