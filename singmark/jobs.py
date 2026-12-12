"""One deadline per worker, automatically disconnected when the process exits."""

from collections.abc import Callable

from PySide6.QtCore import QProcess, QTimer


def deadline(process: QProcess, ms: int, expire: Callable[[], None]) -> QTimer:
    timer = QTimer(process)
    timer.setSingleShot(True)
    timer.timeout.connect(expire)
    process.finished.connect(lambda *_: timer.stop())
    timer.start(ms)
    return timer
