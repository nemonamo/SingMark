"""Project-to-widget rendering. Playback changes selection without rebuilding the sheet."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QSignalBlocker

from practice import MARK_KINDS, Segment, format_time

from .session import CueIndex
from .workspace import Library

if TYPE_CHECKING:
    from app import PracticeWindow


class Presenter:
    def __init__(self, window: PracticeWindow):
        self.w = window
        self.index = CueIndex([])
        self.last_time = -1

    def cues(self) -> CueIndex:
        rows = self.w.project.segments
        if self.index.rows is not rows or len(rows) != len(self.index.starts):
            self.index = CueIndex(rows)
        return self.index

    def active(self) -> Segment | None:
        w = self.w
        index = self.cues()
        if w.main_edit_id:
            return index.get(w.main_edit_id)
        if not w._follow_playback or w.project.loop:
            chosen = index.get(w.project.selected_id)
            if chosen:
                return chosen
        return index.at(w.player.position())

    def sync(self) -> None:
        w = self.w
        self.index = CueIndex(w.project.segments)
        w.timeline.cues = tuple(self.index.starts)
        w.workspace.sync_cues(len(self.index.rows))
        w.update_project_heading()
        view = w.segment_list
        count = len(self.index.rows)
        with QSignalBlocker(view):
            while view.count() > count:
                view.takeItem(view.count() - 1)
            for i, row in enumerate(self.index.rows):
                Library.update_row(view, i, row)
            view.setCurrentRow(self.index.by_id.get(w.project.selected_id, -1))
        w.count_label.setText(str(count))
        w.empty_label.setVisible(not count)
        w.insertion_hint.setVisible(bool(count))
        for control in (w.edit_button, w.delete_button):
            control.setEnabled(w.project.selected_id in self.index.by_id)
        with QSignalBlocker(w.loop_button):
            w.loop_button.setChecked(w.project.loop)
        with QSignalBlocker(w.speed_combo):
            w.speed_combo.setCurrentIndex(w.speed_combo.findData(w.project.speed))
        w.apply_playback_speed()
        w.render_range()
        self.render()

    def follow(self, cue: Segment) -> None:
        w = self.w
        pos = self.cues().by_id.get(cue.id, -1)
        if pos < 0:
            return
        view = w.segment_list
        if view.currentRow() != pos:
            with QSignalBlocker(view):
                view.setCurrentRow(pos)
                if view.insertion_index is None and view.item(pos):
                    view.scrollToItem(view.item(pos))
        if cue.id != w.project.selected_id:
            w.project.selected_id = cue.id
            w.range_start, w.range_end = cue.start, cue.end
            w.render_range()
            w.edit_button.setEnabled(True)
            w.delete_button.setEnabled(True)
            w.changed()

    def render(self) -> None:
        w = self.w
        cue = self.active()
        if cue and w._follow_playback and not (w.main_edit_id or w.project.loop):
            self.follow(cue)
        w._display_id = cue.id if cue else None
        solo = w.project.lines == {"original": False, "pronunciation": True, "meaning": False}
        w.only_button.setChecked(solo)
        w.stage_title.setText(cue.title if cue else "")
        w.stage_title.setVisible(not solo)
        i = self.index.by_id.get(w._display_id, -1)
        rows = self.index.rows

        def context(at: int) -> str:
            return rows[at].pronunciation if solo and i >= 0 and 0 <= at < len(rows) else ""

        prev, nxt = context(i - 1), context(i + 1)
        for label, value in ((w.previous_lyric, prev), (w.next_lyric, nxt)):
            label.setText(value)
            label.setVisible(bool(value))
        editing = bool(w.main_edit_id)
        free = w.free_button.isChecked() and not editing and not w.workspace.score.focused
        w.workspace.score.mode(bool(cue), free)
        w.free_panel.setVisible(bool(cue) and free)
        w.lyric_stage_scroll.setVisible(bool(cue) and not free)
        w.main_edit_button.setEnabled(bool(cue))
        w.free_button.setEnabled(bool(cue) and not editing)
        w.workspace.score.symbols.setEnabled(bool(cue) and not editing)
        values = {}
        for key, editor in w.lyric_labels.items():
            enabled = w.project.lines[key]
            check = w.line_checks[key]
            with QSignalBlocker(check):
                check.setChecked(enabled)
            value = getattr(cue, key) if cue else ""
            editor.setVisible(enabled)
            editor.set_edit_mode(editing)
            editor.setPlaceholderText(check.text() + " 입력")
            editor.set_content(value, cue.marks if cue and value else [], w._display_id)
            if cue and enabled:
                values[key] = value
        notes = []
        if cue:
            if cue.directing_note:
                notes.append(cue.directing_note)
            notes.extend(
                f"{MARK_KINDS[m.kind][1]}   {m.note}" for m in cue.marks if m.note and m.line in values
            )
        w.directing_label.setText("\n".join(notes))
        w.directing_label.setVisible(bool(notes))
        w.practice_label.setText(
            f"{w.loop_count}회 반복" if w.loop_count else (f"{i + 1} / {len(rows)}" if cue else "")
        )
        w.refresh_main_mark_controls(cue)
        marks = cue.marks if cue else []
        symbols = " · ".join(dict.fromkeys(MARK_KINDS[m.kind][1] for m in marks))
        w.free_canvas.set_sheet(
            w._display_id, cue.free_notes if cue else [], values, prev, nxt, symbols, w.dark, marks=marks
        )

    def tick(self) -> None:
        w = self.w
        if w._audio_switch:
            return
        position = w.player.position()
        if position != self.last_time:
            w.current_label.setText(format_time(position))
            self.last_time = position
            w.timeline.position = position
            w.timeline.update()
        if w._follow_playback or not w.project.selected_id:
            cue = self.active()
            if (cue.id if cue else None) != w._display_id:
                self.render()

    def edit_line(self, cue: Segment) -> None:
        i = self.cues().by_id.get(cue.id)
        if i is not None:
            Library.update_row(self.w.segment_list, i, cue)
        self.w.refresh_main_mark_controls(cue)
