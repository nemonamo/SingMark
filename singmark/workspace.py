"""Responsive studio view. Window-level names remain available to older clients."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from free_notes import FreeNotes
from practice import MARK_GROUPS, Segment, format_time
from segment_list import SegmentList
from vocal_widgets import MarkedLyricLine

from .controls import CueDelegate, Timeline, action, caption, choice, horizontal, stack
from .design import DISPLAY, MD, SM, colors
from .icons import MarkKey, glyph, recolor, vector

if TYPE_CHECKING:
    from app import PracticeWindow


class Library(QFrame):
    def __init__(self, w: PracticeWindow):
        super().__init__()
        self.setObjectName("Rail")
        self.setMinimumWidth(290)
        layout = stack(self, MD, SM)
        w.count_label = caption("0", "Eyebrow")
        layout.addLayout(horizontal(caption("소절 목록", "Hero"), w.count_label, None))
        w.add_segment_button = action("+ 구간 추가", lambda: w.add_segment(False))
        layout.addLayout(
            horizontal(w.add_segment_button, action("가사 붙여넣기", w.bulk_import, "Mode"))
        )
        w.insertion_hint = caption("소절 사이를 클릭해 구간을 삽입하세요.", wrap=True)

        w.empty_label = caption(
            "아직 등록된 소절이 없어요.\n가사를 붙여넣거나 구간을 추가하세요.", wrap=True
        )
        w.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(w.empty_label)
        view = w.segment_list = SegmentList()
        view.setToolTip("소절 클릭으로 재생 · 소절 사이 클릭으로 삽입 · Esc로 취소")
        view.setAccessibleName("연습 구간")
        view.setItemDelegate(CueDelegate(view))
        view.setUniformItemSizes(True)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.insertion_changed.connect(w.insertion_changed)

        def open_item(item):
            w.navigate_to_segment(item.data(Qt.ItemDataRole.UserRole))
            if w.workspace.compact:
                w.workspace.show_list.setChecked(False)

        view.itemClicked.connect(open_item)
        view.itemActivated.connect(open_item)
        layout.addWidget(view, 1)
        layout.addWidget(w.insertion_hint)
        w.edit_button = action("마킹 편집", w.edit_segment, "Small")
        w.delete_button = glyph(action("삭제", w.delete_segment, "Danger"), "trash", 16, True)
        layout.addLayout(
            horizontal(
                w.edit_button, action("여기서 재생", w.navigate_selected, "Small"), w.delete_button
            )
        )

    @staticmethod
    def update_row(view: SegmentList, i: int, cue: Segment) -> None:
        from PySide6.QtWidgets import QListWidgetItem

        row = view.item(i)
        if row is None:
            row = QListWidgetItem(view)
        text = (cue.pronunciation or cue.original)[:180].replace("\n", " ")
        span = f"{format_time(cue.start)} – {format_time(cue.end)}"
        if cue.marks:
            span += f"   ·   표시 {len(cue.marks)}"
        title = cue.title
        visible = text if title == f"구간 {i + 1}" else " · ".join(filter(None, (title, text)))
        data = (title, span, visible)
        if (
            row.data(Qt.ItemDataRole.UserRole + 1) != data
            or row.data(Qt.ItemDataRole.UserRole) != cue.id
        ):
            row.setData(Qt.ItemDataRole.UserRole, cue.id)
            row.setData(Qt.ItemDataRole.UserRole + 1, data)
            row.setText(f"{i + 1:02}  {title}\n{span}\n{text}")
            row.setToolTip(row.text())


class Transport(QFrame):
    def __init__(self, w: PracticeWindow):
        super().__init__()
        self.setObjectName("Dock")
        layout = stack(self, 0, 6)
        layout.setContentsMargins(18, 8, 18, 9)
        w.timeline = Timeline()
        w.timeline.seek.connect(w.seek)
        w.timeline.trimmed.connect(w.trim_waveform)
        w.timeline.trim_started.connect(w.player.pause)
        w.current_label = caption("0:00.00", "Time")
        w.current_label.setMinimumWidth(88)
        w.duration_label = caption("0:00.00")
        w.play_button = glyph(action("재생", w.toggle_play, "Play"), "play", 28, True)
        w.play_button.setEnabled(False)
        w.speed_combo = choice(
            "속도", [(f"{v:g}×", v) for v in (0.5, 0.65, 0.75, 0.85, 1.0, 1.1, 1.25)], 4
        )
        w.speed_combo.currentIndexChanged.connect(w.speed_changed)
        w.volume = QSlider(Qt.Orientation.Horizontal)
        w.volume.setRange(0, 100)
        w.volume.setValue(w.initial_volume)
        w.volume.setFixedWidth(78)
        w.volume.setAccessibleName("음량")
        w.volume_label = caption(f"{w.initial_volume}%")
        w.volume_label.setMinimumWidth(32)
        w.volume.valueChanged.connect(w.volume_changed)
        w.loop_button = glyph(action("구간 반복", toggle=True), "loop", 18, True)
        w.loop_button.toggled.connect(w.loop_changed)
        self.speaker = caption()
        self.speaker.setToolTip("음량")
        w.listen_choice = choice("음원", ["원곡 듣기", "보컬만 듣기", "MR 듣기 (반주)"])
        w.listen_choice.setParent(self)
        w.listen_choice.hide()
        self.mixer = QFrame()
        self.mixer.setObjectName("Mixer")
        group = QHBoxLayout(self.mixer)
        group.setContentsMargins(3, 3, 3, 3)
        group.setSpacing(1)
        self.channels = []
        for i, name in enumerate(("원곡", "보컬", "MR")):
            b = action(name, lambda checked=False, index=i: self.select_track(w, index), "Channel", True)
            b.setToolTip(("원곡 듣기", "보컬만 듣기", "반주만 듣기")[i])
            self.channels.append(b)
            group.addWidget(b)
        w.listen_choice.currentIndexChanged.connect(w.change_listening)
        w.listen_choice.currentIndexChanged.connect(lambda: self.sync_tracks(w))
        self.sync_tracks(w)
        self.start = glyph(action("선택 구간 시작으로", w.restart), "start", 19, True)
        self.next = glyph(action("다음 소절", w.next_segment), "next", 19, True)
        self.slash = caption("/")
        line = horizontal(
            self.start,
            w.play_button,
            self.next,
            w.loop_button,
            divider(),
            w.current_label,
            self.slash,
            w.duration_label,
            None,
            self.mixer,
            None,
            w.speed_combo,
            self.speaker,
            w.volume,
            w.volume_label,
        )
        line.setSpacing(6)
        layout.addLayout(line)
        layout.addWidget(w.timeline)
        w.start_edit, w.end_edit = QLineEdit(), QLineEdit()
        for field, name in [(w.start_edit, "시작"), (w.end_edit, "끝")]:
            field.setObjectName("Clock")
            field.setFixedWidth(86)
            field.setAccessibleName(f"구간 {name} 시간")
            field.editingFinished.connect(w.commit_range)
        w.mark_start_button = action("현재", w.mark_start, "Small")
        w.mark_end_button = action("현재", w.mark_end, "Small")
        for b, tip in [
            (w.mark_start_button, "현재 위치를 시작으로"),
            (w.mark_end_button, "현재 위치를 끝으로"),
        ]:
            b.setAccessibleName(tip)
            b.setToolTip(tip)
        w.timing_button = action("시간 맞추기", toggle=True)
        w.timing_button.toggled.connect(w.timing_changed)
        w.timing_button.setToolTip("재생 위치를 유지한 채 수정할 구간을 선택합니다.")
        self.extra = action("선택 구간 추가", lambda: w.add_segment(True), "Small")
        self.whole = action("전체 듣기", w.full_song, "Small")
        w.waveform_choice = choice("파형", ["원곡 파형", "보컬 파형"])
        w.waveform_choice.currentIndexChanged.connect(w.change_waveform)
        w.vocal_button = action("보컬 분석", w.analyze_vocals, "Small")
        for control in (w.waveform_choice, w.listen_choice, w.vocal_button):
            control.setEnabled(False)
        self.trim = QFrame()
        trim = horizontal(
            caption("시작"),
            w.start_edit,
            w.mark_start_button,
            divider(),
            caption("끝"),
            w.end_edit,
            w.mark_end_button,
            w.timing_button,
            self.extra,
            self.whole,
            None,
            w.waveform_choice,
            w.vocal_button,
        )
        trim.setSpacing(5)
        trim.setContentsMargins(0, 0, 0, 0)
        self.trim.setLayout(trim)
        layout.addWidget(self.trim)
        w.range_feedback = caption("", wrap=True)
        w.range_feedback.hide()
        layout.addWidget(w.range_feedback)

    def select_track(self, w: PracticeWindow, index: int) -> None:
        w.listen_choice.setCurrentIndex(index)
        self.sync_tracks(w)

    def sync_tracks(self, w: PracticeWindow) -> None:
        for i, b in enumerate(self.channels):
            b.setChecked(w.listen_choice.currentIndex() == i)
            b.setEnabled(
                i == 0 or (w.listen_choice.isEnabled() and w.listen_choice.model().item(i).isEnabled())
            )


def divider():
    sep = caption("", "Separator")
    sep.setFixedSize(1, 18)
    return sep


class Notebook(QFrame):
    def __init__(self, w: PracticeWindow):
        super().__init__()
        layout = stack(self, 10)
        self.setObjectName("Notebook")
        w.free_canvas = FreeNotes()
        w.free_canvas.edited.connect(w.free_notes_edited)
        w.free_canvas.interaction.connect(w.player.pause)
        w.free_tools = {}
        tools = QHBoxLayout()
        tools.addStretch()
        for key, title in zip(
            ("move", "pen", "ellipse", "line", "arrow", "text"),
            ("이동", "펜", "동그라미", "직선", "화살표", "텍스트"),
        ):
            tool = action(title, lambda checked=False, k=key: w.choose_note_tool(k), "Small", True)
            glyph(tool, "edit" if key == "text" else key)
            w.free_tools[key] = tool
            tool.setChecked(key == "pen")
            tools.addWidget(tool)
        tools.addStretch()
        layout.addLayout(tools)
        w.note_colors = choice(
            "펜 색",
            list(
                zip(
                    ("빨강", "파랑", "초록", "보라", "황토"),
                    ("#e07766", "#719dcc", "#79ae83", "#b58ad3", "#b99a4e"),
                )
            ),
        )
        w.note_width = choice("선 굵기", [(f"{v}px", v) for v in (2, 3, 5, 8)], 1)
        w.note_text_size = choice("글자 크기", [(f"{v}px", v) for v in (16, 23, 32, 44)], 1)
        for selector in (w.note_colors, w.note_width, w.note_text_size):
            selector.currentIndexChanged.connect(lambda: w.set_note_options())
        w.note_undo = action("되돌리기", w.free_canvas.undo, "Small")
        w.note_redo = action("다시 실행", w.free_canvas.redo, "Small")

        def history(undo: bool, redo: bool):
            w.note_undo.setEnabled(undo)
            w.note_redo.setEnabled(redo)

        w.free_canvas.history_changed.connect(history)
        layout.addLayout(
            horizontal(
                w.note_colors,
                caption("선"),
                w.note_width,
                caption("글자"),
                w.note_text_size,
                None,
                w.note_undo,
                w.note_redo,
            )
        )
        w.free_canvas.setMaximumHeight(520)
        w.free_canvas.setMinimumHeight(230)
        layout.addWidget(w.free_canvas, 1)
        layout.addWidget(caption("우클릭 드래그로 지우기    ·    텍스트를 두 번 클릭해 수정"))


class Score(QFrame):
    def sizeHint(self):
        return self.minimumSizeHint()

    def __init__(self, w: PracticeWindow):
        super().__init__()
        self.setObjectName("Sheet")
        self.focused = False
        layout = stack(self, 0, 0)
        self.bar = QFrame()
        top = stack(self.bar, 12, 4)
        w.only_button = action("발음만 보기", w.only_pronunciation, "Mode", True)
        w.free_button = glyph(action("자유 노트", role="Mode", toggle=True), "pen")
        w.free_button.toggled.connect(lambda: w.render_lyrics())
        w.main_edit_button = glyph(action("가사 수정", role="Mode", toggle=True), "edit")
        w.main_edit_button.toggled.connect(w.set_main_editing)
        self.symbols = glyph(
            action("보컬 마킹", lambda: w.free_button.setChecked(False), "Mode", True), "mark"
        )
        self.symbols.clicked.connect(lambda: self.symbols.setChecked(True))
        w.practice_label = caption("", "Number")
        line = horizontal(self.symbols, w.free_button, w.main_edit_button, None)
        w.line_checks = {}
        for key, title in zip(("original", "pronunciation", "meaning"), ("원어", "발음", "한국어 뜻")):
            toggle = QCheckBox(title)
            toggle.toggled.connect(lambda state, k=key: w.line_changed(k, state))
            w.line_checks[key] = toggle
            line.addWidget(toggle)
        line.addWidget(w.only_button)
        line.addWidget(divider())
        line.addWidget(w.practice_label)
        top.addLayout(line)
        layout.addWidget(self.bar)
        self.intro = QFrame()
        intro = stack(self.intro, MD, SM)
        intro.addStretch()
        self.intro_logo = caption()
        self.intro_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        intro.addWidget(self.intro_logo)
        intro.addSpacing(10)
        title = self.intro_title = caption("첫 소절을 준비하세요", "Welcome")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        intro.addWidget(title)
        hint = self.intro_hint = caption(
            "원어, 발음, 뜻을 세 줄씩 붙여넣거나 직접 입력하세요.", wrap=True
        )
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        intro.addWidget(hint)
        self.load_audio = glyph(action("음원 열기", w.open_audio, "Primary"), "note")
        intro.addSpacing(12)
        intro.addLayout(
            horizontal(
                None,
                self.load_audio,
                action("가사 붙여넣기", w.bulk_import, "Mode"),
                action("직접 입력", lambda: w.add_segment(False)),
                None,
            )
        )
        intro.addStretch()
        layout.addWidget(self.intro, 1)
        stage = QFrame()
        stage.setObjectName("Paper")
        body = stack(stage, MD, 15)
        body.addStretch()
        w.stage_title = caption("", "Eyebrow", True)
        w.previous_lyric, w.next_lyric = (caption("", "ContextLyric", True) for _ in range(2))
        w.directing_label = caption("", "Eyebrow", True)
        w.lyric_labels = {}
        body.addWidget(w.stage_title)
        body.addWidget(w.previous_lyric)
        for key, size in zip(w.line_checks, (19, DISPLAY, 15)):
            lyric = MarkedLyricLine(key, size, "#31583b" if key == "pronunciation" else "#7e8b71")
            lyric.location_changed.connect(w.main_lyric_location_changed)
            lyric.lyric_edited.connect(w.main_lyric_edited)
            w.lyric_labels[key] = lyric
            body.addWidget(lyric)
        body.addWidget(w.next_lyric)
        body.addWidget(w.directing_label)
        body.addStretch()
        for label in (w.stage_title, w.previous_lyric, w.next_lyric, w.directing_label):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        w.lyric_stage_scroll = QScrollArea()
        w.lyric_stage_scroll.setWidgetResizable(True)
        w.lyric_stage_scroll.setWidget(stage)
        w.lyric_stage_scroll.setMinimumHeight(150)
        w.lyric_stage_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        layout.addWidget(w.lyric_stage_scroll, 1)
        w.free_panel = Notebook(w)
        layout.addWidget(w.free_panel, 1)
        self.palette_panel = QFrame()
        self.palette_panel.setObjectName("Palette")
        panel = stack(self.palette_panel, 14, 8)
        w.main_mark_hint = caption("")
        w.main_mark_hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        w.main_mark_hint.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.hint = QFrame()
        info = horizontal(caption("디렉팅", "Hero"), w.main_mark_hint)
        info.setStretch(1, 1)
        info.setContentsMargins(0, 0, 0, 0)
        self.hint.setLayout(info)
        panel.addWidget(self.hint)
        w.main_mark_note = QLineEdit()
        w.main_mark_note.setPlaceholderText("메모 또는 교정 발음 입력")
        w.main_mark_note.setMaxLength(1000)
        w.main_mark_tabs = QTabWidget()
        w.main_mark_tabs.setFixedHeight(111)
        w.main_mark_buttons = {}
        for group, keys in MARK_GROUPS.items():
            page = QWidget()
            grid = QGridLayout(page)
            grid.setContentsMargins(0, SM, 0, 0)
            for i, key in enumerate(keys):
                b = MarkKey(key, lambda checked=False, k=key: w.add_main_mark(k))
                grid.addWidget(b, 0, i)
                grid.setColumnStretch(i, 1)
                w.main_mark_buttons[key] = b
            w.main_mark_tabs.addTab(page, group)
        panel.addWidget(w.main_mark_tabs)
        from .icons import Selector

        w.main_mark_list = Selector()
        w.main_mark_list.setAccessibleName("적용한 표시")
        w.main_mark_list.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        w.main_mark_list.setMinimumContentsLength(17)
        w.main_mark_delete = action("표시 삭제", w.remove_main_mark, "Small")
        w.legacy_mark_actions = horizontal(w.main_mark_note, w.main_mark_list, w.main_mark_delete)
        w.legacy_mark_actions.setStretch(0, 1)
        panel.addLayout(w.legacy_mark_actions)
        layout.addWidget(self.palette_panel)

    def mode(self, has_cue: bool, free: bool) -> None:
        self.intro.setVisible(not has_cue)
        self.bar.setVisible(has_cue and not self.focused)
        editing = self.window().main_edit_id is not None
        self.symbols.setChecked(not free and not editing)
        self.palette_panel.setVisible(has_cue and not free and not self.focused and not editing)
        self.symbols.setEnabled(has_cue)


class Workspace(QWidget):
    def __init__(self, w: PracticeWindow):
        super().__init__()
        self.w = w
        self.setObjectName("Root")
        root = stack(self, 0, 0)
        header = QFrame()
        header.setObjectName("Header")
        nav = QHBoxLayout(header)
        nav.setContentsMargins(18, 9, 16, 9)
        nav.setSpacing(6)
        self.logo = caption()
        self.logo.setFixedSize(28, 28)
        nav.addWidget(self.logo)
        nav.addWidget(caption("SingMark", "Brand"))
        nav.addSpacing(12)
        nav.addWidget(divider())
        nav.addSpacing(10)
        names = QVBoxLayout()
        names.setSpacing(0)
        w.project_heading = caption("", "Source")
        w.song_name = caption("음원을 선택하세요", "Info")
        for label in (w.project_heading, w.song_name):
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            names.addWidget(label)
        nav.addLayout(names, 1)
        w.player_expanded = False
        w.player_details_button = glyph(
            action("음원 정보", lambda: w.set_player_expanded(not w.player_expanded)),
            "sliders",
            16,
            True,
        )
        self.source = glyph(action("음원 열기", w.open_audio, "Mode"), "note")
        w.youtube_button = glyph(action("유튜브 링크", w.open_youtube), "link", 16, True)
        w.theme_button = glyph(action("테마 전환", toggle=True), "moon", 17, True)
        w.theme_button.toggled.connect(w.apply_theme)
        self.show_list = glyph(action("구간 목록", toggle=True), "list", 17, True)
        self.focus = glyph(action("집중 모드", toggle=True), "focus", 17, True)
        self.focus.setToolTip("집중 모드  ·  F11")
        self.focus.setShortcut("F11")
        self.focus.toggled.connect(self.focus_mode)
        for b in (
            self.source,
            w.youtube_button,
            w.player_details_button,
            divider(),
            glyph(action("새 연습", w.new_project), "plus", 17, True),
            glyph(action("연습 열기", w.open_project), "folder", 17, True),
            glyph(action("연습 저장", w.save_project), "save", 17, True),
            divider(),
            self.show_list,
            self.focus,
            w.theme_button,
        ):
            nav.addWidget(b)
        root.addWidget(header)
        self.dock = Transport(w)
        from PySide6.QtGui import QShortcut

        self.all_shortcut = QShortcut("Ctrl+Shift+Space", self)
        self.all_shortcut.activated.connect(w.full_song)
        w.play_button.setFixedSize(44, 44)
        root.addWidget(self.dock)
        self.details = QFrame()
        details = stack(self.details, 8, 3)
        w.song_info = caption("", wrap=True)
        w.range_label = caption("", wrap=True)
        details.addLayout(horizontal(w.song_info, None, w.range_label))
        w.player_details = [self.details]
        self.details.hide()
        root.addWidget(self.details)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setTextVisible(False)
        self.busy.hide()
        root.addWidget(self.busy)
        self.split = QSplitter()
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(1)
        root.addWidget(self.split, 1)
        self.library = Library(w)
        self.split.addWidget(self.library)
        w.practice_scroll = QScrollArea()
        w.practice_scroll.setWidgetResizable(True)
        self.score = Score(w)
        w.practice_scroll.setWidget(self.score)
        self.split.addWidget(w.practice_scroll)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([310, 960])
        self.split.setCollapsible(0, False)
        self.compact = None
        self.cue_count = 0
        self.show_list.toggled.connect(self.switch_library)
        self.show_list.setChecked(False)
        self.switch_library(False)
        self.previous_list = True
        w.saved_label = caption("로컬 자동 저장")
        w.vocal_status = caption("보컬 분석 후 원곡, 보컬, 반주를 전환할 수 있습니다.")
        w.vocal_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        status = w.statusBar()
        status.addWidget(w.vocal_status, 1)
        status.addPermanentWidget(w.saved_label)
        status.setSizeGripEnabled(False)
        self.audio = False
        self.audio_visible(False)

    def theme(self, dark: bool) -> None:
        c = colors(dark)
        self.score.intro_logo.setPixmap(vector("brand", c.accent).pixmap(60, 60))
        self.logo.setPixmap(vector("brand", c.accent).pixmap(26, 26))
        self.dock.speaker.setPixmap(vector("speaker", c.muted).pixmap(17, 17))
        recolor(self, dark)
        self.library.update()
        self.w.segment_list.viewport().update()

    def audio_visible(self, visible: bool) -> None:
        self.audio = visible
        w = self.w
        for control in (self.dock.mixer, w.waveform_choice, w.vocal_button, w.vocal_status):
            control.setVisible(visible)
        self.dock.sync_tracks(w)
        self.dock.trim.setVisible(not self.focus.isChecked() and (visible or bool(w.project.segments)))
        w.timeline.setFixedHeight(90 if visible else 0)
        w.timeline.setFocusPolicy(Qt.FocusPolicy.StrongFocus if visible else Qt.FocusPolicy.NoFocus)
        self.dock.whole.setToolTip("선택을 해제하고 곡 전체로 전환 · Ctrl+Shift+Space")
        self.dock.whole.setText("전체" if self.width() < 940 else "전체 듣기")
        self.score.load_audio.setVisible(not visible)
        self.score.intro_title.setText("가사를 추가하세요" if visible else "어떤 곡을 연습할까요?")
        self.score.intro_hint.setText(
            "원어, 발음, 뜻을 세 줄씩 붙여넣거나 직접 입력하세요."
            if visible
            else "음원을 여기에 끌어놓거나 가사부터 시작하세요."
        )

    def sync_cues(self, count: int) -> None:
        if bool(count) != bool(self.cue_count):
            self.show_list.setChecked(bool(count) and not self.compact and not self.focus.isChecked())
        self.cue_count = count
        self.focus.setEnabled(bool(count) or self.focus.isChecked())
        self.dock.trim.setVisible(not self.focus.isChecked() and (self.audio or bool(count)))

    def focus_mode(self, enabled: bool) -> None:
        if enabled:
            self.previous_list = self.show_list.isChecked()
            self.show_list.setChecked(False)
            if self.w.main_edit_id:
                self.w.set_main_editing(False)
        else:
            self.show_list.setChecked(self.previous_list and not self.compact)
        self.show_list.setEnabled(not enabled)
        if enabled:
            self.w.set_player_expanded(False)
        self.focus.setEnabled(enabled or bool(self.cue_count))
        self.score.focused = enabled
        self.w.lyric_labels["pronunciation"].pixel_size = 52 if enabled else DISPLAY
        self.w.render_lyrics()
        self.dock.trim.setVisible(not enabled and (self.audio or bool(self.w.project.segments)))
        self.w.practice_scroll.verticalScrollBar().setValue(0)

    def switch_library(self, visible: bool) -> None:
        self.library.setVisible(visible)
        self.w.practice_scroll.setVisible(not (self.compact and visible))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = event.size().width()
        compact = width < 1010
        if compact != self.compact:
            initial = self.compact is None
            self.compact = compact
            self.show_list.setChecked(
                not compact and not self.focus.isChecked() and (not initial or bool(self.cue_count))
            )
            self.switch_library(self.show_list.isChecked())
            self.split.setSizes([max(295, min(350, width // 4)), width - 310])
        short = event.size().height() < 770
        self.score.bar.layout().setContentsMargins(12, 5 if short else 12, 12, 5 if short else 12)
        self.score.hint.setVisible(not short)
        self.score.palette_panel.layout().setContentsMargins(
            14, 3 if short else 12, 14, 5 if short else 14
        )
        self.score.palette_panel.layout().setSpacing(4 if short else 8)
        tiny = event.size().height() < 680
        self.w.stage_title.setMaximumHeight(0 if tiny else 16777215)
        self.w.lyric_stage_scroll.widget().layout().setSpacing(2 if tiny else 6 if short else 15)
        self.w.lyric_stage_scroll.widget().layout().setContentsMargins(12, 2, 12, 2)
        self.w.practice_label.setVisible(width > 1110 or compact)

        self.dock.extra.setText("선택 구간 추가" if width >= 1020 else "구간 추가")
        self.dock.whole.setText("전체" if width < 940 else "전체 듣기")
        self.dock.extra.setToolTip("현재 범위로 구간 추가")
        self.dock.speaker.setVisible(width >= 840)
        self.w.volume.setFixedWidth(78 if width >= 880 else 52)
        self.w.duration_label.setVisible(width >= 850)
        self.dock.slash.setVisible(width >= 850)
