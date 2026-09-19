"""SingMark: PySide6 singing practice with local files and YouTube import."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from PySide6.QtCore import Qt, QTimer, QUrl, Signal, QRectF, QEvent, QSettings
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QShortcut, QTextCursor, QTextCharFormat
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPushButton, QScrollArea, QSlider,
    QSplitter, QTextEdit, QVBoxLayout, QWidget, QTabWidget, QGridLayout,
)
from practice import Project, Segment, VocalMark, MARK_KINDS, MARK_GROUPS, format_time, import_lyrics, parse_time, validate_range, marked_html, rebase_marks, utf16_slice
from youtube_dialog import YouTubeDialog
from vocal_widgets import MarkedLyricLine
from waveform import WaveformLoader
from vocal_loader import VocalLoader
from vocal_separation import cached_mr
from themes import theme_color, stylesheet, palette
from segment_list import SegmentList
from free_notes import FreeNotes
from practice import end_fade_gain

ROOT = Path(__file__).resolve().parent
AUTOSAVE = ROOT / ".local" / "last-session.json"
AUDIO_FILTER = "오디오 파일 (*.mp3 *.wav *.m4a *.flac *.ogg *.aac *.wma *.opus *.mp4 *.webm);;모든 파일 (*)"
STYLE = """
QMainWindow, QDialog { background: #f5f4f0; color: #273b30; }
QWidget { font-family: 'Malgun Gothic'; font-size: 12px; color: #273b30; }
QLabel { background: transparent; }
QLabel#Brand { font-size: 22px; font-weight: 700; }
QLabel#Hero { font-size: 24px; font-weight: 700; }
QLabel#Muted { color: #87917e; font-size: 11px; }
QLabel#Eyebrow { color: #8b9b72; font-size: 10px; font-weight: 700; }
QLabel#ContextLyric { color: #939f8b; font-size: 17px; }
QFrame#Card { background: #ffffff; border: 1px solid #e2e7d8; border-radius: 16px; }
QFrame#Song { background: #f4f7eb; border: 1px dashed #cfdcba; border-radius: 10px; }
QFrame#Stage { background: #f8faef; border: none; border-radius: 12px; }
QPushButton { background: #ffffff; border: 1px solid #dbe2d1; border-radius: 8px; padding: 9px 14px; }
QPushButton:hover { background: #edf2e3; border-color: #b8cba1; }
QPushButton:pressed { background: #dce7ca; }
QPushButton:disabled { color: #adb4a3; background: #f0f1ed; border-color: #e6e8e1; }
QPushButton#Primary, QPushButton:checked { color: white; background: #2c5b40; border-color: #2c5b40; }
QPushButton#Primary:hover { background: #3d7050; }
QPushButton#Small { padding: 5px 8px; font-size: 10px; }
QPushButton#Danger { color: #a06c5c; }
QLineEdit, QTextEdit, QComboBox, QDoubleSpinBox { background: #fcfdf9; border: 1px solid #dce3d1; border-radius: 7px; padding: 7px; selection-background-color: #d8e5be; }
QLineEdit:focus, QTextEdit:focus { border-color: #7b9b58; }
QComboBox { min-width: 65px; }
QComboBox QAbstractItemView { background: white; selection-background-color: #e3edce; }
QListWidget { background: transparent; border: none; outline: none; }
QListWidget::item { background: #fbfcf8; border: 1px solid #e1e7d7; border-radius: 10px; padding: 12px; margin-bottom: 8px; }
QListWidget::item:selected { background: #ecf3dc; border: 1px solid #b4c994; color: #304b2a; }
QListWidget::item:hover { background: #f1f5e7; }
QCheckBox { spacing: 6px; color: #758467; }
QCheckBox::indicator { width: 13px; height: 13px; border: 1px solid #b6c6a0; border-radius: 4px; background: white; }
QCheckBox::indicator:checked { background: #557c3e; border-color: #557c3e; }
QSlider::groove:horizontal { background: #e1e7d8; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #719157; border-radius: 2px; }
QSlider::handle:horizontal { background: #356044; width: 12px; margin: -4px 0; border-radius: 6px; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: #f4f5ef; width: 8px; }
QScrollBar::handle:vertical { background: #cbd7ba; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QSplitter::handle { background: transparent; }
QStatusBar { color: #839175; background: #efefe9; font-size: 11px; }
QToolTip { background: #2d4333; color: white; border: none; padding: 6px; }
QTabWidget::pane { border: 1px solid #dce3d1; border-radius: 7px; background: white; }
QTabBar::tab { background: #edf0e6; padding: 7px 11px; margin-right: 3px; border-top-left-radius: 6px; border-top-right-radius: 6px; }
QTabBar::tab:selected { background: #dfeacb; color: #36542c; }
"""


def label(text, name="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    if name:
        widget.setObjectName(name)
    return widget


def button(text, callback=None, name=""):
    widget = QPushButton(text)
    if name:
        widget.setObjectName(name)
    if callback:
        widget.clicked.connect(callback)
    return widget


def row(*widgets):
    layout = QHBoxLayout()
    layout.setSpacing(10)
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget)
    return layout


def card():
    widget = QFrame()
    widget.setObjectName("Card")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(23,21,23,19)
    layout.setSpacing(11)
    return widget,layout


class Timeline(QWidget):
    seek = Signal(int)

    def __init__(self):
        super().__init__()
        self.duration = self.position = self.start = self.end = 0
        self.peaks = []
        self._wave_columns_key = None
        self._wave_columns = []
        self.waveform_status = ""
        self.dark = False
        self.setMinimumHeight(82)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("노래 타임라인")
        self.setToolTip("클릭 또는 드래그로 이동 · 방향키로 1초 이동")

    def paintEvent(self,event):
        def color(value):
            return QColor(theme_color(value,self.dark))
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()-16
        x,y,height = 8,10,43
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color("#f1f4e9"))
        p.drawRoundedRect(QRectF(x,y,width,height),7,7)
        p.setFont(QFont("Malgun Gothic",8))
        if not self.duration:
            p.setPen(color("#9ca68e"))
            p.drawText(QRectF(x,y,width,height),Qt.AlignmentFlag.AlignCenter,"노래를 불러오면 구간을 선택할 수 있어요")
            return
        left = x+min(self.start,self.duration)/self.duration*width
        right = x+min(self.end,self.duration)/self.duration*width
        p.setBrush(color("#dbe9bf"))
        p.drawRoundedRect(QRectF(left,y,max(0,right-left),height),5,5)
        if self.peaks:
            p.setPen(QPen(color("#719157"),1))
            columns = max(1,int(width))
            count = len(self.peaks)
            key = (id(self.peaks),columns)
            if self._wave_columns_key != key:
                self._wave_columns = [max(self.peaks[c*count//columns:max(c*count//columns+1,(c+1)*count//columns)],default=0) for c in range(columns)]
                self._wave_columns_key = key
            for column,peak in enumerate(self._wave_columns):
                extent = min(1,peak)*(height/2-3)
                p.drawLine(int(x+column),int(y+height/2-extent),int(x+column),int(y+height/2+extent))
        elif self.waveform_status:
            p.setPen(color("#87917e"))
            p.drawText(QRectF(x,y,width,height),Qt.AlignmentFlag.AlignCenter,self.waveform_status)
        for i in range(11):
            tick = x+width*i/10
            p.setPen(QPen(color("#b9c7a4"),1))
            p.drawLine(int(tick),y+height-7,int(tick),y+height)
            p.setPen(color("#8e9a7f"))
            if i%2 == 0:
                text = format_time(round(self.duration*i/10)).split(".")[0]
                label_x = max(0,min(self.width()-48,tick-24))
                p.drawText(QRectF(label_x,59,48,18),Qt.AlignmentFlag.AlignCenter,text)
        pointer = x+self.position/self.duration*width
        p.setPen(QPen(color("#2f6443"),2))
        p.drawLine(int(pointer),y-3,int(pointer),y+height+3)
        p.setBrush(color("#2f6443"))
        p.drawEllipse(QRectF(pointer-3,y-4,6,6))

    def mousePressEvent(self,event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.move_to(event.position().x())

    def mouseMoveEvent(self,event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.move_to(event.position().x())

    def move_to(self,x):
        if self.duration:
            self.seek.emit(round(max(0,min(1,(x-8)/max(1,self.width()-16)))*self.duration))

    def keyPressEvent(self,event):
        if event.key() in (Qt.Key.Key_Left,Qt.Key.Key_Right):
            step = 1000 if event.key() == Qt.Key.Key_Right else -1000
            self.seek.emit(max(0,min(self.duration,self.position+step)))
        else:
            super().keyPressEvent(event)


class SegmentDialog(QDialog):
    def __init__(self,parent,segment,duration,range_validator=None):
        super().__init__(parent)
        self.setWindowTitle("연습 구간 편집")
        self.setMinimumWidth(650)
        self.segment,self.duration = segment,duration
        self.range_validator = range_validator
        self.result_segment = None
        self.marks = [VocalMark(m.line,m.start,m.end,m.kind,m.note) for m in segment.marks]
        self.free_notes = segment.free_notes
        self.active_line = "pronunciation"
        self.previous_text = {}
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        scroll.setWidget(body)
        outer.addWidget(scroll)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(27,23,27,23)
        layout.setSpacing(13)
        layout.addWidget(label("VERSE EDITOR","Eyebrow"))
        layout.addWidget(label("연습할 한 소절","Brand"))
        form = QFormLayout()
        form.setSpacing(12)
        self.title_edit = QLineEdit(segment.title)
        self.start_edit,self.end_edit = QLineEdit(format_time(segment.start)),QLineEdit(format_time(segment.end))
        form.addRow("구간 이름",self.title_edit)
        times = QWidget()
        times.setLayout(row(self.start_edit,label("—"),self.end_edit))
        times.layout().setContentsMargins(0,0,0,0)
        form.addRow("시작 / 끝",times)
        self.editors = {}
        for key,title,hint in (("original","원어","노래의 원문을 입력하세요"),("pronunciation","발음","읽기 편한 발음으로 적어주세요"),("meaning","한국어 뜻","이 소절의 의미를 적어주세요")):
            editor = QTextEdit()
            editor.setAcceptRichText(False)
            editor.setPlainText(getattr(segment,key))
            editor.setPlaceholderText(hint)
            editor.setFixedHeight(57)
            self.editors[key] = editor
            editor.setProperty("lyric_line",key)
            editor.installEventFilter(self)
            self.previous_text[key] = getattr(segment,key)
            editor.cursorPositionChanged.connect(lambda k=key:self.remember_selection(k))
            editor.textChanged.connect(lambda k=key:self.text_changed(k))
            form.addRow(title,editor)
        layout.addLayout(form)
        layout.addWidget(label("보컬 마킹 · 가사 위치를 클릭하거나 구절을 드래그한 뒤 아래 기호 버튼을 누르세요.","Muted",True))
        self.mark_note = QLineEdit()
        self.mark_note.setPlaceholderText("표시 메모 / 교정 발음 (선택) · 예: 있-어 → 이-써")
        layout.addWidget(self.mark_note)
        self.mark_tabs = QTabWidget()
        self.mark_buttons = {}
        for group,keys in MARK_GROUPS.items():
            tab = QWidget()
            grid = QGridLayout(tab)
            grid.setContentsMargins(8,8,8,8)
            grid.setSpacing(5)
            for index,key in enumerate(keys):
                title,symbol,color = MARK_KINDS[key]
                mark_button = button(f"{symbol}  {title}",lambda checked=False,k=key:self.add_mark(k),"Small")
                mark_button.setToolTip(f"선택한 가사 또는 커서 위치에 {title} 표시")
                mark_button.setStyleSheet(f"QPushButton {{ background:{color}; color:#273b30; }}")
                self.mark_buttons[key] = mark_button
                grid.addWidget(mark_button,index//4,index%4)
            self.mark_tabs.addTab(tab,group)
        layout.addWidget(self.mark_tabs)
        self.mark_list = QListWidget()
        self.mark_list.setFixedHeight(86)
        self.mark_list.setStyleSheet("QListWidget::item { padding:5px; margin-bottom:3px; }")
        self.mark_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.mark_list.itemClicked.connect(self.focus_mark)
        layout.addWidget(self.mark_list)
        layout.addLayout(row(label("색칠된 부분에 표시가 적용됩니다.","Muted"),None,button("선택 표시 삭제",self.remove_mark,"Small")))
        self.directing_note = QLineEdit(segment.directing_note)
        self.directing_note.setPlaceholderText("구간 디렉팅 노트 · 예: 끝음을 가볍게, 다음 소절에서 두성으로 전환")
        layout.addWidget(self.directing_note)
        self.error = label("",wrap=True)
        self.error.setStyleSheet("color:#af604c;")
        layout.addWidget(self.error)
        actions = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        actions.button(QDialogButtonBox.StandardButton.Save).setText("구간 저장")
        actions.button(QDialogButtonBox.StandardButton.Save).setObjectName("Primary")
        actions.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        actions.accepted.connect(self.commit)
        actions.rejected.connect(self.reject)
        layout.addWidget(actions)
        self.refresh_marks()
        screen = QApplication.primaryScreen()
        self.resize(700,min(900,screen.availableGeometry().height()-70 if screen else 850))

    def eventFilter(self,watched,event):
        if event.type() == QEvent.Type.FocusIn and watched.property("lyric_line"):
            self.active_line = watched.property("lyric_line")
        return super().eventFilter(watched,event)

    def remember_selection(self,key):
        self.active_line = key

    def text_changed(self,key):
        new = self.editors[key].toPlainText()
        self.marks = rebase_marks(self.marks,key,self.previous_text[key],new)
        self.previous_text[key] = new
        self.refresh_marks()

    def add_mark(self,kind):
        cursor = self.editors[self.active_line].textCursor()
        if not self.editors[self.active_line].toPlainText():
            self.error.setText("먼저 원어 또는 발음 가사를 입력하고 표시할 위치를 선택하세요.")
            return
        if len(self.marks) >= 2000:
            self.error.setText("한 구간에 최대 2,000개 표시까지 지원합니다.")
            return
        mark = VocalMark(self.active_line,cursor.selectionStart(),cursor.selectionEnd(),kind,self.mark_note.text().strip())
        if any((m.line,m.start,m.end,m.kind)==(mark.line,mark.start,mark.end,mark.kind) for m in self.marks):
            self.error.setText("같은 위치에 같은 표시가 이미 있습니다.")
            return
        self.marks.append(mark)
        self.mark_note.clear()
        self.error.clear()
        self.refresh_marks()

    def refresh_marks(self):
        self.mark_list.clear()
        for m in self.marks:
            name,symbol,color = MARK_KINDS[m.kind]
            excerpt = utf16_slice(self.editors[m.line].toPlainText(),m.start,m.end).replace("\n"," ") or "커서 위치"
            line_name = {"original":"원어","pronunciation":"발음","meaning":"뜻"}[m.line]
            self.mark_list.addItem(f"{symbol} {name} · {line_name} “{excerpt}”"+(f" · {m.note}" if m.note else ""))
        for key,editor in self.editors.items():
            selections = []
            for m in self.marks:
                if m.line != key:
                    continue
                selection = QTextEdit.ExtraSelection()
                selection.cursor = QTextCursor(editor.document())
                selection.cursor.setPosition(m.start)
                selection.cursor.setPosition(m.end,QTextCursor.MoveMode.KeepAnchor)
                selection.format.setBackground(QColor(MARK_KINDS[m.kind][2]))
                selection.format.setForeground(QColor("#273b30"))
                selection.format.setFontUnderline(True)
                selection.format.setToolTip(MARK_KINDS[m.kind][0]+(f": {m.note}" if m.note else ""))
                selections.append(selection)
            editor.setExtraSelections(selections)

    def focus_mark(self,item):
        index = self.mark_list.row(item)
        if not 0 <= index < len(self.marks):
            return
        mark = self.marks[index]
        editor = self.editors[mark.line]
        cursor = editor.textCursor()
        cursor.setPosition(mark.start)
        cursor.setPosition(mark.end,QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        editor.setFocus()

    def remove_mark(self):
        index = self.mark_list.currentRow()
        if 0 <= index < len(self.marks):
            self.marks.pop(index)
            self.refresh_marks()

    def commit(self):
        try:
            start,end = parse_time(self.start_edit.text()),parse_time(self.end_edit.text())
            if self.range_validator:
                self.range_validator(start,end)
            else:
                validate_range(start,end,self.duration)
            self.result_segment = Segment(self.title_edit.text().strip() or "이름 없는 구간",start,end,
                **{k:v.toPlainText() for k,v in self.editors.items()},id=self.segment.id,
                marks=self.marks,directing_note=self.directing_note.text().strip(),free_notes=self.free_notes)
            self.accept()
        except ValueError as error:
            self.error.setText(str(error))


class BulkDialog(QDialog):
    def __init__(self,parent,start,duration,offset):
        super().__init__(parent)
        self.setWindowTitle("가사 한 번에 넣기")
        self.setMinimumWidth(540)
        self.duration,self.offset = duration,offset
        self.segments = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(25,25,25,25)
        layout.setSpacing(15)
        layout.addWidget(label("가사 한 번에 넣기","Brand"))
        layout.addWidget(label("한 줄에 원어 | 발음 | 한국어 뜻을 입력하세요.\n또는 세 줄씩 쓰고 소절 사이를 빈 줄로 구분하세요.","Muted",True))
        self.text = QTextEdit()
        self.text.setAcceptRichText(False)
        self.text.setPlaceholderText("Hello, my friend | 헬로 마이 프렌드 | 안녕, 나의 친구\nSing with me | 싱 위드 미 | 나와 함께 노래해")
        self.text.setMinimumHeight(210)
        layout.addWidget(self.text)
        self.start_edit = QLineEdit(format_time(start))
        self.length_edit = QDoubleSpinBox()
        self.length_edit.setRange(0.1,3600)
        self.length_edit.setValue(10)
        self.length_edit.setSuffix(" 초")
        layout.addLayout(row(label("시작"),self.start_edit,label("소절당 길이"),self.length_edit))
        layout.addWidget(label("기존 구간에 추가됩니다. 시간은 소절당 길이로 임시 배정하며,\n노래 길이를 넘어도 가사는 가져옵니다. 재생하며 실제 시간에 맞춰 조정하세요.","Muted",True))
        self.error = label("",wrap=True)
        self.error.setStyleSheet("color:#af604c;")
        layout.addWidget(self.error)
        layout.addLayout(row(None,button("취소",self.reject),button("가사 추가",self.commit,"Primary")))

    def commit(self):
        try:
            self.segments = import_lyrics(self.text.toPlainText(),parse_time(self.start_edit.text()),round(self.length_edit.value()*1000),self.duration,self.offset)
            self.accept()
        except ValueError as error:
            self.error.setText(str(error))


class PracticeWindow(QMainWindow):
    def __init__(self,autosave: Path | None = AUTOSAVE,restore=True,auto_separate=True):
        super().__init__()
        self.setWindowTitle("SingMark (싱마크)")
        self.resize(1220,900)
        self.setMinimumSize(900,720)
        self.setAcceptDrops(True)
        self.autosave_path = autosave
        self.ui_settings = QSettings(str(autosave.parent/"ui-settings.ini"),QSettings.Format.IniFormat) if autosave else None
        self.dark = self.ui_settings.value("dark",False,type=bool) if self.ui_settings else False
        try:
            self.initial_volume = max(0,min(100,int(self.ui_settings.value("volume",10)))) if self.ui_settings else 10
        except (TypeError,ValueError):
            self.initial_volume = 10
        self.project = Project()
        self.time_undo = []
        self.time_redo = []
        self.project_path = None
        self.duration = self.range_start = self.range_end = 0
        self.loop_count = 0
        self._enforcing = False
        self._display_id = None
        self._follow_playback = False
        self.main_edit_id = None
        self.main_active_line = "pronunciation"
        self.auto_separate = auto_separate
        self.vocal_path = ""
        self.mr_path = ""
        self._audio_switch = None
        self._preserve_duration = False
        self._switch_loading_seen = False
        self._switch_resume_scheduled = False
        self.player = QMediaPlayer(self)
        self.output = QAudioOutput(self)
        self.output.setVolume(self.initial_volume/100)
        self.player.setAudioOutput(self.output)
        self.build_ui()
        self.waveform = WaveformLoader(self)
        self.waveform.ready.connect(self.waveform_ready)
        self.waveform.status.connect(self.waveform_status_changed)
        self.vocal_loader = VocalLoader(ROOT/".local"/"vocals",self)
        self.vocal_loader.ready.connect(self.vocals_ready)
        self.vocal_loader.status.connect(self.vocal_status.setText)
        self.vocal_loader.busy.connect(self.vocal_busy_changed)
        self.player.durationChanged.connect(self.duration_changed)
        self.player.positionChanged.connect(self.position_changed)
        self.player.playbackStateChanged.connect(self.playback_changed)
        self.player.mediaStatusChanged.connect(self.media_status_changed)
        self.player.errorOccurred.connect(self.media_error)
        self.loop_timer = QTimer(self)
        self.loop_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.loop_timer.setInterval(10)
        self.loop_timer.timeout.connect(self.enforce_range)
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(350)
        self.save_timer.timeout.connect(self.save_session)
        self.space_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space),self)
        self.space_shortcut.activated.connect(self.space_pressed)
        self.open_shortcut = QShortcut(QKeySequence.StandardKey.Open,self)
        self.open_shortcut.activated.connect(self.open_audio)
        self.save_shortcut = QShortcut(QKeySequence.StandardKey.Save,self)
        self.save_shortcut.activated.connect(self.save_project)
        self.undo_shortcut = QShortcut(QKeySequence.StandardKey.Undo,self)
        self.undo_shortcut.activated.connect(lambda:self.undo_time_or_notes(False))
        self.redo_shortcut = QShortcut(QKeySequence("Ctrl+Y"),self)
        self.redo_shortcut.activated.connect(lambda:self.undo_time_or_notes(True))
        self.start_edit.installEventFilter(self)
        self.end_edit.installEventFilter(self)
        self.render_project()
        if restore and autosave and autosave.exists():
            try:
                restored_project = Project.load(autosave)
                saved_path = self.ui_settings.value("project_path", "", type=str) if self.ui_settings else ""
                self.project_path = Path(saved_path) if saved_path else None
                self.apply_project(restored_project)
            except (OSError,ValueError,TypeError) as error:
                self.notify(f"지난 연습을 복원하지 못했습니다: {error}")
        self.apply_theme(self.dark)

    def apply_theme(self,dark):
        self.dark = bool(dark)
        application = QApplication.instance()
        application.setPalette(palette(self.dark,application.style().standardPalette()))
        application.setStyleSheet(stylesheet(STYLE,self.dark))
        self.theme_button.blockSignals(True)
        self.theme_button.setChecked(self.dark)
        self.theme_button.blockSignals(False)
        self.timeline.dark = self.dark
        self.timeline.update()
        self.directing_label.setStyleSheet(f"color:{theme_color('#7b7355',self.dark)};font-size:12px;")
        for line in self.lyric_labels.values():
            line.set_theme(self.dark)
        self.render_lyrics()
        if self.ui_settings:
            self.ui_settings.setValue("dark",self.dark)
            self.ui_settings.sync()

    def build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(30,22,30,13)
        root.setSpacing(12)
        root.addLayout(row(label("♪  SingMark (싱마크)","Brand"),label("나만의 노래 연습실","Muted"),None,label("●  내 컴퓨터에서만","Muted")))
        heading = QHBoxLayout()
        self.project_heading = label("", "Hero", True)
        self.project_heading.setMinimumWidth(0)
        heading.addWidget(self.project_heading,1)
        heading.addStretch()
        self.theme_button = button("다크 모드")
        self.theme_button.setCheckable(True)
        self.theme_button.toggled.connect(self.apply_theme)
        heading.addWidget(self.theme_button)
        heading.addWidget(button("새 연습",self.new_project))
        heading.addWidget(button("연습 열기",self.open_project))
        heading.addWidget(button("연습 저장",self.save_project))
        root.addLayout(heading)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        root.addWidget(splitter,1)
        left = QWidget()
        left.setMinimumWidth(500)
        self.practice_scroll = QScrollArea()
        self.practice_scroll.setWidgetResizable(True)
        self.practice_scroll.setWidget(left)
        column = QVBoxLayout(left)
        column.setContentsMargins(0,0,10,0)
        column.setSpacing(18)
        splitter.addWidget(self.practice_scroll)
        player_card,layout = card()
        self.player_details = []
        self.player_expanded = True
        self.player_details_button = button("노래 정보 접기",lambda:self.set_player_expanded(not self.player_expanded),"Small")
        layout.addLayout(row(label("01   노래 / 구간 재생"),None,self.player_details_button))
        song = QFrame()
        song.setObjectName("Song")
        song_row = QHBoxLayout(song)
        song_row.setContentsMargins(16,13,16,13)
        icon = label("♫")
        icon.setStyleSheet("font-size:28px;color:#6f8e4f;")
        song_row.addWidget(icon)
        song_labels = QVBoxLayout()
        self.song_name = label("연습할 노래를 넣어주세요",wrap=True)
        self.song_name.setStyleSheet("font-weight:700;")
        self.song_info = label("파일 선택 또는 오디오 파일을 창에 끌어놓기","Muted",True)
        song_labels.addWidget(self.song_name)
        song_labels.addWidget(self.song_info)
        song_row.addLayout(song_labels,1)
        song_row.addWidget(button("파일 선택",self.open_audio))
        self.youtube_button = button("유튜브 링크",self.open_youtube)
        song_row.addWidget(self.youtube_button)
        layout.addWidget(song)
        self.player_details.append(song)
        self.timeline = Timeline()
        self.timeline.seek.connect(self.seek)
        layout.addWidget(self.timeline)

        self.waveform_choice = QComboBox()
        self.waveform_choice.addItems(["원곡 파형","보컬 파형"])
        self.waveform_choice.setAccessibleName("파형 종류")
        self.waveform_choice.currentIndexChanged.connect(self.change_waveform)
        self.listen_choice = QComboBox()
        self.listen_choice.addItems(["원곡 듣기","보컬만 듣기","MR 듣기 (반주)"])
        self.listen_choice.setAccessibleName("재생 음원")
        self.listen_choice.currentIndexChanged.connect(self.change_listening)
        self.waveform_choice.setEnabled(False)
        self.listen_choice.setEnabled(False)
        self.vocal_button = button("보컬 분석",self.analyze_vocals,"Small")
        self.vocal_button.setEnabled(False)
        layout.addLayout(row(self.waveform_choice,self.listen_choice,None,self.vocal_button))
        self.vocal_status = label("보컬을 분리하면 노래하는 부분이 더 잘 보여요","Muted",True)
        layout.addWidget(self.vocal_status)

        self.current_label = label("0:00.00","Muted")
        self.duration_label = label("0:00.00","Muted")
        time_row = row(self.current_label,None,self.duration_label)
        layout.addLayout(time_row)
        self.player_details.append(time_row)
        self.play_button = button("▶  재생",self.toggle_play,"Primary")
        self.play_button.setMinimumWidth(118)
        self.play_button.setEnabled(False)
        self.speed_combo = QComboBox()
        self.speed_combo.setAccessibleName("재생 속도")
        for speed in (0.5,0.65,0.75,0.85,1.0,1.1,1.25):
            self.speed_combo.addItem(f"{speed:g}×",speed)
        self.speed_combo.setCurrentIndex(4)
        self.speed_combo.currentIndexChanged.connect(self.speed_changed)
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0,100)
        self.volume.setValue(self.initial_volume)
        self.volume.setMaximumWidth(80)
        self.volume.setAccessibleName("볼륨")
        self.volume.valueChanged.connect(self.volume_changed)
        self.volume.setToolTip(f"음량 {self.initial_volume}%")
        self.volume_label = label(f"{self.initial_volume}%","Muted")
        self.volume_label.setMinimumWidth(33)
        layout.addLayout(row(button("↶",self.restart),self.play_button,button("↦",self.next_segment),None,label("속도","Muted"),self.speed_combo,label("음량","Muted"),self.volume,self.volume_label))
        self.start_edit = QLineEdit("0:00.00")
        self.end_edit = QLineEdit("0:00.00")
        for edit,name in ((self.start_edit,"구간 시작 시간"),(self.end_edit,"구간 끝 시간")):
            edit.setMaximumWidth(95)
            edit.setAccessibleName(name)
            edit.editingFinished.connect(self.commit_range)
        self.loop_button = button("구간 반복",name="Small")
        self.loop_button.setCheckable(True)
        self.loop_button.setChecked(False)
        self.loop_button.setToolTip("직접 켠 경우에만 선택한 구간을 반복합니다 · 끝 0.3초 페이드아웃")
        self.loop_button.toggled.connect(self.loop_changed)
        self.mark_start_button = button("현재",self.mark_start,"Small")
        self.mark_start_button.setAccessibleName("시작 시간을 현재 재생 위치로 설정")
        self.mark_end_button = button("현재",self.mark_end,"Small")
        self.mark_end_button.setAccessibleName("끝 시간을 현재 재생 위치로 설정")
        self.timing_button = button("시간 맞추기",name="Small")
        self.timing_button.setCheckable(True)
        self.timing_button.setToolTip("재생 위치를 유지하며 수정할 소절을 선택합니다. 시작·끝의 현재 버튼으로 시간을 맞추세요.")
        self.timing_button.toggled.connect(self.timing_changed)
        layout.addLayout(row(label("시작","Muted"),self.start_edit,self.mark_start_button,label("끝","Muted"),self.end_edit,self.mark_end_button,self.timing_button,None,self.loop_button))
        self.range_feedback = label("",wrap=True)
        self.range_feedback.hide()
        layout.addWidget(self.range_feedback)
        self.range_label = label("노래를 불러온 뒤 연습 구간을 지정하세요.","Muted")
        range_summary = row(self.range_label,None,button("전체 듣기",self.full_song,"Small"),button("+ 이 구간 추가",lambda:self.add_segment(True),"Small"))
        layout.addLayout(range_summary)
        self.player_details.append(range_summary)
        column.addWidget(player_card)
        lyrics,lyric_layout = card()
        self.only_button = button("발음만 보기")
        self.only_button.setCheckable(True)
        self.only_button.clicked.connect(self.only_pronunciation)
        self.free_button = button("자유 노트")
        self.free_button.setCheckable(True)
        self.free_button.setChecked(True)
        self.free_button.setToolTip("끄면 기존 기호 마킹을 편집할 수 있어요")
        self.free_button.toggled.connect(lambda:self.render_lyrics())
        self.main_edit_button = button("가사 수정")
        self.main_edit_button.setCheckable(True)
        self.main_edit_button.toggled.connect(self.set_main_editing)
        lyric_layout.addLayout(row(label("02   따라 부르기"),None,self.free_button,self.main_edit_button,self.only_button))
        self.line_checks = {}
        checks = QHBoxLayout()
        for key,title in (("original","원어"),("pronunciation","발음"),("meaning","한국어 뜻")):
            check = QCheckBox(title)
            check.setChecked(True)
            check.toggled.connect(lambda checked,k=key:self.line_changed(k,checked))
            self.line_checks[key] = check
            checks.addWidget(check)
        checks.addStretch()
        lyric_layout.addLayout(checks)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        stage = QFrame()
        stage.setObjectName("Stage")
        stage_layout = QVBoxLayout(stage)
        stage_layout.setContentsMargins(25,22,25,22)
        stage_layout.setSpacing(15)
        stage_layout.addStretch()
        self.stage_title = label("YOUR NEXT FAVORITE VERSE","Eyebrow",True)
        self.stage_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        stage_layout.addWidget(self.stage_title)
        self.previous_lyric = label("","ContextLyric",True)
        self.previous_lyric.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.previous_lyric.setAccessibleName("이전 소절 발음")
        stage_layout.addWidget(self.previous_lyric)
        self.lyric_labels = {}
        for key,size,color in (("original",18,"#7e8b71"),("pronunciation",26,"#31583b"),("meaning",13,"#8b957f")):
            text = MarkedLyricLine(key,size,color)
            text.location_changed.connect(self.main_lyric_location_changed)
            text.lyric_edited.connect(self.main_lyric_edited)
            stage_layout.addWidget(text)
            self.lyric_labels[key] = text
        self.next_lyric = label("","ContextLyric",True)
        self.next_lyric.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.next_lyric.setAccessibleName("다음 소절 발음")
        stage_layout.addWidget(self.next_lyric)
        self.directing_label = label("",wrap=True)
        self.directing_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.directing_label.setStyleSheet("color:#7b7355;font-size:12px;")
        stage_layout.addWidget(self.directing_label)
        stage_layout.addStretch()
        scroll.setWidget(stage)
        scroll.setMinimumHeight(220)
        self.lyric_stage_scroll = scroll
        lyric_layout.addWidget(scroll,1)
        self.free_panel = QWidget()
        free_layout = QVBoxLayout(self.free_panel)
        free_layout.setContentsMargins(0,0,0,0)
        tools_row = QHBoxLayout()
        self.free_canvas = FreeNotes()
        self.free_canvas.interaction.connect(self.player.pause)
        self.free_canvas.edited.connect(self.free_notes_edited)
        self.free_tools = {}
        for key,title in (("move","이동"),("pen","펜"),("ellipse","동그라미"),("line","직선"),("arrow","화살표"),("text","텍스트")):
            tool_button = button(title,lambda checked=False,k=key:self.choose_note_tool(k),"Small")
            tool_button.setCheckable(True)
            tool_button.setChecked(key == "pen")
            self.free_tools[key] = tool_button
            tools_row.addWidget(tool_button)
        free_layout.addLayout(tools_row)
        self.note_colors = QComboBox()
        for title,color in (("빨강","#e07766"),("파랑","#719dcc"),("초록","#79ae83"),("보라","#b58ad3"),("황토","#b99a4e")):
            self.note_colors.addItem(title,color)
        self.note_colors.currentIndexChanged.connect(lambda:self.set_note_options())
        self.note_width = QComboBox()
        for width in (2,3,5,8):
            self.note_width.addItem(f"{width}px",width)
        self.note_width.setCurrentIndex(1)
        self.note_width.currentIndexChanged.connect(lambda:self.set_note_options())
        self.note_text_size = QComboBox()
        for size in (16,23,32,44):
            self.note_text_size.addItem(f"{size}px",size)
        self.note_text_size.setCurrentIndex(1)
        self.note_text_size.currentIndexChanged.connect(lambda:self.set_note_options())
        self.note_undo = button("되돌리기",self.free_canvas.undo,"Small")
        self.note_redo = button("다시 실행",self.free_canvas.redo,"Small")
        self.free_canvas.history_changed.connect(lambda undo,redo:(self.note_undo.setEnabled(undo),self.note_redo.setEnabled(redo)))
        free_layout.addLayout(row(self.note_colors,label("선"),self.note_width,label("글자"),self.note_text_size,None,self.note_undo,self.note_redo))
        free_layout.addWidget(self.free_canvas)
        free_layout.addWidget(label("우클릭한 채 쓱 지우기 · 이동 도구로 옮기기/더블클릭 수정 · Del 삭제","Muted",True))
        lyric_layout.addWidget(self.free_panel)
        self.main_mark_hint = label("가사 위치를 클릭하거나 구절을 드래그한 뒤 기호를 누르세요.","Muted",True)
        lyric_layout.addWidget(self.main_mark_hint)
        self.main_mark_note = QLineEdit()
        self.main_mark_note.setPlaceholderText("표시 메모 / 교정 발음 (선택) · 예: 있-어 → 이-써")
        lyric_layout.addWidget(self.main_mark_note)
        self.main_mark_tabs = QTabWidget()
        self.main_mark_buttons = {}
        for group,keys in MARK_GROUPS.items():
            tab = QWidget()
            grid = QGridLayout(tab)
            grid.setContentsMargins(6,6,6,6)
            grid.setSpacing(4)
            for i,key in enumerate(keys):
                name,symbol,color = MARK_KINDS[key]
                mark_button = button(f"{symbol}  {name}",lambda checked=False,k=key:self.add_main_mark(k),"Small")
                mark_button.setStyleSheet(f"QPushButton {{ background:{color}; color:#273b30; }}")
                mark_button.setToolTip(f"현재 가사 위치에 {name} 표시")
                self.main_mark_buttons[key] = mark_button
                grid.addWidget(mark_button,i//4,i%4)
            self.main_mark_tabs.addTab(tab,group)
        lyric_layout.addWidget(self.main_mark_tabs)
        self.main_mark_list = QComboBox()
        self.main_mark_list.setMinimumWidth(120)
        self.main_mark_list.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.main_mark_list.setMinimumContentsLength(10)
        self.main_mark_list.setAccessibleName("현재 구간의 보컬 표시 목록")
        self.main_mark_delete = button("표시 삭제",self.remove_main_mark,"Small")
        mark_actions = row(label("적용한 표시","Muted"),self.main_mark_list,self.main_mark_delete)
        self.legacy_mark_actions = mark_actions
        mark_actions.setStretch(1,1)
        lyric_layout.addLayout(mark_actions)
        self.practice_label = label("나만의 속도로 연습하세요","Muted")
        lyric_layout.addLayout(row(self.practice_label,None,label("Space  재생 / 일시정지","Muted")))
        column.addWidget(lyrics,1)
        sidebar,sidebar_layout = card()
        sidebar.setMinimumWidth(300)
        self.count_label = label("0","Eyebrow")
        sidebar_layout.addLayout(row(label("03   연습 구간"),None,self.count_label))
        sidebar_layout.addWidget(label("가사를 나누면 연습이 가벼워져요.","Muted"))
        self.add_segment_button = button("+ 구간 추가",lambda:self.add_segment(False),"Primary")
        sidebar_layout.addLayout(row(self.add_segment_button,button("가사 붙여넣기",self.bulk_import)))
        self.insertion_hint = label("카드 사이를 클릭하면 그 위치에 구간을 추가해요","Muted",True)
        sidebar_layout.addWidget(self.insertion_hint)
        self.empty_label = label("아직 비어 있는 연습 목록\n\n좋아하는 한 소절부터 시작해보세요.\n원어 · 발음 · 한국어 뜻을 넣을 수 있어요.","Muted",True)
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sidebar_layout.addWidget(self.empty_label)
        self.segment_list = SegmentList()
        self.segment_list.insertion_changed.connect(self.insertion_changed)
        self.segment_list.setWordWrap(True)
        self.segment_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.segment_list.setSpacing(2)
        self.segment_list.setAccessibleName("연습 구간 목록")
        self.segment_list.itemClicked.connect(lambda item:self.navigate_to_segment(item.data(Qt.ItemDataRole.UserRole)))
        self.segment_list.itemActivated.connect(lambda item:self.navigate_to_segment(item.data(Qt.ItemDataRole.UserRole)))
        sidebar_layout.addWidget(self.segment_list,1)
        self.edit_button = button("마킹 편집",self.edit_segment)
        self.delete_button = button("삭제",self.delete_segment,"Danger")
        sidebar_layout.addLayout(row(self.edit_button,self.delete_button,button("여기서 재생",self.navigate_selected)))
        sidebar_layout.addWidget(label("클릭: 해당 소절부터 계속 재생 · 반복은 직접 켜기","Muted",True))
        self.saved_label = label("●  가사와 구간은 자동 저장됩니다","Muted",True)
        sidebar_layout.addWidget(self.saved_label)
        splitter.addWidget(sidebar)
        splitter.setSizes([780,350])
        root.addLayout(row(label("작은 반복이 만드는, 큰 변화.","Muted"),None,label("파일·가사는 로컬 저장  ·  외부 음원·모델 다운로드는 인터넷 사용","Muted")))
        self.statusBar().showMessage("노래를 불러와 첫 구간을 만들어보세요.")

    def notify(self,text):
        self.statusBar().showMessage(text,10000)

    def set_player_expanded(self,expanded):
        self.player_expanded = expanded
        self.player_details_button.setText("노래 정보 접기" if expanded else "노래 정보 펼치기")
        for item in self.player_details:
            if isinstance(item,QWidget):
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
                self.ui_settings.setValue("project_path",str(self.project_path) if self.project_path else "")
            self.saved_label.setText("●  이 컴퓨터에 자동 저장됨")
        except OSError as error:
            self.saved_label.setText("자동 저장 실패 · 연습 저장을 사용하세요")
            self.notify(f"자동 저장 실패: {error}")

    def render_project(self):
        self.update_project_heading()
        self.segment_list.blockSignals(True)
        fingerprint = [(s.id,s.title,s.start,s.end,s.pronunciation,s.original,len(s.marks)) for s in self.project.segments]
        if fingerprint != getattr(self,"_list_fingerprint",None):
            self._list_fingerprint = fingerprint
            self.segment_list.clear()
            for i,segment in enumerate(self.project.segments):
                preview = segment.pronunciation or segment.original or "가사를 입력해보세요"
                marked = f"  ·  표시 {len(segment.marks)}" if segment.marks else ""
                item = QListWidgetItem(f"{i+1:02}   {segment.title}\n{format_time(segment.start)} — {format_time(segment.end)}{marked}\n{preview[:180]}")
                item.setData(Qt.ItemDataRole.UserRole,segment.id)
                self.segment_list.addItem(item)
        selected_row = next((i for i,s in enumerate(self.project.segments) if s.id == self.project.selected_id),-1)
        self.segment_list.setCurrentRow(selected_row)
        self.segment_list.blockSignals(False)
        self.empty_label.setVisible(not self.project.segments)
        self.count_label.setText(str(len(self.project.segments)))
        self.edit_button.setEnabled(self.project.selected() is not None)
        self.delete_button.setEnabled(self.project.selected() is not None)
        self.loop_button.blockSignals(True)
        self.loop_button.setChecked(self.project.loop)
        self.loop_button.blockSignals(False)
        self.speed_combo.blockSignals(True)
        self.speed_combo.setCurrentIndex(self.speed_combo.findData(self.project.speed))
        self.speed_combo.blockSignals(False)
        self.apply_playback_speed()
        self.render_range()
        self.render_lyrics()

    def render_range(self):
        self.start_edit.setText(format_time(self.range_start))
        self.end_edit.setText(format_time(self.range_end))
        self.timeline.start,self.timeline.end = self.range_start,self.range_end
        self.timeline.update()
        if self.range_end > self.range_start:
            self.range_label.setText(f"{(self.range_end-self.range_start)/1000:.1f}초 선택 구간"+(" · 반복 / 0.3초 페이드" if self.project.loop else " · 반복 꺼짐 / 계속 재생"))
        else:
            self.range_label.setText("노래를 불러온 뒤 연습 구간을 지정하세요.")

    def active_lyric(self):
        if self.main_edit_id:
            return next((s for s in self.project.segments if s.id == self.main_edit_id),None)
        selected = self.project.selected()
        if selected and (self.project.loop or not self._follow_playback):
            return selected
        position = self.player.position()
        segments = self.project.segments
        active = next((s for s in segments if s.start <= position < s.end),None)
        if active or not segments:
            return active
        # Keep the sheet available through intros, gaps and outros. Resolve from
        # the actual seek position, rather than whichever lyric was shown last.
        preceding = [s for s in segments if s.start <= position]
        return max(preceding,key=lambda s:s.start) if preceding else min(segments,key=lambda s:s.start)

    def render_lyrics(self):
        segment = self.active_lyric()
        if self._follow_playback and not self.project.loop and not self.main_edit_id and segment:
            self.follow_segment_in_list(segment)
        self._display_id = segment.id if segment else None
        self.stage_title.setText(segment.title if segment else "YOUR NEXT FAVORITE VERSE")
        pronunciation_only = self.project.lines == dict(original=False,pronunciation=True,meaning=False)
        self.stage_title.setVisible(not pronunciation_only)
        segments = self.project.segments
        index = next((i for i,s in enumerate(segments) if segment and s.id == segment.id),None)
        previous = segments[index-1].pronunciation if index is not None and index > 0 else ""
        following = segments[index+1].pronunciation if index is not None and index+1 < len(segments) else ""
        for widget,text in ((self.previous_lyric,previous),(self.next_lyric,following)):
            widget.setText(text)
            widget.setVisible(pronunciation_only and bool(text))
        defaults = dict(original="이곳에 노래의 한 소절을 담아보세요",pronunciation="발음을 보며, 한 번 더 편하게.",meaning="연습 구간에 원어 · 발음 · 한국어 뜻을 입력하세요.")
        missing = dict(original="원어 가사를 입력하세요",pronunciation="발음을 입력하세요",meaning="한국어 뜻을 입력하세요")
        for key,text in self.lyric_labels.items():
            raw = getattr(segment,key) if segment else ""
            editing = self.main_edit_id is not None
            text.set_edit_mode(editing)
            text.setPlaceholderText(missing[key])
            text.set_content(raw if editing else (raw or (missing[key] if segment else defaults[key])),segment.marks if raw else [],segment.id if segment else None)
            text.setVisible(self.project.lines[key])
            check = self.line_checks[key]
            check.blockSignals(True)
            check.setChecked(self.project.lines[key])
            check.blockSignals(False)
        self.only_button.setChecked(self.project.lines == dict(original=False,pronunciation=True,meaning=False))
        notes = []
        if segment:
            if segment.directing_note:
                notes.append("디렉팅 · "+segment.directing_note)
            for mark in segment.marks:
                if mark.note and self.project.lines[mark.line]:
                    notes.append(f"{MARK_KINDS[mark.kind][1]} {MARK_KINDS[mark.kind][0]} · {mark.note}")
        self.directing_label.setText("\n".join(notes))
        self.directing_label.setVisible(bool(notes))
        self.practice_label.setText(f"{self.loop_count}회 반복 완료" if self.loop_count else "나만의 속도로 연습하세요")
        self.refresh_main_mark_controls(segment)
        self.main_edit_button.setEnabled(segment is not None)
        free_mode = self.free_button.isChecked() and not self.main_edit_id
        self.lyric_stage_scroll.setVisible(not free_mode)
        self.free_panel.setVisible(free_mode)
        for widget in (self.main_mark_hint,self.main_mark_note,self.main_mark_tabs):
            widget.setVisible(not free_mode)
        for i in range(self.legacy_mark_actions.count()):
            widget = self.legacy_mark_actions.itemAt(i).widget()
            if widget:
                widget.setVisible(not free_mode)
        lyrics = {key:getattr(segment,key) for key,visible in self.project.lines.items() if visible} if segment else {}
        legacy = " · ".join(dict.fromkeys(MARK_KINDS[m.kind][1] for m in segment.marks)) if segment and segment.marks else ""
        self.free_canvas.set_sheet(segment.id if segment else None,segment.free_notes if segment else [],lyrics,previous if pronunciation_only else "",following if pronunciation_only else "",legacy,self.dark,marks=segment.marks if segment else [])

    def follow_segment_in_list(self,segment):
        selection_changed = self.project.selected_id != segment.id
        self.project.selected_id = segment.id
        row_index = next((i for i,s in enumerate(self.project.segments) if s.id == segment.id),-1)
        if row_index >= 0 and self.segment_list.currentRow() != row_index:
            self.segment_list.blockSignals(True)
            self.segment_list.setCurrentRow(row_index)
            self.segment_list.blockSignals(False)
            if self.segment_list.insertion_index is None:
                self.segment_list.scrollToItem(self.segment_list.item(row_index))
        if selection_changed:
            self.range_start,self.range_end = segment.start,segment.end
            self.render_range()
            self.edit_button.setEnabled(True)
            self.delete_button.setEnabled(True)
            self.changed()

    def free_notes_edited(self,identity,notes):
        segment = next((s for s in self.project.segments if s.id == identity),None)
        if segment:
            segment.free_notes = notes
            self.changed()

    def choose_note_tool(self,key):
        self.free_canvas.set_tool(key)
        for name,widget in self.free_tools.items():
            widget.setChecked(name == key)

    def set_note_options(self):
        self.free_canvas.color = self.note_colors.currentData()
        self.free_canvas.stroke_width = self.note_width.currentData()
        self.free_canvas.text_size = self.note_text_size.currentData()

    def set_main_editing(self,enabled):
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

    def main_lyric_edited(self,key,text):
        if self.main_edit_id is None:
            return
        segment = next((s for s in self.project.segments if s.id == self.main_edit_id),None)
        if segment is None:
            return
        segment.marks = rebase_marks(segment.marks,key,getattr(segment,key),text)
        setattr(segment,key,text)
        self.render_project()
        self.changed()

    def refresh_main_mark_controls(self,segment):
        if not self.project.lines.get(self.main_active_line,False):
            self.main_active_line = next((k for k,visible in self.project.lines.items() if visible),"pronunciation")
        self.main_mark_tabs.setEnabled(segment is not None and any(self.project.lines.values()))
        self.main_mark_note.setEnabled(segment is not None)
        self.main_mark_list.clear()
        if segment:
            for index,mark in enumerate(segment.marks):
                name,symbol,_ = MARK_KINDS[mark.kind]
                excerpt = utf16_slice(getattr(segment,mark.line),mark.start,mark.end).replace("\n"," ") or "커서 위치"
                line_name = {"original":"원어","pronunciation":"발음","meaning":"뜻"}[mark.line]
                self.main_mark_list.addItem(f"{symbol} {name} · {line_name} · {excerpt}",index)
        self.main_mark_delete.setEnabled(bool(segment and segment.marks))
        self.main_mark_list.setEnabled(bool(segment and segment.marks))
        if not segment:
            self.main_mark_hint.setText("연습 구간을 선택하면 이 화면에서 바로 마킹할 수 있어요.")
        else:
            self.update_main_mark_hint()

    def update_main_mark_hint(self):
        widget = self.lyric_labels[self.main_active_line]
        start,end = widget.raw_selection()
        title = {"original":"원어","pronunciation":"발음","meaning":"한국어 뜻"}[self.main_active_line]
        try:
            excerpt = utf16_slice(widget.raw_text,start,end).replace("\n"," ")[:50]
        except UnicodeDecodeError:
            excerpt = ""
        self.main_mark_hint.setText(f'{title} · “{excerpt}” 선택됨 → 기호 버튼을 누르세요.' if excerpt else f"{title} · 커서 위치에 표시합니다. 구절을 드래그하면 범위에 적용돼요.")

    def main_lyric_location_changed(self,key):
        self.main_active_line = key
        self.player.pause()
        if hasattr(self,"main_mark_hint"):
            self.update_main_mark_hint()

    def add_main_mark(self,kind):
        segment = self.active_lyric()
        if not segment:
            self.notify("먼저 연습 구간을 선택하세요.")
            return
        line = self.main_active_line
        if not self.project.lines[line] or not getattr(segment,line):
            self.notify("표시할 가사가 없습니다. 구간에 가사를 입력한 뒤 선택하세요.")
            return
        start,end = self.lyric_labels[line].raw_selection()
        mark = VocalMark(line,start,end,kind,self.main_mark_note.text().strip())
        if any((m.line,m.start,m.end,m.kind)==(mark.line,mark.start,mark.end,mark.kind) for m in segment.marks):
            self.notify("같은 위치에 같은 표시가 이미 있습니다.")
            return
        if len(segment.marks)>=2000:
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
        if segment and isinstance(index,int) and 0 <= index < len(segment.marks):
            self.player.pause()
            segment.marks.pop(index)
            self.render_project()
            self.changed()
            self.notify("선택한 표시를 삭제했어요.")

    def segment_selected(self,current,previous):
        if current is not None:
            self.select_segment(current.data(Qt.ItemDataRole.UserRole))

    def select_segment(self,segment_id):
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
        self.range_start,self.range_end = segment.start,segment.end
        self.loop_count = 0
        if self.duration and not self.timing_button.isChecked():
            self.player.setPosition(min(segment.start,self.duration))
        self.render_project()
        self.set_player_expanded(False)
        self.changed()

    def navigate_to_segment(self,segment_id):
        segment = next((s for s in self.project.segments if s.id == segment_id),None)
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
            start = self.range_start if self.start_edit.text().strip() == format_time(self.range_start) else parse_time(self.start_edit.text())
            end = self.range_end if self.end_edit.text().strip() == format_time(self.range_end) else parse_time(self.end_edit.text())
            if (start,end) == (self.range_start,self.range_end):
                return
            self.set_range(start,end)
            self.show_range_feedback(f"적용됨 · {format_time(start)} — {format_time(end)}")
        except ValueError as error:
            self.show_range_feedback(str(error),error=True)
            self.render_range()

    def show_range_feedback(self,message,error=False):
        self.range_feedback.setText(message)
        self.range_feedback.setStyleSheet("font-size:11px;color:"+theme_color("#ad4938" if error else "#416c35",self.dark)+";")
        self.range_feedback.show()
        self.notify(message)

    def time_snapshot(self):
        return {s.id:(s.start,s.end) for s in self.project.segments}

    def remember_time_change(self,before,old_range):
        after = self.time_snapshot()
        changes = {key:(value,after[key]) for key,value in before.items() if key in after and value != after[key]}
        new_range = (self.range_start,self.range_end)
        if changes or old_range != new_range:
            self.time_undo.append((changes,old_range,new_range,self.project.selected_id))
            del self.time_undo[:-100]
            self.time_redo.clear()

    def undo_time_or_notes(self,redo=False):
        if self.focusWidget() is self.free_canvas:
            (self.free_canvas.redo if redo else self.free_canvas.undo)()
            return
        source,target = (self.time_redo,self.time_undo) if redo else (self.time_undo,self.time_redo)
        if not source:
            return
        entry = source[-1]
        changes,old_range,new_range,selected_id = entry
        segments = {s.id:s for s in self.project.segments}
        # Do not apply a partial boundary restoration after a segment was deleted.
        if any(key not in segments for key in changes):
            self.show_range_feedback("관련 구간이 삭제되어 시간 변경을 되돌릴 수 없습니다.",error=True)
            return
        source.pop()
        target.append(entry)
        self.timing_button.setChecked(True)
        for key,values in changes.items():
            segments[key].start,segments[key].end = values[1 if redo else 0]
        if selected_id in segments:
            self.project.selected_id = selected_id
        self.range_start,self.range_end = new_range if redo else old_range
        self.render_project()
        self.changed()
        self.show_range_feedback("시간 변경을 다시 적용했어요." if redo else "시간 변경을 되돌렸어요. 다음 구간에 함께 적용된 시간도 복원됩니다.")

    def eventFilter(self,watched,event):
        if watched in (self.start_edit,self.end_edit) and not watched.isModified():
            if event.type() in (QEvent.Type.ShortcutOverride,QEvent.Type.KeyPress):
                undo = event.matches(QKeySequence.StandardKey.Undo)
                redo = event.matches(QKeySequence.StandardKey.Redo)
                if undo or redo:
                    if event.type() == QEvent.Type.KeyPress:
                        self.undo_time_or_notes(redo)
                    event.accept()
                    return True
        return super().eventFilter(watched,event)

    def set_range(self,start,end):
        before,old_range = self.time_snapshot(),(self.range_start,self.range_end)
        selected = self.project.selected()
        if selected:
            self.project.set_segment_range(selected.id,start,end,self.duration)
        else:
            validate_range(start,end,self.duration)
        self.range_start,self.range_end = start,end
        self.remember_time_change(before,old_range)
        if self.duration and self.project.loop and not start <= self.player.position() < end:
            self.player.setPosition(start)
        self.loop_count = 0
        self.render_project()
        self.changed()

    def mark_start(self):
        if not self.duration:
            self.show_range_feedback("먼저 노래를 불러오세요.",error=True)
            return
        try:
            position = self.player.position()
            self.set_range(position,max(self.range_end,position+100))
            self.show_range_feedback(f"시작 적용됨 · {format_time(position)}")
        except ValueError as error:
            self.show_range_feedback(str(error),error=True)

    def mark_end(self):
        if not self.duration:
            self.show_range_feedback("먼저 노래를 불러오세요.",error=True)
            return
        try:
            position = self.player.position()
            selected = self.project.selected()
            index = self.project.segments.index(selected) if selected else -1
            following = self.project.segments[index+1] if index >= 0 and index+1 < len(self.project.segments) else None
            self.set_range(self.range_start,position)
            message = f"끝 적용됨 · {format_time(position)}"
            if following and following.start == position:
                message += f" · 다음 구간 시작도 {format_time(position)}"
            self.show_range_feedback(message)
        except ValueError as error:
            self.show_range_feedback(str(error),error=True)

    def full_song(self):
        self.timing_button.setChecked(False)
        self.player.pause()
        if self.main_edit_id:
            self.set_main_editing(False)
        self.project.loop = False
        self._follow_playback = True
        self.project.selected_id = None
        self.range_start,self.range_end = 0,self.duration
        self.loop_count = 0
        self.render_project()
        self.changed()
        self.notify("전체 구간으로 전환했어요. 재생 중 해당 시간의 가사가 표시됩니다.")

    def add_segment(self,use_range=False):
        if len(self.project.segments) >= 2000:
            self.notify("최대 2,000개 구간까지 지원합니다.")
            return
        self.player.pause()
        insertion = self.segment_list.insertion_index if not use_range else None
        index = min(insertion,len(self.project.segments)) if insertion is not None else len(self.project.segments)
        start = self.range_start if use_range else min(self.player.position(),max(0,self.duration-100))
        end = self.range_end if use_range else (min(self.duration,start+10000) if self.duration else start+10000)
        if insertion is not None:
            previous = self.project.segments[index-1] if index else None
            following = self.project.segments[index] if index < len(self.project.segments) else None
            start = previous.end if previous else 0
            end = following.start if following else start+10000
            if self.duration:
                start = min(start,max(0,self.duration-100))
                end = min(end,self.duration)
            if end-start < 100:
                end = min(start+1000,self.duration) if self.duration else start+1000
        if end-start < 100:
            end = start+10000
        dialog = SegmentDialog(self,Segment(f"구간 {index+1}",start,end),self.duration)
        if insertion is not None:
            dialog.setWindowTitle(f"{index+1}번째 위치에 구간 삽입")
            dialog.layout().insertWidget(0,label("기존 구간의 시간은 유지됩니다. 빈 시간이 없으면 시간이 겹치므로 시작·끝을 확인해 주세요.","Muted",True))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for old_index in range(index,len(self.project.segments)):
                existing = self.project.segments[old_index]
                if existing.title == f"구간 {old_index+1}":
                    existing.title = f"구간 {old_index+2}"
            self.project.segments.insert(index,dialog.result_segment)
            self.segment_list.set_insertion(None)
            self.select_segment(dialog.result_segment.id)

    def insertion_changed(self,index):
        self.add_segment_button.setText("+ 구간 추가" if index is None else f"+ {index+1}번째에 삽입")
        self.insertion_hint.setText("카드 사이를 클릭하면 그 위치에 구간을 추가해요" if index is None else f"{index+1}번째 삽입 위치 선택됨 · 구간 추가 클릭 · Esc로 취소")

    def edit_segment(self):
        selected = self.project.selected()
        if not selected:
            return
        self.player.pause()
        dialog = SegmentDialog(self,selected,self.duration,
            lambda start,end:self.project.validate_segment_range(selected.id,start,end,self.duration))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            index = self.project.segments.index(selected)
            before,old_range = self.time_snapshot(),(self.range_start,self.range_end)
            self.project.set_segment_range(selected.id,dialog.result_segment.start,dialog.result_segment.end,self.duration)
            self.project.segments[index] = dialog.result_segment
            self.range_start,self.range_end = dialog.result_segment.start,dialog.result_segment.end
            self.remember_time_change(before,old_range)
            self.select_segment(dialog.result_segment.id)

    def delete_segment(self):
        selected = self.project.selected()
        if not selected:
            return
        answer = QMessageBox.question(self,"구간 삭제",f'“{selected.title}” 구간을 삭제할까요?',QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.segment_list.set_insertion(None)
        if self.main_edit_id:
            self.set_main_editing(False)
        index = self.project.segments.index(selected)
        self.project.segments.remove(selected)
        if self.project.segments:
            self.select_segment(self.project.segments[min(index,len(self.project.segments)-1)].id)
        else:
            self.full_song()

    def bulk_import(self):
        self.player.pause()
        start = self.project.segments[-1].end if self.project.segments else self.range_start
        dialog = BulkDialog(self,start,self.duration,len(self.project.segments))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.segment_list.set_insertion(None)
            self.project.segments.extend(dialog.segments)
            self.select_segment(dialog.segments[0].id)
            self.notify(f"{len(dialog.segments)}개 구간을 추가했어요. 노래에 맞게 시간을 조정하세요.")

    def line_changed(self,key,checked):
        self.project.lines[key] = checked
        self.render_lyrics()
        self.changed()

    def only_pronunciation(self,checked):
        self.project.lines = dict(original=not checked,pronunciation=True,meaning=not checked)
        self.render_lyrics()
        self.changed()

    def timing_changed(self,checked):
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
            self.show_range_feedback("시간 맞추기 · 재생 위치를 유지하며 소절을 선택한 뒤 현재 버튼을 누르세요.")

    def loop_changed(self,checked):
        if checked and self.duration:
            try:
                validate_range(self.range_start,self.range_end,self.duration)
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

    def waveform_ready(self,peaks):
        self.timeline.peaks = peaks
        self.timeline.update()

    def vocal_busy_changed(self,busy):
        self.vocal_button.setText("분리 취소" if busy else "보컬 분석")

    def analyze_vocals(self):
        if self.vocal_loader.process:
            self.vocal_loader.cancel()
        elif self.project.audio_path:
            self.vocal_loader.load(Path(self.project.audio_path))

    def vocals_ready(self,path):
        self.vocal_path = path
        self.mr_path = str(cached_mr(path) or "")
        self.listen_choice.model().item(2).setEnabled(bool(self.mr_path))
        self.waveform_choice.setEnabled(True)
        self.listen_choice.setEnabled(True)
        if self.waveform_choice.currentIndex() == 1:
            self.change_waveform(1)
        else:
            self.waveform_choice.setCurrentIndex(1)

    def change_waveform(self,index):
        path = self.vocal_path if index == 1 else self.project.audio_path
        if path:
            self.waveform.load(Path(path))

    def change_listening(self,index):
        path = self.mr_path if index == 2 else (self.vocal_path if index == 1 else self.project.audio_path)
        if not path:
            return
        if self._audio_switch:
            position,playing = self._audio_switch
        else:
            position = self.player.position()
            playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        self.player.pause()
        self._audio_switch = (position,playing)
        self._preserve_duration = True
        self._switch_loading_seen = False
        self._switch_resume_scheduled = False
        self.player.setSource(QUrl.fromLocalFile(path))
        self.apply_playback_speed()

    def finish_audio_switch(self,pending):
        if self._audio_switch is not pending:
            return
        position,playing = pending
        self.player.setPosition(min(position,self.player.duration()))
        self._audio_switch = None
        self._switch_resume_scheduled = False
        if playing:
            self.player.play()
        self.update_position()

    def reset_vocals(self):
        self.vocal_loader.cancel()
        self.vocal_path = ""
        self.mr_path = ""
        self._audio_switch = None
        self._preserve_duration = False
        for choice in (self.waveform_choice,self.listen_choice):
            choice.blockSignals(True)
            choice.setCurrentIndex(0)
            choice.setEnabled(False)
            choice.blockSignals(False)
        self.vocal_status.setText("보컬을 분리하면 노래하는 부분이 더 잘 보여요")
        self.vocal_button.setEnabled(False)

    def waveform_status_changed(self,text):
        self.timeline.waveform_status = text
        self.timeline.update()

    def apply_playback_speed(self):
        if self.player.playbackRate() != self.project.speed:
            self.player.setPlaybackRate(self.project.speed)
        if hasattr(self.player,"setPitchCompensation"):
            enabled = self.project.speed != 1.0
            if self.player.pitchCompensation() != enabled:
                self.player.setPitchCompensation(enabled)

    def speed_changed(self,index):
        self.project.speed = self.speed_combo.itemData(index)
        self.apply_playback_speed()
        self.update_output_volume()
        self.changed()

    def space_pressed(self):
        focus = QApplication.focusWidget()
        if isinstance(focus,(QLineEdit,QDoubleSpinBox,QComboBox)) or (isinstance(focus,QTextEdit) and not focus.isReadOnly()) or QApplication.activeModalWidget():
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
                validate_range(self.range_start,self.range_end,self.duration)
            except ValueError as error:
                self.notify(str(error))
                return
            if not self.range_start <= self.player.position() < self.range_end-5:
                self.player.setPosition(self.range_start)
        elif self.player.position() >= self.duration-5:
            self.player.setPosition(0)
        self._follow_playback = not self.project.loop and not self.timing_button.isChecked()
        self.player.play()

    def restart(self):
        if self.duration:
            self.player.setPosition(min(self.range_start,self.duration))

    def next_segment(self):
        segments = self.project.segments
        if not segments:
            self.notify("연습 구간을 추가하세요.")
            return
        selected = self.project.selected()
        index = segments.index(selected) if selected else -1
        self.navigate_to_segment(segments[(index+1)%len(segments)].id)

    def seek(self,position):
        if self.duration:
            if self.project.loop and not self.range_start <= position < self.range_end:
                self.player.pause()
            if not self.project.loop:
                self._follow_playback = not self.timing_button.isChecked()
            self.player.setPosition(max(0,min(self.duration,position)))

    def playback_changed(self,state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_button.setText("Ⅱ  일시정지" if playing else "▶  재생")
        if playing:
            self.loop_timer.start()
        else:
            self.loop_timer.stop()
        self.update_output_volume()

    def volume_changed(self,value):
        self.volume_label.setText(f"{value}%")
        self.volume.setToolTip(f"음량 {value}%")
        if self.ui_settings:
            self.ui_settings.setValue("volume",value)
            self.ui_settings.sync()
        self.update_output_volume()

    def update_output_volume(self,*args):
        gain = 1.0
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            end = self.range_end if self.project.loop else self.duration
            start = self.range_start if self.project.loop else 0
            gain = end_fade_gain(self.player.position(),end,self.player.playbackRate(),start)
        volume = self.volume.value()/100*gain
        if abs(self.output.volume()-volume) > 0.0001:
            self.output.setVolume(volume)

    def enforce_range(self):
        if self._enforcing or self.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
            return
        self.update_output_volume()
        if self.project.loop and self.range_end > self.range_start and self.player.position() >= self.range_end-5:
            self._enforcing = True
            try:
                self.output.setVolume(0)
                self.loop_count += 1
                self.player.setPosition(self.range_start)
                self.update_output_volume()
                self.practice_label.setText(f"{self.loop_count}회 반복 완료")
            finally:
                self._enforcing = False
        self.update_position()

    def media_status_changed(self,status):
        if self._audio_switch:
            if status == QMediaPlayer.MediaStatus.LoadingMedia:
                self._switch_loading_seen = True
            elif self._switch_loading_seen and not self._switch_resume_scheduled and status in (QMediaPlayer.MediaStatus.LoadedMedia,QMediaPlayer.MediaStatus.BufferedMedia):
                self._switch_resume_scheduled = True
                pending = self._audio_switch
                QTimer.singleShot(0,lambda:self.finish_audio_switch(pending))
            return
        if status == QMediaPlayer.MediaStatus.EndOfMedia and self.project.loop and self.duration and self.range_end <= self.duration:
            self.loop_count += 1
            self.player.setPosition(self.range_start)
            self.update_output_volume()
            self.practice_label.setText(f"{self.loop_count}회 반복 완료")
            self.player.play()

    def position_changed(self,position):
        self.enforce_range()
        if self.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
            self.update_position()

    def update_position(self):
        if self._audio_switch:
            return
        position = self.player.position()
        self.current_label.setText(format_time(position))
        self.timeline.position = position
        self.timeline.update()
        if self._follow_playback or self.project.selected_id is None:
            active = self.active_lyric()
            if (active.id if active else None) != self._display_id:
                self.render_lyrics()

    def duration_changed(self,duration):
        if self._audio_switch or self._preserve_duration:
            return
        self.duration = duration
        self.timeline.duration = duration
        self.duration_label.setText(format_time(duration))
        self.play_button.setEnabled(duration > 0)
        if duration:
            selected = self.project.selected()
            self.range_start,self.range_end = (selected.start,selected.end) if selected else (0,duration)
            self.song_info.setText(f"{format_time(duration)}  ·  {Path(self.project.audio_path).suffix.lstrip('.').upper()}  ·  내 컴퓨터의 오디오")
            if self.range_end > duration:
                self.notify("저장된 구간이 노래 길이를 넘습니다. 구간 시간을 수정하세요.")
        self.render_range()

    def media_error(self,error,text):
        if error != QMediaPlayer.Error.NoError:
            if self.listen_choice.currentIndex() in (1,2):
                self.vocal_status.setText("분리 음원을 재생하지 못했어요 · 원곡으로 돌아갑니다")
                self.listen_choice.setCurrentIndex(0)
                return
            self.duration = 0
            self.timeline.duration = 0
            self.play_button.setEnabled(False)
            self.song_info.setText("재생 실패 · 다른 파일을 선택하세요")
            self._audio_switch = None
            self.notify(f"오디오를 재생할 수 없습니다: {text}")

    def open_audio(self):
        path,_ = QFileDialog.getOpenFileName(self,"연습할 노래 선택",str(Path(self.project.audio_path).parent) if self.project.audio_path else "",AUDIO_FILTER)
        if path:
            self.load_audio(Path(path))

    def open_youtube(self):
        self.player.pause()
        dialog = YouTubeDialog(self,ROOT/".local"/"youtube",self.project.source_url)
        dialog.audio_ready.connect(lambda path,title,url:self.load_audio(Path(path),title,url))
        dialog.exec()
        dialog.deleteLater()

    def load_audio(self,path,title="",source_url=""):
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
        self.project.audio_path = str(path.resolve())
        self.project.audio_title = title
        self.project.source_url = source_url
        self.song_name.setText(title or path.name)
        self.song_name.setToolTip((source_url+"\n" if source_url else "")+str(path.resolve()))
        self.song_info.setText("오디오를 읽는 중…")
        self.player.setSource(QUrl.fromLocalFile(str(path.resolve())))
        self.apply_playback_speed()
        self.waveform.load(path)
        self.vocal_button.setEnabled(True)
        if self.auto_separate:
            self.vocal_loader.load(path)
        self.changed()

    def apply_project(self,project):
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
            self.range_start,self.range_end = project.selected().start,project.selected().end
        self.render_project()
        self.set_player_expanded(not bool(project.selected()))
        if project.audio_path:
            path = Path(project.audio_path)
            if path.is_file():
                self.load_audio(path,project.audio_title,project.source_url)
            else:
                self.song_name.setText(project.audio_title or path.name)
                self.song_info.setText("노래 파일을 찾을 수 없습니다. 유튜브 링크로 다시 불러오세요." if project.source_url else "노래 파일을 찾을 수 없습니다. 파일 선택으로 다시 연결하세요.")
                self.notify("가사는 복원했어요. 이동된 노래 파일을 다시 선택하세요.")

    def confirm_replace(self):
        if not self.project.segments and not self.project.audio_path:
            return True
        answer = QMessageBox.question(self,"현재 연습 보관","다른 연습으로 바꾸기 전에 현재 연습을 파일로 저장할까요?",QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Save)
        if answer == QMessageBox.StandardButton.Cancel:
            return False
        return self.save_project() if answer == QMessageBox.StandardButton.Save else True

    def new_project(self):
        if self.confirm_replace():
            self.project_path = None
            self.apply_project(Project())
            self.changed()

    def open_project(self):
        path,_ = QFileDialog.getOpenFileName(self,"연습 파일 열기","","SingMark 연습 (*.json)")
        if not path:
            return
        try:
            project = Project.load(Path(path))
        except (OSError,ValueError,TypeError) as error:
            QMessageBox.warning(self,"불러오기 실패",str(error))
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
        suggested = str(self.project_path) if self.project_path else str(ROOT/((Path(self.project.audio_path).stem if self.project.audio_path else "나의 노래")+"-연습.json"))
        path,_ = QFileDialog.getSaveFileName(self,"연습 파일 저장",suggested,"SingMark 연습 (*.json)")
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
        except OSError as error:
            QMessageBox.warning(self,"저장 실패",str(error))
            return False

    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self,event):
        for url in event.mimeData().urls():
            if url.isLocalFile():
                path = Path(url.toLocalFile())
                if path.suffix.lower() in {".mp3",".wav",".m4a",".flac",".ogg",".aac",".wma",".opus",".mp4",".webm"}:
                    self.load_audio(path)
                    event.acceptProposedAction()
                    return
        self.notify("지원하는 오디오 파일을 끌어놓으세요.")

    def closeEvent(self,event):
        self.free_canvas.finish_gesture()
        self._audio_switch = None
        self.vocal_loader.cancel()
        self.waveform.cancel()
        self.player.stop()
        self.player.setSource(QUrl())
        if self.save_timer.isActive():
            self.save_timer.stop()
            self.save_session()
        event.accept()


def main():
    parser = argparse.ArgumentParser(description="SingMark (싱마크) — 노래 연습실")
    parser.add_argument("audio",nargs="?",help="시작할 때 불러올 오디오 경로")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("SingMark")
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
