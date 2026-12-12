"""Cancellable isolated vocal analysis; stale jobs never update the current song."""
import json
from pathlib import Path
import sys
from PySide6.QtCore import QObject, QProcess, Signal
from vocal_separation import cached_vocals, cached_mr
from runtime_paths import worker_command
from singmark.jobs import deadline


class VocalLoader(QObject):
    ready = Signal(str)
    status = Signal(str)
    busy = Signal(bool)

    def __init__(self,root,parent=None):
        super().__init__(parent)
        self.root = Path(root)
        self.process = None

    def cancel(self):
        process,self.process = self.process,None
        if process:
            process.kill()
            process.waitForFinished(3000)
            process.deleteLater()
            self.status.emit("보컬 분석 취소됨 · 원곡 파형 표시")
        self.busy.emit(False)

    def load(self,source):
        self.cancel()
        try:
            cached = cached_vocals(source,self.root) if Path(source).stat().st_size <= 8*1024*1024 else None
        except OSError as error:
            self.status.emit(f"음원을 읽지 못했어요: {error}")
            return
        if cached and cached_mr(cached):
            self.status.emit("보컬·MR 분리 완료 · 저장된 분석")
            self.ready.emit(str(cached.resolve()))
            return
        process = QProcess(self)
        self.process = process
        buffer = b""
        result = None
        failure = ""

        def read():
            nonlocal buffer,result,failure
            if self.process is not process:
                return
            buffer += bytes(process.readAllStandardOutput())
            while b"\n" in buffer:
                line,buffer = buffer.split(b"\n",1)
                try:
                    event = json.loads(line)
                    kind = event.get("type")
                    if kind == "status":
                        self.status.emit(event["message"])
                    elif kind == "progress":
                        self.status.emit(f"보컬 분리 중… {event['percent']}%")
                    elif kind == "complete":
                        result = Path(event["path"]).resolve()
                    elif kind == "error":
                        failure = event["message"]
                except (ValueError,KeyError,TypeError,AttributeError):
                    failure = "보컬 분석 응답을 읽지 못했어요."

        def finish(code,state):
            if self.process is not process:
                return
            read()
            self.process = None
            self.busy.emit(False)
            if code == 0 and not failure and result and result.is_relative_to(self.root.resolve()) and result.is_file() and cached_mr(result):
                self.status.emit("보컬·MR 분리 완료 · 원곡 / 보컬 / MR 선택 가능")
                self.ready.emit(str(result))
            else:
                self.status.emit(failure or "보컬 분석 실패 · 다시 분석을 눌러주세요")
            process.deleteLater()

        def error(value):
            if value == QProcess.ProcessError.FailedToStart:
                finish(-1,QProcess.ExitStatus.CrashExit)

        def expired():
            if self.process is process:
                self.cancel()
                self.status.emit("분리 시간 초과 · 보컬 분석을 눌러 다시 시도하세요")
        deadline(process,1800000,expired)
        process.readyReadStandardOutput.connect(read)
        process.readyReadStandardError.connect(lambda:process.readAllStandardError())
        process.finished.connect(finish)
        process.errorOccurred.connect(error)
        executable,arguments = worker_command("vocal_separation")
        self.busy.emit(True)
        self.status.emit("보컬 분석 시작 중… · 원곡 재생은 계속 가능해요")
        process.start(executable,arguments+["--source",str(source),"--cache-dir",str(self.root.resolve())])
