"""Responsive YouTube importer using an isolated helper process."""
import json
from pathlib import Path
import sys

from PySide6.QtCore import QProcess, Signal, Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QVBoxLayout

from youtube_audio import normalize_youtube_url
from runtime_paths import worker_command
from singmark.jobs import deadline


class YouTubeDialog(QDialog):
    audio_ready = Signal(str,str,str)

    def __init__(self,parent,cache_dir,initial_url=""):
        super().__init__(parent)
        self.setWindowTitle("유튜브에서 노래 불러오기")
        self.setMinimumWidth(570)
        self.cache_dir = Path(cache_dir)
        self.process = None
        self.pending_result = None
        self.pending_error = ""
        self.buffer = b""
        self.cancelled = False
        self.request_url = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(25,25,25,25)
        layout.setSpacing(16)
        title = QLabel("유튜브 링크로 연습하기")
        title.setObjectName("Brand")
        layout.addWidget(title)
        description = QLabel("링크의 오디오를 이 컴퓨터에 저장한 뒤 연습합니다.\n불러온 노래도 파일과 똑같이 구간 반복과 보컬 마킹을 사용할 수 있어요.")
        description.setObjectName("Muted")
        description.setWordWrap(True)
        layout.addWidget(description)
        rights = QLabel("이용 권한과 YouTube 약관상 허용 여부를 확인한 음원만 불러오세요.\n저장한 음원·보컬·MR의 공개 공유에는 별도 권한이 필요할 수 있습니다.")
        rights.setObjectName("Muted")
        rights.setWordWrap(True)
        layout.addWidget(rights)
        self.url_edit = QLineEdit(initial_url)
        self.url_edit.setPlaceholderText("https://www.youtube.com/watch?v=… 또는 https://youtu.be/…")
        self.url_edit.setAccessibleName("유튜브 링크")
        self.url_edit.returnPressed.connect(self.start_download)
        layout.addWidget(self.url_edit)
        self.progress = QProgressBar()
        self.progress.setRange(0,100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.status = QLabel("동영상 하나의 링크를 넣어주세요. 기존 가사와 마킹은 유지됩니다.")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        actions.addStretch()
        self.cancel_button = QPushButton("닫기")
        self.cancel_button.clicked.connect(self.reject)
        self.start_button = QPushButton("불러오기")
        self.start_button.setObjectName("Primary")
        self.start_button.clicked.connect(self.start_download)
        actions.addWidget(self.cancel_button)
        actions.addWidget(self.start_button)
        layout.addLayout(actions)

    def start_download(self):
        if self.process is not None:
            return
        try:
            self.request_url,_ = normalize_youtube_url(self.url_edit.text())
        except ValueError as error:
            self.status.setText(str(error))
            return
        self.cancelled = False
        self.pending_result = None
        self.pending_error = ""
        self.buffer = b""
        self.url_edit.setEnabled(False)
        self.start_button.setEnabled(False)
        self.cancel_button.setText("취소")
        self.progress.setRange(0,0)
        self.status.setText("유튜브 연결 중…")
        process = QProcess(self)
        self.process = process
        def expired():
            if self.process is process and not self.cancelled:
                self.pending_error = "불러오기 시간 초과 · 네트워크를 확인하고 다시 시도하세요."
                process.kill()
        deadline(process,300000,expired)
        process.readyReadStandardOutput.connect(self.read_output)
        process.readyReadStandardError.connect(lambda: process.readAllStandardError())
        process.finished.connect(self.download_finished)
        process.errorOccurred.connect(self.process_error)
        process.started.connect(lambda: process.kill() if self.cancelled else None)
        executable,arguments = worker_command("youtube_audio")
        process.start(executable,arguments+["--url",self.request_url,"--cache-dir",str(self.cache_dir.resolve())])

    def read_output(self):
        if self.process is None:
            return
        self.buffer += bytes(self.process.readAllStandardOutput())
        while b"\n" in self.buffer:
            line,self.buffer = self.buffer.split(b"\n",1)
            try:
                self.handle_event(json.loads(line.decode("utf-8")))
            except (ValueError,TypeError,KeyError):
                self.pending_error = "다운로드 응답을 읽지 못했습니다. 다시 시도하세요."

    def handle_event(self,event):
        if not isinstance(event,dict) or self.cancelled:
            return
        kind = event.get("type")
        if kind == "progress":
            percent = event.get("percent")
            if isinstance(percent,(int,float)):
                self.progress.setRange(0,100)
                self.progress.setValue(int(percent))
            amount = event.get("downloaded",0)/1024/1024
            self.status.setText(f"오디오를 내려받는 중… {amount:.1f} MB")
        elif kind == "status":
            self.status.setText(str(event.get("message","")))
        elif kind == "error":
            self.pending_error = str(event.get("message","불러오기에 실패했습니다."))
        elif kind == "complete":
            path = Path(event["path"]).resolve()
            if not path.is_relative_to(self.cache_dir.resolve()) or not path.is_file() or event.get("url") != self.request_url:
                self.pending_error = "불러온 오디오 파일을 확인하지 못했습니다."
                return
            self.pending_result = event

    def download_finished(self,exit_code,exit_status):
        self.read_output()
        process,self.process = self.process,None
        if process:
            process.deleteLater()
        self.start_button.setEnabled(True)
        self.url_edit.setEnabled(True)
        self.cancel_button.setEnabled(True)
        self.cancel_button.setText("닫기")
        self.progress.setRange(0,100)
        if self.cancelled:
            self.status.setText("불러오기를 취소했습니다.")
            super().reject()
        elif exit_code == 0 and self.pending_result and not self.pending_error:
            self.progress.setValue(100)
            data = self.pending_result
            self.audio_ready.emit(data["path"],str(data.get("title","")),data["url"])
            self.accept()
        else:
            self.progress.setValue(0)
            self.status.setText(self.pending_error or "유튜브를 불러오지 못했습니다. 링크와 인터넷 연결을 확인하세요.")

    def process_error(self,error):
        if error == QProcess.ProcessError.FailedToStart:
            self.pending_error = "다운로드 프로그램을 실행하지 못했습니다. Python 설치를 확인하세요."
            self.download_finished(-1,QProcess.ExitStatus.CrashExit)

    def reject(self):
        if self.process is not None:
            self.cancelled = True
            self.cancel_button.setEnabled(False)
            self.status.setText("다운로드 취소 중…")
            self.process.kill()
        else:
            super().reject()

    def closeEvent(self,event):
        if self.process is not None:
            event.ignore()
            self.reject()
        else:
            super().closeEvent(event)
