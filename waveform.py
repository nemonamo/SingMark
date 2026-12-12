"""Asynchronous, streaming stereo peak analysis; never changes playback audio."""
from array import array
from pathlib import Path
import shutil
import sys

from PySide6.QtCore import QObject, QProcess, Signal
from singmark.jobs import deadline


class PeakEnvelope:
    def __init__(self):
        self.pending = b""
        self.peaks = []

    def feed(self, data, final=False):
        data = self.pending + data
        size = len(data)//320*320  # 10 ms, 8 kHz, stereo, signed 16 bit
        if final:
            size = len(data)//2*2
        samples = array("h")
        samples.frombytes(data[:size])
        if sys.byteorder != "little":
            samples.byteswap()
        for offset in range(0,len(samples),160):
            self.peaks.append(max(map(abs,samples[offset:offset+160]))/32768)
        self.pending = data[size:]


class WaveformLoader(QObject):
    ready = Signal(list)
    status = Signal(str)

    def __init__(self,parent=None):
        super().__init__(parent)
        self.process = None

    def cancel(self):
        process,self.process = self.process,None
        if process:
            process.kill()
            process.waitForFinished(2000)
            process.deleteLater()

    def load(self,path):
        self.cancel()
        self.ready.emit([])
        executable = shutil.which("ffmpeg")
        if not executable and Path("C:/ffmpeg/bin/ffmpeg.exe").is_file():
            executable = "C:/ffmpeg/bin/ffmpeg.exe"
        if not executable:
            self.status.emit("파형 표시에는 FFmpeg가 필요해요")
            return
        self.status.emit("파형 분석 중…")
        process = QProcess(self)
        self.process = process
        envelope = PeakEnvelope()

        def read():
            if self.process is process:
                envelope.feed(bytes(process.readAllStandardOutput()))
            process.readAllStandardError()

        def finish(code,status):
            if self.process is not process:
                return
            read()
            envelope.feed(b"",final=True)
            self.process = None
            if code == 0 and envelope.peaks:
                self.ready.emit(envelope.peaks)
                self.status.emit("")
            else:
                self.status.emit("파형을 읽지 못했어요 · 재생은 계속 가능해요")
            process.deleteLater()

        def error(value):
            if self.process is process and value == QProcess.ProcessError.FailedToStart:
                self.process = None
                self.status.emit("파형 분석기를 실행하지 못했어요")
                process.deleteLater()

        def expired():
            if self.process is process:
                self.cancel()
                self.status.emit("파형 분석 시간 초과 · 파일을 다시 선택하세요")
        deadline(process,120000,expired)
        process.readyReadStandardOutput.connect(read)
        process.readyReadStandardError.connect(lambda:process.readAllStandardError())
        process.finished.connect(finish)
        process.errorOccurred.connect(error)
        process.start(executable,["-v","error","-nostdin","-i",str(path),"-vn","-ac","2","-ar","8000","-f","s16le","pipe:1"])
