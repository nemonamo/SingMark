"""Regression tests for desktop layout, deadlines, persistence and cue lookup."""

import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, QProcess, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app import PracticeWindow
from practice import Project, Segment, import_lyrics
from singmark.design import DARK, LIGHT
from singmark.jobs import deadline
from singmark.session import CueIndex
from singmark.storage import read_sheet, write_sheet


def luminance(color: str) -> float:
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return sum(
        weight * (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
        for c, weight in zip(channels, (0.2126, 0.7152, 0.0722))
    )


class StudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_invalid_rows(self):
        with self.assertRaises(ValueError):
            import_lyrics("a" * 50001 + "|b|c", 0, 1000)
        row = {
            "start": 0,
            "end": 1000,
            "original": "hello",
            "marks": [{"line": "original", "kind": [], "start": 0, "end": 1}],
        }
        with self.assertRaises(ValueError):
            Project.from_dict({"version": 1, "segments": [row]})
        with self.assertRaises(ValueError):
            Project.from_dict({"version": 1, "segments": [], "audio_path": "a\x00b"})

    def test_palette(self):
        for theme in (LIGHT, DARK):
            pairs = [
                (fg, bg)
                for fg in (theme.ink, theme.muted)
                for bg in (theme.base, theme.surface, theme.selected, theme.inset)
            ]
            for fg, bg in pairs + [(theme.accent, theme.on_accent)]:
                low, high = sorted(map(luminance, (fg, bg)))
                self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5, (fg, bg))

    def test_navigation(self):
        a, b = Segment("A", 500, 1500), Segment("B", 2000, 3000)
        index = CueIndex([a, b])
        self.assertEqual([index.at(t) for t in (0, 1500, 1999, 2000, 3500)], [a, a, a, b, b])
        self.assertIsNone(CueIndex([]).at(0))
        self.assertIs(CueIndex([b, a]).at(600), a)
        a.end = 2400
        self.assertIs(CueIndex([a, b]).at(2100), a)

    def test_format_and_recovery(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "practice.json"
            path.write_bytes(b"\xef\xbb\xbf{}")
            self.assertEqual(read_sheet(path), {})
            with patch.object(Path, "replace", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    write_sheet(path, {"version": 1})
            self.assertEqual(read_sheet(path), {})
            self.assertEqual(list(path.parent.iterdir()), [path])
            for invalid in (b"[]", b"{", b"\xff"):
                path.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    read_sheet(path)

    def test_deadline(self):
        process = QProcess()
        process.start(sys.executable, ["-c", "import time; time.sleep(5)"])
        self.assertTrue(process.waitForStarted(3000))
        timer = deadline(process, 25, process.kill)
        QTest.qWait(120)
        self.assertFalse(timer.isActive())
        self.assertTrue(
            process.state() == QProcess.ProcessState.NotRunning or process.waitForFinished(1000)
        )

    def studio(self):
        w = PracticeWindow(None, restore=False, auto_separate=False)
        self.addCleanup(w.close)
        w.project.segments = [Segment("A", 0, 10000, pronunciation="하늘"), Segment("B", 10000, 20000)]
        w.select_segment(w.project.segments[0].id)
        w.workspace.audio_visible(True)
        w.duration = w.timeline.duration = 60000
        w.show()
        for _ in range(4):
            self.app.processEvents()
        return w

    def test_waveform_trim_one_undo(self):
        w = self.studio()
        t = w.timeline
        left = Qt.MouseButton.LeftButton
        QTest.mousePress(t, left, pos=QPoint(t._x(10000), 25))
        QTest.mouseMove(t, QPoint(t._x(40000), 25))
        self.assertEqual(w.range_end, 10000)
        QTest.mouseRelease(t, left, pos=QPoint(t._x(40000), 25))
        self.assertLess(abs(w.range_end - 40000), 50)
        self.assertEqual(w.project.segments[1].start, w.range_end)
        self.assertEqual(len(w.time_undo), 1)
        w.undo_time_or_notes()
        self.assertEqual(w.project.segments[1].start, 10000)
        QTest.mousePress(t, left, pos=QPoint(t._x(10000), 25))
        QTest.mouseMove(t, QPoint(t._x(30000), 25))
        QTest.keyClick(t, Qt.Key.Key_Escape)
        QTest.mouseRelease(t, left, pos=QPoint(t._x(30000), 25))
        self.assertEqual(w.range_end, 10000)

    def test_focus_and_track_controls(self):
        w = self.studio()
        w.free_button.click()
        w.workspace.focus.click()
        self.assertFalse(w.workspace.library.isVisible())
        self.assertFalse(w.free_panel.isVisible())
        self.assertTrue(w.timeline.isVisible())
        self.assertTrue(w.lyric_stage_scroll.isVisible())
        w.workspace.focus.click()
        self.assertTrue(w.workspace.library.isVisible())
        self.assertTrue(w.free_panel.isVisible())
        mixer = w.workspace.dock
        self.assertFalse(mixer.channels[1].isEnabled())
        w.listen_choice.setEnabled(True)
        mixer.sync_tracks(w)
        for i in (1, 2, 0):
            mixer.channels[i].click()
            self.assertEqual(w.listen_choice.currentIndex(), i)
            self.assertEqual([b.isChecked() for b in mixer.channels], [k == i for k in range(3)])

    def test_small_window_with_audio_and_lyrics(self):
        w = self.studio()
        w.project.segments[0].original = "Sky"
        w.project.segments[0].meaning = "하늘"
        w.render_lyrics()
        for size in ((780, 620), (1010, 720), (1366, 768)):
            w.resize(*size)
            for _ in range(5):
                self.app.processEvents()
            self.assertEqual(w.practice_scroll.horizontalScrollBar().maximum(), 0)
            self.assertEqual(w.practice_scroll.verticalScrollBar().maximum(), 0)
            self.assertEqual(w.lyric_stage_scroll.verticalScrollBar().maximum(), 0)
            self.assertTrue(w.workspace.dock.whole.isVisible())

    def test_responsive(self):
        window = PracticeWindow(None, restore=False, auto_separate=False)
        self.addCleanup(window.close)
        window.resize(780, 620)
        window.show()
        self.app.processEvents()
        desk, rail = window.practice_scroll, window.workspace.library
        self.assertTrue(desk.isVisible())
        self.assertFalse(rail.isVisible())
        window.workspace.show_list.click()
        self.assertTrue(rail.isVisible())
        self.assertFalse(desk.isVisible())
        window.resize(1300, 900)
        self.app.processEvents()
        self.assertTrue(desk.isVisible() and rail.isVisible())
        self.assertTrue(window.workspace.dock.isVisible())
