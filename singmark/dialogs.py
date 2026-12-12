"""Non-destructive lyric and phrase editing. Only commit publishes a result."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import asdict, replace

from PySide6.QtCore import QEvent
from PySide6.QtGui import QColor, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QLineEdit,
    QListWidget,
    QScrollArea,
    QTabWidget,
    QTextEdit,
    QWidget,
)

from practice import (
    MARK_GROUPS,
    MARK_KINDS,
    Segment,
    VocalMark,
    format_time,
    import_lyrics,
    parse_time,
    rebase_marks,
    utf16_slice,
    validate_range,
)

from .controls import action, caption, horizontal, stack
from .design import LG, MD


def editor(text: str = "") -> QTextEdit:
    field = QTextEdit()
    field.setAcceptRichText(False)
    field.setPlainText(text)
    return field


def boundary(field: QLineEdit, original: int) -> int:
    value = field.text().strip()
    return original if value == format_time(original) else parse_time(value)


class BulkDialog(QDialog):
    def __init__(self, parent: QWidget, start: int, duration: int, offset: int):
        super().__init__(parent)
        self.setWindowTitle("가사 붙여넣기")
        self.resize(590, 540)
        self.start, self.offset, self.duration = start, offset, duration
        self.segments: list[Segment] = []
        content = stack(self, LG, MD)
        content.addWidget(caption("가사 붙여넣기", "Hero"))
        content.addWidget(
            caption(
                "원어 · 발음 · 뜻을 세 줄씩 입력하고 소절 사이를 한 줄 비우세요. 한 줄에 | 로 구분해도 됩니다.",
                wrap=True,
            )
        )
        self.text = editor()
        self.text.setAccessibleName("가사 원문, 발음, 한국어 뜻")
        self.text.setPlaceholderText(
            "Draw a circle in the sound\n드로 어 서클 인 더 사운드\n소리 안에 동그라미를 그려"
        )
        content.addWidget(self.text, 1)
        self.start_edit = QLineEdit(format_time(start))
        self.length_edit = QDoubleSpinBox()
        self.length_edit.setRange(0.1, 3600.0)
        self.length_edit.setValue(10.0)
        self.length_edit.setSuffix(" 초")
        content.addLayout(
            horizontal(caption("시작"), self.start_edit, caption("소절 길이"), self.length_edit)
        )
        content.addWidget(
            caption("목록 끝에 추가됩니다. 시간은 재생하면서 다시 맞출 수 있어요.", wrap=True)
        )
        self.error = caption("", "Error", True)
        content.addWidget(self.error)
        content.addLayout(
            horizontal(None, action("취소", self.reject), action("가사 추가", self.commit, "Primary"))
        )

    def commit(self) -> None:
        try:
            data = self.text.toPlainText()
            if len(data) > 10 * 1024 * 1024:
                raise ValueError("가사를 나누어 입력하세요.")
            self.segments = import_lyrics(
                data,
                boundary(self.start_edit, self.start),
                round(1000 * self.length_edit.value()),
                self.duration,
                self.offset,
            )
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.accept()


class SegmentDialog(QDialog):
    def __init__(
        self,
        parent: QWidget,
        segment: Segment,
        duration: int,
        range_validator: Callable[[int, int], None] | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("구간 편집")
        self.resize(690, min(840, self.screen().availableGeometry().height() - 64))
        self.segment = segment
        self.duration = duration
        self.range_validator = range_validator
        self.result_segment: Segment | None = None
        self.active_line = "pronunciation"
        self.marks = deepcopy(segment.marks)
        self.free_notes = segment.free_notes
        self.previous_text: dict[str, str] = {}
        outer = stack(self)
        outer.addWidget(caption("구간 편집", "Hero"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        form = stack(content, MD)
        self.title_edit = QLineEdit(segment.title)
        self.start_edit = QLineEdit(format_time(segment.start))
        self.end_edit = QLineEdit(format_time(segment.end))
        form.addLayout(
            horizontal(self.title_edit, caption("시작"), self.start_edit, caption("끝"), self.end_edit)
        )
        if range_validator:
            form.addWidget(caption("끝 시간을 바꾸면 뒤 소절도 길이를 유지하며 함께 이동합니다."))
        self.editors: dict[str, QTextEdit] = {}
        fields = QFormLayout()
        for key, title in (("original", "원어"), ("pronunciation", "발음"), ("meaning", "한국어 뜻")):
            value = getattr(segment, key)
            self.previous_text[key] = value
            field = editor(value)
            field.setFixedHeight(62)
            field.setAccessibleName(title)
            field.setProperty("lyric_line", key)
            field.installEventFilter(self)
            field.cursorPositionChanged.connect(lambda k=key: self.remember_selection(k))
            field.textChanged.connect(lambda k=key: self.text_changed(k))
            self.editors[key] = field
            fields.addRow(title, field)
        form.addLayout(fields)
        self.mark_note = QLineEdit()
        self.mark_note.setMaxLength(10000)
        self.mark_note.setPlaceholderText("선택한 발음에 남길 메모")
        form.addWidget(self.mark_note)
        self.mark_tabs = QTabWidget()
        self.mark_buttons = {}
        for label, kinds in MARK_GROUPS.items():
            page = QWidget()
            grid = QGridLayout(page)
            for i, key in enumerate(kinds):
                name, glyph, _ = MARK_KINDS[key]
                b = action(f"{glyph}   {name}", lambda checked=False, k=key: self.add_mark(k), "Small")
                self.mark_buttons[key] = b
                grid.addWidget(b, i // 4, i % 4)
            self.mark_tabs.addTab(page, label)
        form.addWidget(self.mark_tabs)
        self.mark_list = QListWidget()
        self.mark_list.setFixedHeight(96)
        self.mark_list.itemClicked.connect(self.focus_mark)
        form.addWidget(self.mark_list)
        self.directing_note = QLineEdit(segment.directing_note)
        self.directing_note.setPlaceholderText("소절 전체의 디렉팅 노트")
        form.addLayout(horizontal(self.directing_note, action("표시 삭제", self.remove_mark, "Small")))
        self.error = caption("", "Error", True)
        outer.addWidget(self.error)
        outer.addLayout(
            horizontal(None, action("취소", self.reject), action("구간 저장", self.commit, "Primary"))
        )
        self.refresh_marks()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.FocusIn and watched.property("lyric_line"):
            self.remember_selection(watched.property("lyric_line"))
        return super().eventFilter(watched, event)

    def remember_selection(self, key: str) -> None:
        self.active_line = key

    def text_changed(self, key: str) -> None:
        value = self.editors[key].toPlainText()
        self.marks = rebase_marks(self.marks, key, self.previous_text[key], value)
        self.previous_text[key] = value
        self.refresh_marks()

    def add_mark(self, kind: str) -> None:
        key = self.active_line
        cursor = self.editors[key].textCursor()
        new = VocalMark(
            key, cursor.selectionStart(), cursor.selectionEnd(), kind, self.mark_note.text().strip()
        )
        if not self.previous_text[key]:
            self.error.setText("표시할 가사를 먼저 입력하세요.")
        elif len(self.marks) >= 2000:
            self.error.setText("한 구간에 최대 2,000개까지 표시할 수 있습니다.")
        elif any(
            m.kind == kind and m.line == key and (m.start, m.end) == (new.start, new.end)
            for m in self.marks
        ):
            self.error.setText("이미 같은 기호가 있습니다.")
        else:
            self.marks.append(new)
            self.error.clear()
            self.mark_note.clear()
            self.refresh_marks()

    def refresh_marks(self) -> None:
        self.mark_list.clear()
        ranges = {key: [] for key in self.editors}
        for mark in self.marks:
            field = self.editors[mark.line]
            name, glyph, tint = MARK_KINDS[mark.kind]
            excerpt = utf16_slice(self.previous_text[mark.line], mark.start, mark.end)
            self.mark_list.addItem(
                "   ·   ".join(
                    filter(None, (glyph + "  " + name, field.accessibleName(), excerpt, mark.note))
                )
            )
            selection = QTextEdit.ExtraSelection()
            selection.cursor = self.cursor_for(mark)
            selection.format.setBackground(QColor(tint))
            selection.format.setForeground(QColor("#182739"))
            selection.format.setFontUnderline(True)
            selection.format.setToolTip(mark.note or name)
            ranges[mark.line].append(selection)
        for key, field in self.editors.items():
            field.setExtraSelections(ranges[key])

    def cursor_for(self, mark: VocalMark) -> QTextCursor:
        cursor = QTextCursor(self.editors[mark.line].document())
        cursor.setPosition(mark.start)
        cursor.setPosition(mark.end, QTextCursor.MoveMode.KeepAnchor)
        return cursor

    def focus_mark(self, item) -> None:
        i = self.mark_list.row(item)
        if 0 <= i < len(self.marks):
            mark = self.marks[i]
            field = self.editors[mark.line]
            field.setTextCursor(self.cursor_for(mark))
            field.setFocus()

    def remove_mark(self) -> None:
        i = self.mark_list.currentRow()
        if 0 <= i < len(self.marks):
            del self.marks[i]
            self.refresh_marks()

    def commit(self) -> None:
        try:
            start = boundary(self.start_edit, self.segment.start)
            end = boundary(self.end_edit, self.segment.end)
            if self.range_validator is None:
                validate_range(start, end, self.duration)
            else:
                self.range_validator(start, end)
            candidate = replace(
                self.segment,
                start=start,
                end=end,
                title=self.title_edit.text().strip() or "이름 없는 구간",
                marks=self.marks,
                directing_note=self.directing_note.text().strip(),
                **self.previous_text,
            )
            self.result_segment = Segment.from_dict(asdict(candidate))
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.accept()
