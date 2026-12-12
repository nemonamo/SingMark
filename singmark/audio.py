"""Transport state and source-switch deadlines independent of widget layout."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from practice import end_fade_gain


@dataclass(frozen=True)
class Resume:
    ms: int
    playing: bool


class TransportEngine(QObject):
    timed_out = Signal()

    def __init__(self, parent: QObject):
        super().__init__(parent)
        self.player = QMediaPlayer(self)
        self.output = QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.TimerType.PreciseTimer)
        self.clock.setInterval(16)
        self.limit = QTimer(self)
        self.limit.setSingleShot(True)
        self.limit.timeout.connect(self.timed_out)
        self.pending: Resume | None = None
        self._scheduled = False
        self._loading = False
        self._seeking = False

    @property
    def playing(self) -> bool:
        return self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def clear(self) -> None:
        self.limit.stop()
        self.pending = None
        self._loading = self._scheduled = False

    def change(self, path: Path, keep_position: bool) -> None:
        state = self.pending or Resume(self.player.position(), self.playing)
        self.clear()
        self.pending = state if keep_position else None
        self.player.pause()
        url = QUrl.fromLocalFile(str(path.resolve()))
        if url == self.player.source():
            self.player.setSource(QUrl())
        self.limit.start(20000)
        self.player.setSource(url)

    def status(self, value: QMediaPlayer.MediaStatus, resume: Callable[[Resume], None]) -> None:
        states = QMediaPlayer.MediaStatus
        if value == states.LoadingMedia:
            self._loading = True
        if value in (states.LoadedMedia, states.BufferedMedia):
            self.limit.stop()
            state = self.pending
            if state and self._loading and not self._scheduled:
                self._scheduled = True
                QTimer.singleShot(0, self, lambda: resume(state))

    def resume(self, state: Resume) -> bool:
        if self.pending is not state:
            return False
        self.clear()
        self.player.setPosition(min(state.ms, self.player.duration()))
        if state.playing:
            self.player.play()
        return True

    def gain(self, level: int, start: int, end: int) -> None:
        scale = (
            end_fade_gain(self.player.position(), end, self.player.playbackRate(), start)
            if self.playing
            else 1.0
        )
        value = scale * min(100, max(level, 0)) / 100
        if abs(self.output.volume() - value) > 0.0001:
            self.output.setVolume(value)

    def repeat(self, start: int, end: int, force: bool = False) -> bool:
        if self._seeking or end <= start or not force and self.player.position() < end - 5:
            return False
        self._seeking = True
        try:
            self.output.setVolume(0)
            self.player.setPosition(start)
            if force:
                self.player.play()
            return True
        finally:
            self._seeking = False
