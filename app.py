"""SingMark: PySide6 singing practice with local files and YouTube import."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, QSignalBlocker, Qt, QTimer, QUrl
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QTextEdit,
    QWidget,
)

from practice import (
    MARK_KINDS,
    Project,
    Segment,
    VocalMark,
    format_time,
    parse_time,
    rebase_marks,
    utf16_slice,
    validate_range,
)
from runtime_paths import APP_ROOT, ASSET_ROOT, DATA_ROOT, prepare_runtime
from singmark import design
from singmark.audio import Resume, TransportEngine
from singmark.controls import Timeline as Timeline
from singmark.controls import action as button
from singmark.controls import caption as label
from singmark.controls import horizontal as row
from singmark.dialogs import BulkDialog, SegmentDialog
from singmark.presenter import Presenter
from singmark.session import Bounds, History, Snapshot
from singmark.workspace import Workspace
from vocal_loader import VocalLoader
from vocal_separation import cached_mr
from waveform import WaveformLoader
from youtube_dialog import YouTubeDialog

ROOT = APP_ROOT
AUTOSAVE = DATA_ROOT / "last-session.json"
AUDIO_FILTER = (
    "오디오 파일 (*.mp3 *.wav *.m4a *.flac *.ogg *.aac *.wma *.opus *.mp4 *.webm);;모든 파일 (*)"
)
STYLE = design.css(False)


__all__ = ["PracticeWindow", "SegmentDialog", "BulkDialog", "Timeline", "label", "button", "row", "main"]


class PracticeWindow(QMainWindow):
    def __init__(self, autosave: Path | None = AUTOSAVE, restore=True, auto_separate=True):
        super().__init__()
        self.setWindowTitle("SingMark (싱마크)")
        self.setWindowIcon(QIcon(str(ASSET_ROOT / "assets" / "singmark.ico")))
        self.resize(1320, 960)
        self.setMinimumSize(780, 620)
        self.setAcceptDrops(True)
        self.autosave_path = autosave
        self.ui_settings = (
            QSettings(str(autosave.parent / "ui-settings.ini"), QSettings.Format.IniFormat)
            if autosave
            else None
        )
        self.dark = self.ui_settings.value("dark", False, type=bool) if self.ui_settings else False
        try:
            self.initial_volume = (
                max(0, min(100, int(self.ui_settings.value("volume", 10)))) if self.ui_settings else 10
            )
        except (TypeError, ValueError):
            self.initial_volume = 10
        self.project = Project()
        self.history = History()
        self.time_undo, self.time_redo = self.history.undo, self.history.redo
        self.presenter = Presenter(self)
        self.project_path = None
        self.duration = self.range_start = self.range_end = 0
        self.loop_count = 0

        self._display_id = None
        self._follow_playback = False
        self.main_edit_id = None
        self.main_active_line = "pronunciation"
        self.auto_separate = auto_separate
        self.vocal_path = ""
        self.mr_path = ""
        self._preserve_duration = False
        self.transport = TransportEngine(self)
        self.transport.timed_out.connect(self.audio_timeout)
        self.player, self.output = self.transport.player, self.transport.output
        self.output.setVolume(self.initial_volume / 100)
        self.build_ui()
        self.waveform = WaveformLoader(self)
        self.waveform.ready.connect(self.waveform_ready)
        self.waveform.status.connect(self.waveform_status_changed)
        self.vocal_loader = VocalLoader(DATA_ROOT / "vocals", self)
        self.vocal_loader.ready.connect(self.vocals_ready)
        self.vocal_loader.status.connect(self.vocal_status.setText)
        self.vocal_loader.busy.connect(self.vocal_busy_changed)
        self.player.durationChanged.connect(self.duration_changed)
        self.player.positionChanged.connect(self.position_changed)
        self.player.playbackStateChanged.connect(self.playback_changed)
        self.player.mediaStatusChanged.connect(self.media_status_changed)
        self.player.errorOccurred.connect(self.media_error)
        self.loop_timer = self.transport.clock
        self.loop_timer.timeout.connect(self.enforce_range)
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(350)
        self.save_timer.timeout.connect(self.save_session)
        self.space_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self.space_shortcut.activated.connect(self.space_pressed)
        self.open_shortcut = QShortcut(QKeySequence.StandardKey.Open, self)
        self.open_shortcut.activated.connect(self.open_audio)
        self.save_shortcut = QShortcut(QKeySequence.StandardKey.Save, self)
        self.save_shortcut.activated.connect(self.save_project)
        self.undo_shortcut = QShortcut(QKeySequence.StandardKey.Undo, self)
        self.undo_shortcut.activated.connect(lambda: self.undo_time_or_notes(False))
        self.redo_shortcut = QShortcut(QKeySequence("Ctrl+Y"), self)
        self.redo_shortcut.activated.connect(lambda: self.undo_time_or_notes(True))
        self.start_edit.installEventFilter(self)
        self.end_edit.installEventFilter(self)
        self.render_project()
        if restore and autosave and autosave.exists():
            try:
                restored_project = Project.load(autosave)
                saved_path = (
                    self.ui_settings.value("project_path", "", type=str) if self.ui_settings else ""
                )
                self.project_path = Path(saved_path) if saved_path else None
                self.apply_project(restored_project)
            except (OSError, ValueError, TypeError) as error:
                self.notify(f"지난 연습을 복원하지 못했습니다: {error}")
        self.apply_theme(self.dark)

    def apply_theme(self, dark: bool) -> None:
        self.dark = bool(dark)
        design.install(self.dark)
        with QSignalBlocker(self.theme_button):
            self.theme_button.setChecked(self.dark)
            self.theme_button.setToolTip("라이트 모드" if self.dark else "다크 모드")
            self.theme_button.setProperty("glyph", "sun" if self.dark else "moon")
        self.timeline.dark = self.dark
        self.timeline.update()
        self.workspace.theme(self.dark)
        for line in self.lyric_labels.values():
            line.set_theme(self.dark)
        self.render_lyrics()
        if self.ui_settings:
            self.ui_settings.setValue("dark", self.dark)
            self.ui_settings.sync()

    def build_ui(self) -> None:
        self.workspace = Workspace(self)
        self.setCentralWidget(self.workspace)

    def notify(self, text):
        self.statusBar().showMessage(text, 10000)

    def set_player_expanded(self, expanded):
        self.player_expanded = expanded
        self.player_details_button.setToolTip("노래 정보 접기" if expanded else "노래 정보 펼치기")
        for item in self.player_details:
            if isinstance(item, QWidget):
                item.setVisible(expanded)
            else:
                for index in range(item.count()):
                    widget = item.itemAt(index).widget()
                    if widget:
                        widget.setVisible(expanded)

    def changed(self):
        self.saved_label.setText("●  저장 중…")
        self.save_timer.start()

    def save_session(self):
        if self.autosave_path is None:
            return
        try:
            self.project.save(self.autosave_path)
            if self.ui_settings:
                self.ui_settings.setValue(
                    "project_path", str(self.project_path) if self.project_path else ""
                )
            self.saved_label.setText("●  이 컴퓨터에 자동 저장됨")
        except (OSError, ValueError) as error:
            self.saved_label.setText("자동 저장 실패 · 연습 저장을 사용하세요")
            self.notify(f"자동 저장 실패: {error}")

    def render_project(self):
        self.presenter.sync()

    def render_range(self):
        self.start_edit.setText(format_time(self.range_start))
        self.end_edit.setText(format_time(self.range_end))
        self.timeline.cancel_drag()
        self.timeline.start, self.timeline.end = self.range_start, self.range_end
        self.timeline.update()
        if self.range_end > self.range_start:
            self.range_label.setText(
                f"{(self.range_end - self.range_start) / 1000:.1f}초 선택 구간"
                + (" · 반복 / 0.3초 페이드" if self.project.loop else " · 반복 꺼짐 / 계속 재생")
            )
        else:
            self.range_label.setText("노래를 불러온 뒤 연습 구간을 지정하세요.")

    def active_lyric(self) -> Segment | None:
        return self.presenter.active()

    def render_lyrics(self) -> None:
        self.presenter.render()

    def follow_segment_in_list(self, segment: Segment) -> None:
        self.presenter.follow(segment)

    def free_notes_edited(self, identity, notes):
        segment = next((s for s in self.project.segments if s.id == identity), None)
        if segment:
            segment.free_notes = notes
            self.changed()

    def choose_note_tool(self, key):
        self.free_canvas.set_tool(key)
        for name, widget in self.free_tools.items():
            widget.setChecked(name == key)

    def set_note_options(self):
        self.free_canvas.color = self.note_colors.currentData()
        self.free_canvas.stroke_width = self.note_width.currentData()
        self.free_canvas.text_size = self.note_text_size.currentData()

    def set_main_editing(self, enabled):
        segment = self.active_lyric()
        if enabled and segment is None:
            enabled = False
        if enabled:
            self.player.pause()
        self.main_edit_id = segment.id if enabled else None
        self.main_edit_button.blockSignals(True)
        self.main_edit_button.setChecked(enabled)
        self.main_edit_button.setText("수정 완료" if enabled else "가사 수정")
        self.main_edit_button.blockSignals(False)
        self.render_lyrics()

    def main_lyric_edited(self, key, text):
        if self.main_edit_id is None:
            return
        segment = self.presenter.cues().get(self.main_edit_id)
        if segment is None:
            return
        if len(text) > 50000:
            self.lyric_labels[key].set_content(getattr(segment, key), segment.marks, segment.id)
            self.notify("한 줄에 50,000자까지 입력할 수 있습니다. 소절을 나눠 주세요.")
            return
        segment.marks = rebase_marks(segment.marks, key, getattr(segment, key), text)
        setattr(segment, key, text)
        self.presenter.edit_line(segment)
        self.changed()

    def refresh_main_mark_controls(self, segment):
        if not self.project.lines.get(self.main_active_line, False):
            self.main_active_line = next(
                (k for k, visible in self.project.lines.items() if visible), "pronunciation"
            )
        self.main_mark_tabs.setEnabled(segment is not None and any(self.project.lines.values()))
        self.main_mark_note.setEnabled(segment is not None)
        self.main_mark_list.clear()
        if segment:
            for index, mark in enumerate(segment.marks):
                name, symbol, _ = MARK_KINDS[mark.kind]
                excerpt = (
                    utf16_slice(getattr(segment, mark.line), mark.start, mark.end).replace("\n", " ")
                    or "커서 위치"
                )
                line_name = {"original": "원어", "pronunciation": "발음", "meaning": "뜻"}[mark.line]
                self.main_mark_list.addItem(f"{symbol} {name} · {line_name} · {excerpt}", index)
        self.main_mark_delete.setEnabled(bool(segment and segment.marks))
        self.main_mark_list.setEnabled(bool(segment and segment.marks))
        if not segment:
            self.main_mark_hint.setText("연습 구간을 선택하면 이 화면에서 바로 마킹할 수 있어요.")
        else:
            self.update_main_mark_hint()

    def update_main_mark_hint(self):
        widget = self.lyric_labels[self.main_active_line]
        start, end = widget.raw_selection()
        title = {"original": "원어", "pronunciation": "발음", "meaning": "한국어 뜻"}[
            self.main_active_line
        ]
        try:
            excerpt = utf16_slice(widget.raw_text, start, end).replace("\n", " ")[:50]
        except UnicodeDecodeError:
            excerpt = ""
        self.main_mark_hint.setText(
            f"{title} · “{excerpt}” 선택됨 → 기호 버튼을 누르세요."
            if excerpt
            else f"{title}  ·  가사를 클릭하거나 드래그한 뒤 기호를 선택하세요."
        )

    def main_lyric_location_changed(self, key):
        self.main_active_line = key
        self.player.pause()
        if hasattr(self, "main_mark_hint"):
            self.update_main_mark_hint()

    def add_main_mark(self, kind):
        segment = self.active_lyric()
        if not segment:
            self.notify("먼저 연습 구간을 선택하세요.")
            return
        line = self.main_active_line
        if not self.project.lines[line] or not getattr(segment, line):
            self.notify("표시할 가사가 없습니다. 구간에 가사를 입력한 뒤 선택하세요.")
            return
        start, end = self.lyric_labels[line].raw_selection()
        mark = VocalMark(line, start, end, kind, self.main_mark_note.text().strip())
        if any(
            (m.line, m.start, m.end, m.kind) == (mark.line, mark.start, mark.end, mark.kind)
            for m in segment.marks
        ):
            self.notify("같은 위치에 같은 표시가 이미 있습니다.")
            return
        if len(segment.marks) >= 2000:
            self.notify("한 구간에 최대 2,000개 표시까지 지원합니다.")
            return
        self.player.pause()
        segment.marks.append(mark)
        self.main_mark_note.clear()
        self.render_project()
        self.changed()
        self.notify(f"{MARK_KINDS[kind][0]} 표시를 추가했어요.")

    def remove_main_mark(self):
        segment = self.active_lyric()
        index = self.main_mark_list.currentData()
        if segment and isinstance(index, int) and 0 <= index < len(segment.marks):
            self.player.pause()
            segment.marks.pop(index)
            self.render_project()
            self.changed()
            self.notify("선택한 표시를 삭제했어요.")

    def segment_selected(self, current, previous):
        if current is not None:
            self.select_segment(current.data(Qt.ItemDataRole.UserRole))

    def select_segment(self, segment_id):
        if not self.timing_button.isChecked():
            self.player.pause()
        self.range_feedback.hide()
        if self.main_edit_id:
            self.set_main_editing(False)
        self._follow_playback = False
        self.project.selected_id = segment_id
        segment = self.project.selected()
        if not segment:
            return
        self.range_start, self.range_end = segment.start, segment.end
        self.loop_count = 0
        if self.duration and not self.timing_button.isChecked():
            self.player.setPosition(min(segment.start, self.duration))
        self.render_project()
        self.set_player_expanded(False)
        self.changed()

    def navigate_to_segment(self, segment_id):
        segment = next((s for s in self.project.segments if s.id == segment_id), None)
        if segment is None:
            return
        if self.timing_button.isChecked():
            self.select_segment(segment_id)
            return
        if self.duration and segment.start >= self.duration:
            self.notify("이 소절의 시작 시간이 노래 길이를 넘습니다. 시간을 수정하세요.")
            return
        self.project.loop = False
        self.select_segment(segment_id)
        self._follow_playback = True
        if self.duration:
            self.play()
        else:
            self.notify("소절을 선택했어요. 노래 파일을 불러오면 재생할 수 있어요.")

    def navigate_selected(self):
        if self.project.selected_id:
            self.navigate_to_segment(self.project.selected_id)
        else:
            self.play()

    def commit_range(self):
        try:
            # Do not round stored millisecond timestamps just because focus moved.
            start = (
                self.range_start
                if self.start_edit.text().strip() == format_time(self.range_start)
                else parse_time(self.start_edit.text())
            )
            end = (
                self.range_end
                if self.end_edit.text().strip() == format_time(self.range_end)
                else parse_time(self.end_edit.text())
            )
            if (start, end) == (self.range_start, self.range_end):
                return
            self.set_range(start, end)
            self.show_range_feedback(f"적용됨 · {format_time(start)} — {format_time(end)}")
        except ValueError as error:
            self.show_range_feedback(str(error), error=True)
            self.render_range()

    def show_range_feedback(self, message, error=False):
        self.range_feedback.setText(message)
        c = design.colors(self.dark)
        self.range_feedback.setStyleSheet(f"color:{c.danger if error else c.accent};")
        self.range_feedback.show()
        self.notify(message)

    def time_snapshot(self) -> Snapshot:
        return {cue.id: (cue.start, cue.end) for cue in self.project.segments}

    def remember_time_change(self, before: Snapshot, old_range: Bounds) -> None:
        self.history.record(self.project, before, old_range, (self.range_start, self.range_end))

    def undo_time_or_notes(self, redo: bool = False) -> None:
        if self.focusWidget() is self.free_canvas:
            (self.free_canvas.redo if redo else self.free_canvas.undo)()
            return
        try:
            restored = self.history.restore(self.project, redo)
        except ValueError as exc:
            self.show_range_feedback(str(exc), error=True)
            return
        if restored is not None:
            self.timing_button.setChecked(True)
            self.range_start, self.range_end = restored
            self.render_project()
            self.changed()
            self.show_range_feedback("시간 변경 다시 적용" if redo else "시간 변경 되돌림")

    def eventFilter(self, watched, event):
        if watched in (self.start_edit, self.end_edit) and not watched.isModified():
            if event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
                undo = event.matches(QKeySequence.StandardKey.Undo)
                redo = event.matches(QKeySequence.StandardKey.Redo)
                if undo or redo:
                    if event.type() == QEvent.Type.KeyPress:
                        self.undo_time_or_notes(redo)
                    event.accept()
                    return True
        return super().eventFilter(watched, event)

    def set_range(self, start, end):
        before, old_range = self.time_snapshot(), (self.range_start, self.range_end)
        selected = self.project.selected()
        if selected:
            self.project.set_segment_range(selected.id, start, end, self.duration)
        else:
            validate_range(start, end, self.duration)
        self.range_start, self.range_end = start, end
        self.remember_time_change(before, old_range)
        if self.duration and self.project.loop and not start <= self.player.position() < end:
            self.player.setPosition(start)
        self.loop_count = 0
        self.render_project()
        self.changed()

    def trim_waveform(self, start: int, end: int) -> None:
        try:
            self.set_range(start, end)
            self.notify(f"구간 변경   {format_time(start)} – {format_time(end)}     Ctrl+Z로 실행 취소")
        except ValueError as error:
            self.show_range_feedback(str(error), error=True)

    def mark_start(self):
        if not self.duration:
            self.show_range_feedback("먼저 노래를 불러오세요.", error=True)
            return
        try:
            position = self.player.position()
            self.set_range(position, max(self.range_end, position + 100))
            self.show_range_feedback(f"시작 적용됨 · {format_time(position)}")
        except ValueError as error:
            self.show_range_feedback(str(error), error=True)

    def mark_end(self):
        if not self.duration:
            self.show_range_feedback("먼저 노래를 불러오세요.", error=True)
            return
        try:
            position = self.player.position()
            selected = self.project.selected()
            index = self.project.segments.index(selected) if selected else -1
            following = (
                self.project.segments[index + 1]
                if index >= 0 and index + 1 < len(self.project.segments)
                else None
            )
            self.set_range(self.range_start, position)
            message = f"끝 적용됨 · {format_time(position)}"
            if following and following.start == position:
                message += f" · 다음 구간 시작도 {format_time(position)}"
            self.show_range_feedback(message)
        except ValueError as error:
            self.show_range_feedback(str(error), error=True)

    def full_song(self):
        self.timing_button.setChecked(False)
        self.player.pause()
        if self.main_edit_id:
            self.set_main_editing(False)
        self.project.loop = False
        self._follow_playback = True
        self.project.selected_id = None
        self.range_start, self.range_end = 0, self.duration
        self.loop_count = 0
        self.render_project()
        self.changed()
        self.notify("전체 구간으로 전환했어요. 재생 중 해당 시간의 가사가 표시됩니다.")

    def add_segment(self, use_range=False):
        if len(self.project.segments) >= 2000:
            self.notify("최대 2,000개 구간까지 지원합니다.")
            return
        self.player.pause()
        insertion = self.segment_list.insertion_index if not use_range else None
        index = (
            min(insertion, len(self.project.segments))
            if insertion is not None
            else len(self.project.segments)
        )
        start = (
            self.range_start if use_range else min(self.player.position(), max(0, self.duration - 100))
        )
        end = (
            self.range_end
            if use_range
            else (min(self.duration, start + 10000) if self.duration else start + 10000)
        )
        if insertion is not None:
            previous = self.project.segments[index - 1] if index else None
            following = self.project.segments[index] if index < len(self.project.segments) else None
            start = previous.end if previous else 0
            end = following.start if following else start + 10000
            if self.duration:
                start = min(start, max(0, self.duration - 100))
                end = min(end, self.duration)
            if end - start < 100:
                end = min(start + 1000, self.duration) if self.duration else start + 1000
        if end - start < 100:
            end = start + 10000
        dialog = SegmentDialog(self, Segment(f"구간 {index + 1}", start, end), self.duration)
        if insertion is not None:
            dialog.setWindowTitle(f"{index + 1}번째 위치에 구간 삽입")
            dialog.layout().insertWidget(
                0,
                label(
                    "기존 구간의 시간은 유지됩니다. 빈 시간이 없으면 시간이 겹치므로 시작·끝을 확인해 주세요.",
                    "Muted",
                    True,
                ),
            )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for old_index in range(index, len(self.project.segments)):
                existing = self.project.segments[old_index]
                if existing.title == f"구간 {old_index + 1}":
                    existing.title = f"구간 {old_index + 2}"
            self.project.segments.insert(index, dialog.result_segment)
            self.segment_list.set_insertion(None)
            self.select_segment(dialog.result_segment.id)

    def insertion_changed(self, index):
        self.add_segment_button.setText("+ 구간 추가" if index is None else f"+ {index + 1}번째에 삽입")
        self.insertion_hint.setText(
            "소절 사이를 클릭해 구간을 삽입하세요."
            if index is None
            else f"{index + 1}번째 삽입 위치 선택됨 · 구간 추가 클릭 · Esc로 취소"
        )

    def edit_segment(self):
        selected = self.project.selected()
        if not selected:
            return
        self.player.pause()
        dialog = SegmentDialog(
            self,
            selected,
            self.duration,
            lambda start, end: self.project.validate_segment_range(
                selected.id, start, end, self.duration
            ),
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            index = self.project.segments.index(selected)
            before, old_range = self.time_snapshot(), (self.range_start, self.range_end)
            self.project.set_segment_range(
                selected.id, dialog.result_segment.start, dialog.result_segment.end, self.duration
            )
            self.project.segments[index] = dialog.result_segment
            self.range_start, self.range_end = dialog.result_segment.start, dialog.result_segment.end
            self.remember_time_change(before, old_range)
            self.select_segment(dialog.result_segment.id)

    def delete_segment(self):
        selected = self.project.selected()
        if not selected:
            return
        answer = QMessageBox.question(
            self,
            "구간 삭제",
            f"“{selected.title}” 구간을 삭제할까요?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.segment_list.set_insertion(None)
        if self.main_edit_id:
            self.set_main_editing(False)
        index = self.project.segments.index(selected)
        self.project.segments.remove(selected)
        if self.project.segments:
            self.select_segment(self.project.segments[min(index, len(self.project.segments) - 1)].id)
        else:
            self.full_song()

    def bulk_import(self):
        self.player.pause()
        start = self.project.segments[-1].end if self.project.segments else self.range_start
        dialog = BulkDialog(self, start, self.duration, len(self.project.segments))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.segment_list.set_insertion(None)
            self.project.segments.extend(dialog.segments)
            self.select_segment(dialog.segments[0].id)
            self.notify(f"{len(dialog.segments)}개 구간을 추가했어요. 노래에 맞게 시간을 조정하세요.")

    def line_changed(self, key, checked):
        self.project.lines[key] = checked
        self.render_lyrics()
        self.changed()

    def only_pronunciation(self, checked):
        self.project.lines = dict(original=not checked, pronunciation=True, meaning=not checked)
        self.render_lyrics()
        self.changed()

    def timing_changed(self, checked):
        if checked:
            self.project.loop = False
            self.loop_button.blockSignals(True)
            self.loop_button.setChecked(False)
            self.loop_button.blockSignals(False)
        self._follow_playback = not checked and not self.project.loop
        self.update_output_volume()
        self.render_range()
        self.render_lyrics()
        self.changed()
        if checked:
            self.show_range_feedback(
                "시간 맞추기 · 재생 위치를 유지하며 소절을 선택한 뒤 현재 버튼을 누르세요."
            )

    def loop_changed(self, checked):
        if checked and self.duration:
            try:
                validate_range(self.range_start, self.range_end, self.duration)
            except ValueError as error:
                self.loop_button.blockSignals(True)
                self.loop_button.setChecked(False)
                self.loop_button.blockSignals(False)
                self.notify(str(error))
                return
        self.project.loop = checked
        if checked:
            self.timing_button.blockSignals(True)
            self.timing_button.setChecked(False)
            self.timing_button.blockSignals(False)
        self._follow_playback = not checked and not self.timing_button.isChecked()
        if checked and self.duration and not self.range_start <= self.player.position() < self.range_end:
            self.player.setPosition(self.range_start)
        self.update_output_volume()
        self.render_range()
        self.render_lyrics()
        self.changed()

    def waveform_ready(self, peaks):
        self.timeline.peaks = peaks
        self.timeline.update()

    def vocal_busy_changed(self, busy: bool) -> None:
        self.workspace.busy.setVisible(busy)
        self.vocal_button.setText("분리 취소" if busy else "보컬 분석")

    def analyze_vocals(self):
        if self.vocal_loader.process:
            self.vocal_loader.cancel()
        elif self.project.audio_path:
            self.vocal_loader.load(Path(self.project.audio_path))

    def vocals_ready(self, path):
        self.vocal_path = path
        self.mr_path = str(cached_mr(path) or "")
        self.listen_choice.model().item(2).setEnabled(bool(self.mr_path))
        self.waveform_choice.setEnabled(True)
        self.listen_choice.setEnabled(True)
        self.workspace.dock.sync_tracks(self)
        if self.waveform_choice.currentIndex() == 1:
            self.change_waveform(1)
        else:
            self.waveform_choice.setCurrentIndex(1)

    def change_waveform(self, index):
        path = self.vocal_path if index == 1 else self.project.audio_path
        if path:
            self.waveform.load(Path(path))

    @property
    def _audio_switch(self) -> Resume | None:
        return self.transport.pending

    def change_listening(self, index: int) -> None:
        tracks = (self.project.audio_path, self.vocal_path, self.mr_path)
        if 0 <= index < len(tracks) and tracks[index]:
            self._preserve_duration = True
            self.transport.change(Path(tracks[index]), True)
            self.apply_playback_speed()

    def finish_audio_switch(self, pending: Resume) -> None:
        if self.transport.resume(pending):
            self.update_position()

    def audio_timeout(self) -> None:
        self.media_error(
            QMediaPlayer.Error.ResourceError, "음원 로딩 시간 초과 · 파일을 다시 선택하세요."
        )

    def reset_vocals(self):
        self.vocal_loader.cancel()
        self.vocal_path = self.mr_path = ""
        self.transport.clear()
        self._preserve_duration = False
        for choice in (self.waveform_choice, self.listen_choice):
            choice.blockSignals(True)
            choice.setCurrentIndex(0)
            choice.setEnabled(False)
            choice.blockSignals(False)
        self.workspace.dock.sync_tracks(self)
        self.vocal_status.setText("보컬을 분리하면 노래하는 부분이 더 잘 보여요")
        self.vocal_button.setEnabled(False)

    def waveform_status_changed(self, text):
        self.timeline.waveform_status = text
        self.timeline.update()

    def apply_playback_speed(self):
        if self.player.playbackRate() != self.project.speed:
            self.player.setPlaybackRate(self.project.speed)
        if hasattr(self.player, "setPitchCompensation"):
            enabled = self.project.speed != 1.0
            if self.player.pitchCompensation() != enabled:
                self.player.setPitchCompensation(enabled)

    def speed_changed(self, index):
        self.project.speed = self.speed_combo.itemData(index)
        self.apply_playback_speed()
        self.update_output_volume()
        self.changed()

    def space_pressed(self):
        focus = QApplication.focusWidget()
        if (
            isinstance(focus, (QLineEdit, QDoubleSpinBox, QComboBox))
            or (isinstance(focus, QTextEdit) and not focus.isReadOnly())
            or QApplication.activeModalWidget()
        ):
            return
        self.toggle_play()

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.play()

    def play(self):
        if self.main_edit_id:
            self.set_main_editing(False)
        if not self.duration:
            self.notify("먼저 재생 가능한 노래를 불러오세요.")
            return
        if self.project.loop:
            try:
                validate_range(self.range_start, self.range_end, self.duration)
            except ValueError as error:
                self.notify(str(error))
                return
            if not self.range_start <= self.player.position() < self.range_end - 5:
                self.player.setPosition(self.range_start)
        elif self.player.position() >= self.duration - 5:
            self.player.setPosition(0)
        self._follow_playback = not self.project.loop and not self.timing_button.isChecked()
        self.player.play()

    def restart(self):
        if self.duration:
            self.player.setPosition(min(self.range_start, self.duration))

    def next_segment(self):
        segments = self.project.segments
        if not segments:
            self.notify("연습 구간을 추가하세요.")
            return
        selected = self.project.selected()
        index = segments.index(selected) if selected else -1
        self.navigate_to_segment(segments[(index + 1) % len(segments)].id)

    def seek(self, position):
        if self.duration:
            if self.project.loop and not self.range_start <= position < self.range_end:
                self.player.pause()
            if not self.project.loop:
                self._follow_playback = not self.timing_button.isChecked()
            self.player.setPosition(max(0, min(self.duration, position)))

    def playback_changed(self, state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        from singmark.icons import vector

        key = "pause" if playing else "play"
        self.play_button.setProperty("glyph", key)
        self.play_button.setIcon(vector(key, design.colors(self.dark).on_accent))
        self.play_button.setAccessibleName("일시정지" if playing else "재생")
        self.play_button.setToolTip(self.play_button.accessibleName() + "  ·  Space")
        if playing:
            self.loop_timer.start()
        else:
            self.loop_timer.stop()
        self.update_output_volume()

    def volume_changed(self, value):
        self.volume_label.setText(f"{value}%")
        self.volume.setToolTip(f"음량 {value}%")
        if self.ui_settings:
            self.ui_settings.setValue("volume", value)
            self.ui_settings.sync()
        self.update_output_volume()

    def update_output_volume(self, *args) -> None:
        bounds = (self.range_start, self.range_end) if self.project.loop else (0, self.duration)
        self.transport.gain(self.volume.value(), *bounds)

    def repeat_if_needed(self, force: bool = False) -> None:
        if (
            self.project.loop
            and self.range_end <= self.duration
            and self.transport.repeat(self.range_start, self.range_end, force)
        ):
            self.loop_count += 1
            self.practice_label.setText(f"{self.loop_count}회 반복 완료")

    def enforce_range(self) -> None:
        if self.transport.playing and not self._audio_switch:
            self.repeat_if_needed()
            self.update_output_volume()
            self.update_position()

    def media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        self.transport.status(status, self.finish_audio_switch)
        if status == QMediaPlayer.MediaStatus.EndOfMedia and not self._audio_switch:
            self.repeat_if_needed(True)
            self.update_output_volume()

    def position_changed(self, position):
        self.enforce_range()
        if self.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
            self.update_position()

    def update_position(self) -> None:
        self.presenter.tick()

    def duration_changed(self, duration):
        if self._audio_switch or self._preserve_duration:
            return
        self.duration = duration
        self.timeline.duration = duration
        self.duration_label.setText(format_time(duration))
        self.play_button.setEnabled(duration > 0)
        if duration:
            selected = self.project.selected()
            self.range_start, self.range_end = (
                (selected.start, selected.end) if selected else (0, duration)
            )
            self.song_info.setText(
                f"{format_time(duration)}  ·  {Path(self.project.audio_path).suffix.lstrip('.').upper()}  ·  내 컴퓨터의 오디오"
            )
            if self.range_end > duration:
                self.notify("저장된 구간이 노래 길이를 넘습니다. 구간 시간을 수정하세요.")
        self.render_range()

    def media_error(self, error, text):
        if error != QMediaPlayer.Error.NoError:
            if self.listen_choice.currentIndex() in (1, 2):
                self.vocal_status.setText("분리 음원을 재생하지 못했어요 · 원곡으로 돌아갑니다")
                self.listen_choice.setCurrentIndex(0)
                return
            self.duration = 0
            self.timeline.duration = 0
            self.play_button.setEnabled(False)
            self.song_info.setText("재생 실패 · 다른 파일을 선택하세요")
            self.transport.clear()
            self._preserve_duration = False
            self.player.setSource(QUrl())
            self.set_player_expanded(True)
            self.notify(f"오디오를 재생할 수 없습니다: {text}")

    def open_audio(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "연습할 노래 선택",
            str(Path(self.project.audio_path).parent) if self.project.audio_path else "",
            AUDIO_FILTER,
        )
        if path:
            self.load_audio(Path(path))

    def open_youtube(self):
        self.player.pause()
        dialog = YouTubeDialog(self, DATA_ROOT / "youtube", self.project.source_url)
        dialog.audio_ready.connect(lambda path, title, url: self.load_audio(Path(path), title, url))
        dialog.exec()
        dialog.deleteLater()

    def load_audio(self, path, title="", source_url=""):
        if not path.is_file():
            self.notify("노래 파일이 없습니다. 파일 선택으로 다시 연결하세요.")
            return
        self.reset_vocals()
        self.player.stop()
        if self.main_edit_id:
            self.set_main_editing(False)
        self.duration = 0
        self.timeline.duration = 0
        self.play_button.setEnabled(False)
        self.loop_count = 0
        self.timeline.cancel_drag()
        self.workspace.audio_visible(True)
        self.project.audio_path = str(path.resolve())
        self.project.audio_title = title
        self.project.source_url = source_url
        self.song_name.setText(title or path.name)
        self.song_name.setToolTip((source_url + "\n" if source_url else "") + str(path.resolve()))
        self.song_info.setText("오디오를 읽는 중…")
        self.transport.change(path, False)
        self.apply_playback_speed()
        self.waveform.load(path)
        self.vocal_button.setEnabled(True)
        if self.auto_separate:
            self.vocal_loader.load(path)
        self.changed()

    def apply_project(self, project):
        self.free_canvas.finish_gesture()
        self.free_canvas.histories.clear()
        self.segment_list.set_insertion(None)
        self.reset_vocals()
        self.waveform.cancel()
        self.waveform_ready([])
        self.waveform_status_changed("")
        self.range_feedback.hide()
        if self.main_edit_id:
            self.set_main_editing(False)
        self.player.stop()
        self.player.setSource(QUrl())
        self.project = project
        self.workspace.audio_visible(False)
        self.time_undo.clear()
        self.time_redo.clear()
        self.timing_button.blockSignals(True)
        self.timing_button.setChecked(False)
        self.timing_button.blockSignals(False)
        self.project.loop = False
        self._follow_playback = False
        self.duration = self.range_start = self.range_end = 0
        self.timeline.duration = self.timeline.position = 0
        self.loop_count = 0
        self.song_name.setText("연습할 노래를 넣어주세요")
        self.song_info.setText("파일 선택 또는 오디오 파일을 창에 끌어놓기")
        self.song_name.setToolTip("")
        self.current_label.setText("0:00.00")
        self.duration_label.setText("0:00.00")
        self.play_button.setEnabled(False)
        if project.selected():
            self.range_start, self.range_end = project.selected().start, project.selected().end
        self.render_project()
        self.set_player_expanded(False)
        if project.audio_path:
            path = Path(project.audio_path)
            if path.is_file():
                self.load_audio(path, project.audio_title, project.source_url)
            else:
                self.song_name.setText(project.audio_title or path.name)
                self.song_info.setText(
                    "노래 파일을 찾을 수 없습니다. 유튜브 링크로 다시 불러오세요."
                    if project.source_url
                    else "노래 파일을 찾을 수 없습니다. 파일 선택으로 다시 연결하세요."
                )
                self.set_player_expanded(True)
                self.notify("가사는 복원했어요. 이동된 노래 파일을 다시 선택하세요.")

    def confirm_replace(self):
        if not self.project.segments and not self.project.audio_path:
            return True
        answer = QMessageBox.question(
            self,
            "현재 연습 보관",
            "다른 연습으로 바꾸기 전에 현재 연습을 파일로 저장할까요?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if answer == QMessageBox.StandardButton.Cancel:
            return False
        return self.save_project() if answer == QMessageBox.StandardButton.Save else True

    def new_project(self):
        if self.confirm_replace():
            self.project_path = None
            self.apply_project(Project())
            self.changed()

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "연습 파일 열기", "", "SingMark 연습 (*.json)")
        if not path:
            return
        try:
            project = Project.load(Path(path))
        except (OSError, ValueError, TypeError) as error:
            QMessageBox.warning(self, "불러오기 실패", str(error))
            return
        if self.confirm_replace():
            self.project_path = Path(path)
            self.apply_project(project)
            self.changed()

    def update_project_heading(self):
        title = self.project_path.stem if self.project_path else ""
        self.project_heading.setText(title)
        self.project_heading.setToolTip(title)
        self.project_heading.setVisible(bool(title))

    def save_project(self):
        suggested = (
            str(self.project_path)
            if self.project_path
            else str(
                ROOT
                / (
                    (Path(self.project.audio_path).stem if self.project.audio_path else "나의 노래")
                    + "-연습.json"
                )
            )
        )
        path, _ = QFileDialog.getSaveFileName(
            self, "연습 파일 저장", suggested, "SingMark 연습 (*.json)"
        )
        if not path:
            return False
        target = Path(path)
        if target.suffix.lower() != ".json":
            target = target.with_suffix(".json")
        try:
            self.project.save(target)
            self.project_path = target
            self.update_project_heading()
            self.changed()
            self.notify("연습 파일 저장 완료. 노래 파일은 원래 위치에 따로 보관하세요.")
            return True
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "저장 실패", str(error))
            return False

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            if url.isLocalFile():
                path = Path(url.toLocalFile())
                if path.suffix.lower() in {
                    ".mp3",
                    ".wav",
                    ".m4a",
                    ".flac",
                    ".ogg",
                    ".aac",
                    ".wma",
                    ".opus",
                    ".mp4",
                    ".webm",
                }:
                    self.load_audio(path)
                    event.acceptProposedAction()
                    return
        self.notify("지원하는 오디오 파일을 끌어놓으세요.")

    def closeEvent(self, event):
        self.free_canvas.finish_gesture()
        self.transport.clear()
        self.vocal_loader.cancel()
        self.waveform.cancel()
        self.player.stop()
        self.player.setSource(QUrl())
        if self.save_timer.isActive():
            self.save_timer.stop()
            self.save_session()
        event.accept()


def main():
    prepare_runtime()
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SingMark.Desktop.1")
    parser = argparse.ArgumentParser(description="SingMark (싱마크) — 노래 연습실")
    parser.add_argument("audio", nargs="?", help="시작할 때 불러올 오디오 경로")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("SingMark")
    app.setWindowIcon(QIcon(str(ASSET_ROOT / "assets" / "singmark.ico")))
    app.setOrganizationName("FindMyVoice")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = PracticeWindow()
    if args.audio:
        window.load_audio(Path(args.audio))
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
