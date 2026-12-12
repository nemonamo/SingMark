import math
import os
from pathlib import Path
import struct
import tempfile
import time
import unittest
import wave
from unittest.mock import patch, MagicMock

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from app import PracticeWindow, SegmentDialog, BulkDialog, STYLE
from practice import Project, Segment, VocalMark
from practice import mark_symbol_color

APP = QApplication.instance() or QApplication([])
APP.setStyle("Fusion")
APP.setStyleSheet(STYLE)


def wait_for(predicate,seconds=5):
    deadline = time.monotonic()+seconds
    while time.monotonic() < deadline:
        APP.processEvents()
        if predicate():
            return True
        QTest.qWait(20)
    return False


class AppTests(unittest.TestCase):
    def test_time_undo_redo_restores_linked_boundary_without_touching_lyrics(self):
        first,second = Segment("1",0,10000),Segment("2",10000,20000)
        self.window.project.segments = [first,second]
        self.window.select_segment(first.id)
        self.window.duration = 30000
        self.window.set_range(0,8000)
        first.pronunciation = "수정한 가사 유지"
        self.window.start_edit.setFocus()
        with patch.object(self.window.player,"setPosition") as seek:
            QTest.keyClick(self.window.start_edit,Qt.Key.Key_Z,Qt.KeyboardModifier.ControlModifier)
            self.assertEqual((first.end,second.start),(10000,10000))
            self.assertEqual(first.pronunciation,"수정한 가사 유지")
            self.assertEqual(self.window.range_end,10000)
            QTest.keyClick(self.window.start_edit,Qt.Key.Key_Y,Qt.KeyboardModifier.ControlModifier)
            self.assertEqual((first.end,second.start),(8000,8000))
            seek.assert_not_called()
        self.window.undo_time_or_notes()
        self.window.set_range(1000,9000)
        self.assertFalse(self.window.time_redo)
        count = len(self.window.time_undo)
        self.window.set_range(1000,9000)
        self.assertEqual(len(self.window.time_undo),count)
        with self.assertRaises(ValueError):
            self.window.set_range(1000,31000)
        self.assertEqual(len(self.window.time_undo),count)
        self.window.save_session()
        self.assertEqual(Project.load(self.window.autosave_path).segments[1].start,9000)
        self.window.apply_project(Project())
        self.assertFalse(self.window.time_undo)

    def test_timing_mode_selects_future_segment_without_moving_playhead(self):
        first,second = Segment("1",0,10000),Segment("2",40000,50000)
        self.window.project.segments = [first,second]
        self.window.select_segment(first.id)
        self.window.duration = 30000
        with patch.object(self.window.player,"position",return_value=5000),patch.object(self.window.player,"setPosition") as seek,patch.object(self.window.player,"pause") as pause,patch.object(self.window.player,"play") as play:
            QTest.mouseClick(self.window.timing_button,Qt.MouseButton.LeftButton)
            self.window.navigate_to_segment(second.id)
            self.window.play()
            self.window.update_position()
            self.assertEqual(self.window.project.selected_id,second.id)
            QTest.mouseClick(self.window.mark_start_button,Qt.MouseButton.LeftButton)
            self.assertEqual(second.start,5000)
            self.assertEqual(second.end,50000)
            self.assertFalse(self.window._follow_playback)
            seek.assert_not_called()
            pause.assert_not_called()
            play.assert_called_once()
            self.window.seek(7000)
            self.assertFalse(self.window._follow_playback)
            self.window.timing_button.setChecked(False)
            self.assertTrue(self.window._follow_playback)
            self.assertEqual(self.window.project.selected_id,first.id)

    def test_current_end_preserves_follow_mode_and_syncs_next_start(self):
        first,second = Segment("1",0,10000),Segment("2",10000,20000)
        self.window.project.segments = [first,second]
        self.window.select_segment(first.id)
        self.window.duration = 30000
        self.window._follow_playback = True
        with patch.object(self.window.player,"position",return_value=8000):
            self.window.mark_end()
            self.window.update_position()
        self.assertEqual((first.end,second.start),(8000,8000))
        self.assertFalse(self.window.timing_button.isChecked())
        self.assertTrue(self.window._follow_playback)
        self.assertEqual(self.window.project.selected_id,second.id)
        self.assertEqual((self.window.range_start,self.window.range_end),(8000,18000))

    def test_current_start_can_pass_old_end_when_following_has_room(self):
        first,second = Segment("1",0,10000),Segment("2",10000,30000)
        self.window.project.segments = [first,second]
        self.window.select_segment(first.id)
        self.window.duration = 30000
        with patch.object(self.window.player,"position",return_value=12000):
            self.window.mark_start()
        self.assertEqual((first.start,first.end,second.start),(12000,12100,12100))
        self.assertFalse(self.window.timing_button.isChecked())
        self.assertIn("시작 적용됨",self.window.range_feedback.text())

    def test_bulk_dialog_accepts_quoted_sheet_beyond_audio_duration(self):
        dialog = BulkDialog(self.window,0,1000,0)
        dialog.text.setPlainText('"練習ノート\n렌슈- 노-토\n연습 노트\n"')
        dialog.commit()
        self.assertEqual(dialog.result(),1,dialog.error.text())
        self.assertEqual(len(dialog.segments),1)
        self.assertEqual(dialog.segments[0].original,"練習ノート")
        self.assertEqual(dialog.segments[0].end,10000)
        dialog.close()

    def test_bulk_dialog_accepts_unquoted_three_line_lyrics_before_timing(self):
        dialog = BulkDialog(self.window,0,240000,0)
        block = "練習ノート\n렌슈- 노-토\n연습 노트"
        dialog.text.setPlainText("\n\n".join([block]*30))
        dialog.commit()
        self.assertEqual(dialog.result(),1,dialog.error.text())
        self.assertEqual(len(dialog.segments),30)
        self.assertEqual(dialog.segments[-1].end,300000)
        dialog.close()
    def test_volume_starts_low_and_remembers_adjustment_including_mute(self):
        self.assertEqual(self.window.volume.value(),10)
        self.assertAlmostEqual(self.window.output.volume(),0.10,places=4)
        for value in (9,0):
            self.window.volume.setValue(value)
            self.assertEqual(self.window.volume_label.text(),f"{value}%")
            restored = PracticeWindow(self.window.autosave_path,restore=False,auto_separate=False)
            try:
                self.assertEqual(restored.volume.value(),value)
                self.assertAlmostEqual(restored.output.volume(),value/100,places=4)
            finally:
                restored.close()

    def test_playback_follows_sidebar_without_seeking_or_enabling_repeat(self):
        segments = [Segment(str(i),i*1000,(i+1)*1000,pronunciation=f"line {i}") for i in range(30)]
        self.window.project.segments = segments
        self.window.select_segment(segments[0].id)
        self.window._follow_playback = True
        with patch.object(self.window.player,"setPosition") as seek,patch.object(self.window.player,"pause") as pause,patch.object(self.window.player,"play") as play:
            for index in (1,24,3):
                with patch.object(self.window.player,"position",return_value=index*1000+200):
                    self.window.update_position()
                self.assertEqual(self.window.segment_list.currentRow(),index)
                self.assertEqual(self.window.project.selected_id,segments[index].id)
                self.assertEqual(self.window._display_id,segments[index].id)
                self.assertEqual((self.window.range_start,self.window.range_end),(segments[index].start,segments[index].end))
                APP.processEvents()
                self.assertTrue(self.window.segment_list.viewport().rect().intersects(self.window.segment_list.visualItemRect(self.window.segment_list.item(index))))
            seek.assert_not_called()
            pause.assert_not_called()
            play.assert_not_called()
        self.assertFalse(self.window.project.loop)

    def test_lyric_marks_show_only_symbols_with_correct_selection_offsets(self):
        segment = Segment("1",0,1000,pronunciation="가나다",marks=[VocalMark("pronunciation",1,1,"quick_breath"),VocalMark("pronunciation",2,2,"bend")])
        self.window.project.segments = [segment]
        self.window.select_segment(segment.id)
        self.window.free_button.setChecked(False)
        line = self.window.lyric_labels["pronunciation"]
        self.assertEqual(line.toPlainText(),"가'나↗다")
        cursor = QTextCursor(line.document())
        cursor.setPosition(1)
        cursor.setPosition(2,QTextCursor.MoveMode.KeepAnchor)
        self.assertEqual(cursor.charFormat().foreground().color().name(),mark_symbol_color("quick_breath"))
        self.assertIn("짧은 숨",self.window.main_mark_buttons["quick_breath"].text())
        line.select_raw(1,2)
        self.assertEqual(line.raw_selection(),(1,2))
        self.window.apply_theme(True)
        self.assertEqual(line.toPlainText(),"가'나↗다")
        cursor = QTextCursor(line.document())
        cursor.setPosition(1)
        cursor.setPosition(2,QTextCursor.MoveMode.KeepAnchor)
        self.assertEqual(cursor.charFormat().foreground().color().name(),mark_symbol_color("quick_breath",True))
        self.window.apply_theme(False)

    def test_lyrics_remain_visible_before_between_and_after_segments(self):
        first = Segment("1",1500,3000,pronunciation="첫 소절")
        last = Segment("2",5000,7000,pronunciation="마지막 소절")
        self.window.project.segments = [first,last]
        self.window.project.selected_id = None
        self.window._follow_playback = True
        for position,expected in ((0,first),(1499,first),(1500,first),(3000,first),
                                  (4999,first),(5000,last),(7000,last),(9000,last),
                                  (4000,first),(0,first)):
            with self.subTest(position=position),patch.object(self.window.player,"position",return_value=position):
                self.window.update_position()
                self.assertEqual(self.window.active_lyric().id,expected.id)
                self.assertEqual(self.window.free_canvas.identity,expected.id)
                self.assertEqual(self.window.free_canvas.lyrics["pronunciation"],expected.pronunciation)
                self.assertTrue(self.window.main_edit_button.isEnabled())
        self.window.project.segments = []
        self.window.render_lyrics()
        self.assertIsNone(self.window.free_canvas.identity)

    def test_gap_fallback_preserves_explicit_selection_and_loop(self):
        first,last = Segment("1",1500,3000),Segment("2",5000,7000)
        self.window.project.segments = [first,last]
        self.window.select_segment(last.id)
        with patch.object(self.window.player,"position",return_value=0):
            self.assertIs(self.window.active_lyric(),last)
            self.window._follow_playback = True
            self.window.project.loop = True
            self.assertIs(self.window.active_lyric(),last)

    def test_gap_click_inserts_without_navigation_or_changing_existing_times(self):
        first = Segment("구간 1",0,1000,pronunciation="첫째")
        second = Segment("구간 2",2000,3000,pronunciation="둘째",marks=[VocalMark("pronunciation",0,1,"breath")])
        third = Segment("후렴",3000,4000)
        self.window.project.segments = [first,second,third]
        self.window.select_segment(first.id)
        APP.processEvents()
        widget = self.window.segment_list
        rect = widget.visualItemRect(widget.item(0))
        point = rect.bottomLeft()
        point.setX(rect.center().x())
        point.setY(rect.bottom()-4)
        with patch.object(self.window,"navigate_to_segment") as navigate:
            QTest.mouseClick(widget.viewport(),Qt.MouseButton.LeftButton,pos=point)
            navigate.assert_not_called()
        self.assertEqual(widget.insertion_index,1)
        inserted = Segment("구간 2",1000,2000,pronunciation="추가")
        fake = MagicMock()
        fake.exec.return_value = 1
        fake.result_segment = inserted
        with patch("app.SegmentDialog",return_value=fake):
            self.window.add_segment_button.click()
        self.assertEqual(self.window.project.segments,[first,inserted,second,third])
        self.assertEqual(second.title,"구간 3")
        self.assertEqual(third.title,"후렴")
        self.assertEqual((second.start,second.end,second.pronunciation),(2000,3000,"둘째"))
        self.assertEqual(len(second.marks),1)
        self.assertIsNone(widget.insertion_index)
        self.window.save_session()
        self.assertEqual([s.id for s in Project.load(self.window.autosave_path).segments],[s.id for s in self.window.project.segments])

    def test_cancel_insert_keeps_cursor_and_escape_clears_it(self):
        first = Segment("구간 1",0,1000)
        self.window.project.segments = [first]
        self.window.select_segment(first.id)
        self.window.segment_list.set_insertion(0)
        fake = MagicMock()
        fake.exec.return_value = 0
        with patch("app.SegmentDialog",return_value=fake):
            self.window.add_segment_button.click()
        self.assertEqual(self.window.project.segments,[first])
        self.assertEqual(self.window.segment_list.insertion_index,0)
        QTest.keyClick(self.window.segment_list,Qt.Key.Key_Escape)
        self.assertIsNone(self.window.segment_list.insertion_index)

    def test_pronunciation_context_follows_selected_and_playing_segment(self):
        segments = [Segment(str(i),i*1000,(i+1)*1000,pronunciation=text)
                    for i,text in enumerate(("앞 소절","현재 소절","다음 소절"))]
        self.window.project.segments = segments
        self.window.select_segment(segments[1].id)
        self.window.only_button.click()
        self.assertTrue(self.window.stage_title.isHidden())
        self.assertEqual(self.window.previous_lyric.text(),"앞 소절")
        self.assertEqual(self.window.next_lyric.text(),"다음 소절")
        self.window._follow_playback = True
        with patch.object(self.window.player,"position",return_value=2200):
            self.window.render_lyrics()
        self.assertEqual(self.window.previous_lyric.text(),"현재 소절")
        self.assertTrue(self.window.next_lyric.isHidden())
        self.window.only_button.click()
        self.assertFalse(self.window.stage_title.isHidden())
        self.assertTrue(self.window.previous_lyric.isHidden())

    def test_dark_mode_persists_without_changing_lyrics_or_marks(self):
        segment = Segment("1",0,1000,pronunciation="노래",marks=[VocalMark("pronunciation",0,1,"breath")])
        self.window.project.segments = [segment]
        self.window.select_segment(segment.id)
        self.window.set_main_editing(True)
        before = self.window.project.to_dict()
        self.window.theme_button.click()
        self.assertTrue(self.window.dark)
        self.assertEqual(self.window.project.to_dict(),before)
        self.assertEqual(self.window.lyric_labels["pronunciation"].toPlainText(),"노래")
        reopened = PracticeWindow(self.window.autosave_path,restore=False,auto_separate=False)
        try:
            self.assertTrue(reopened.dark)
            self.assertTrue(reopened.theme_button.isChecked())
        finally:
            reopened.close()
        self.window.apply_theme(False)

    def test_vocal_playback_switch_preserves_position_ranges_and_original_project(self):
        paths = [Path(self.temp.name)/name for name in ("mix.wav","vocals.wav")]
        for path in paths:
            with wave.open(str(path),"wb") as out:
                out.setparams((1,2,8000,0,"NONE","not compressed"))
                out.writeframes(struct.pack("<h",1000)*32000)
        self.window.load_audio(paths[0])
        self.assertTrue(wait_for(lambda:self.window.duration == 4000))
        self.window.range_start,self.window.range_end = 500,1800
        self.window.player.setPosition(900)
        self.window.vocals_ready(str(paths[1]))
        self.assertEqual(self.window.waveform_choice.currentIndex(),1)
        self.assertEqual(self.window.listen_choice.currentIndex(),0)
        self.assertEqual(self.window.player.source().toLocalFile(),str(paths[0]).replace("\\","/"))
        self.window.listen_choice.setCurrentIndex(1)
        self.assertTrue(wait_for(lambda:self.window._audio_switch is None))
        self.assertEqual(self.window.player.position(),900)
        self.assertNotEqual(self.window.player.playbackState(),QMediaPlayer.PlaybackState.PlayingState)
        self.assertEqual((self.window.range_start,self.window.range_end),(500,1800))
        self.window.play()
        self.assertTrue(wait_for(lambda:self.window.player.position()>1000))
        position = self.window.player.position()
        self.window.listen_choice.setCurrentIndex(0)
        self.assertTrue(wait_for(lambda:self.window._audio_switch is None and self.window.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState))
        self.assertGreaterEqual(self.window.player.position(),position)
        self.assertEqual((self.window.range_start,self.window.range_end),(500,1800))
        self.assertEqual(self.window.project.audio_path,str(paths[0].resolve()))
        self.window.load_audio(paths[0])
        self.assertFalse(self.window.vocal_path)
        self.assertFalse(self.window.listen_choice.isEnabled())

    def test_normal_speed_bypasses_pitch_processing_and_waveform_stays_visible(self):
        self.window.project.speed = 1.0
        self.window.apply_playback_speed()
        self.assertFalse(self.window.player.pitchCompensation())
        self.window.project.speed = 0.75
        self.window.apply_playback_speed()
        self.assertTrue(self.window.player.pitchCompensation())
        self.assertEqual(self.window.player.playbackRate(),0.75)
        self.window.set_player_expanded(False)
        self.assertFalse(self.window.timeline.isHidden())

    def test_actual_current_buttons_accept_pending_times_beyond_track(self):
        first,second = Segment("27",111850,270000),Segment("28",270000,280000)
        self.window.project.segments = [first,second]
        self.window.select_segment(first.id)
        self.window.duration = 279520
        with patch.object(self.window.player,"position",return_value=116123):
            QTest.mouseClick(self.window.mark_end_button,Qt.MouseButton.LeftButton)
        self.assertEqual((first.end,second.start),(116123,116123))
        self.assertIn("끝 적용됨",self.window.range_feedback.text())
        self.assertFalse(self.window.range_feedback.isHidden())
        self.window.select_segment(second.id)
        with patch.object(self.window.player,"position",return_value=116800):
            QTest.mouseClick(self.window.mark_start_button,Qt.MouseButton.LeftButton)
        self.assertEqual(second.start,116800)
        self.assertIn("시작 적용됨",self.window.range_feedback.text())
        with patch.object(self.window.player,"position",return_value=110000):
            QTest.mouseClick(self.window.mark_end_button,Qt.MouseButton.LeftButton)
        self.assertEqual(second.end,126123)
        self.assertIn("0.1초",self.window.range_feedback.text())
        self.window.save_session()
        self.assertEqual(Project.load(self.window.autosave_path).segments[1].start,116800)

    def test_focus_change_does_not_round_unchanged_millisecond_boundaries(self):
        first,second = Segment("1",1234,9558),Segment("2",9558,20000)
        self.window.project.segments = [first,second]
        self.window.select_segment(first.id)
        self.window.duration = 30000
        self.window.commit_range()
        self.assertEqual((first.start,first.end,second.start),(1234,9558,9558))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.window = PracticeWindow(Path(self.temp.name)/"session.json",restore=False,auto_separate=False)
        self.window.output.setMuted(True)
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.player.stop()
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()
        self.temp.cleanup()

    def test_mark_buttons_selection_and_pronunciation_only(self):
        segment = Segment("후렴",0,1000,"Sing with me","싱 위드 미","나와 함께 노래해")
        dialog = SegmentDialog(self.window,segment,2000)
        editor = dialog.editors["pronunciation"]
        cursor = editor.textCursor()
        cursor.setPosition(2)
        cursor.setPosition(6,QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        dialog.mark_note.setText("여기서 소리를 가볍게")
        dialog.mark_buttons["head"].click()
        self.assertEqual(len(dialog.marks),1)
        self.assertEqual((dialog.marks[0].line,dialog.marks[0].start,dialog.marks[0].end),("pronunciation",2,6))
        dialog.commit()
        self.assertIsNotNone(dialog.result_segment)
        self.window.project.segments.append(dialog.result_segment)
        self.window.select_segment(segment.id)
        self.window.only_button.click()
        self.assertTrue(self.window.lyric_labels["original"].isHidden())
        self.assertFalse(self.window.lyric_labels["pronunciation"].isHidden())
        self.assertTrue(self.window.lyric_labels["meaning"].isHidden())
        self.assertIn("H.V",self.window.lyric_labels["pronunciation"].text())
        self.window.save_session()
        restored = Project.load(self.window.autosave_path)
        self.assertEqual(restored.segments[0].marks[0].kind,"head")
        dialog.deleteLater()

    def test_current_end_button_and_manual_input_sync_next_segment(self):
        first,second = Segment("1",0,10000),Segment("2",10000,20000)
        self.window.project.segments = [first,second]
        self.window.select_segment(first.id)
        self.window.duration = 30000
        with patch.object(self.window.player,"position",return_value=12500):
            self.window.mark_end()
        self.assertEqual((first.end,second.start),(12500,12500))
        self.assertIn("0:12.50",self.window.segment_list.item(1).text())
        self.window.end_edit.setText("8.25")
        self.window.commit_range()
        self.assertEqual((first.end,second.start),(8250,8250))
        self.window.save_session()
        self.assertEqual(Project.load(self.window.autosave_path).segments[1].start,8250)
        with patch.object(self.window.player,"position",return_value=21000):
            self.window.mark_end()
        self.assertEqual((self.window.range_end,first.end,second.start,second.end),(21000,21000,21000,31000))
        self.assertIn("다음 구간",self.window.statusBar().currentMessage())

    def test_edit_dialog_accepts_end_past_next_phrase_without_losing_lyrics(self):
        first,second = Segment("1",0,10000),Segment("2",10000,20000)
        self.window.project.segments = [first,second]
        self.window.select_segment(first.id)
        dialog = SegmentDialog(self.window,first,30000,
            lambda start,end:self.window.project.validate_segment_range(first.id,start,end,30000))
        dialog.editors["pronunciation"].setPlainText("수정한 발음")
        dialog.end_edit.setText("21")
        dialog.commit()
        self.assertIsNotNone(dialog.result_segment)
        self.assertEqual(dialog.result_segment.end,21000)
        self.assertEqual(dialog.editors["pronunciation"].toPlainText(),"수정한 발음")
        dialog.end_edit.setText("12")
        dialog.commit()
        self.assertEqual(dialog.result_segment.end,12000)
        dialog.deleteLater()

    def test_40_second_current_end_shifts_all_phrases_and_undo_restores_them(self):
        segments = [Segment(str(i),i*10000,(i+1)*10000,pronunciation=f"가사 {i}") for i in range(3)]
        self.window.project.segments = segments
        self.window.select_segment(segments[0].id)
        self.window.duration = 90000
        original = [(s.start,s.end) for s in segments]
        with patch.object(self.window.player,"position",return_value=40000):
            QTest.mouseClick(self.window.mark_end_button,Qt.MouseButton.LeftButton)
        moved = [(0,40000),(40000,50000),(50000,60000)]
        self.assertEqual([(s.start,s.end) for s in segments],moved)
        self.assertFalse(self.window.timing_button.isChecked())
        self.window.undo_time_or_notes()
        self.assertEqual([(s.start,s.end) for s in segments],original)
        self.window.undo_time_or_notes(True)
        self.assertEqual([(s.start,s.end) for s in segments],moved)
        self.window.save_session()
        self.assertEqual([(s.start,s.end) for s in Project.load(self.window.autosave_path).segments],moved)

    def test_main_stage_marking_and_deletion_without_editor_dialog(self):
        segment = Segment("메인",0,10000,"Sing with me","싱 위드 미","나와 함께 노래해")
        self.window.project.segments = [segment]
        self.window.select_segment(segment.id)
        self.window.only_button.click()
        line = self.window.lyric_labels["pronunciation"]
        line.select_raw(2,6)
        self.window.main_mark_note.setText("가볍게")
        self.window.main_mark_tabs.setCurrentIndex(3)
        self.window.practice_scroll.ensureWidgetVisible(self.window.main_mark_buttons["head"])
        QTest.mouseClick(self.window.main_mark_buttons["head"],Qt.MouseButton.LeftButton)
        self.assertEqual(len(segment.marks),1)
        self.assertEqual((segment.marks[0].line,segment.marks[0].start,segment.marks[0].end),("pronunciation",2,6))
        self.assertEqual(segment.marks[0].note,"가볍게")
        self.assertIn("H.V",line.toPlainText())
        # Additional symbols must use lyric offsets, not the inserted symbol text.
        self.window.add_main_mark("vibrato")
        self.assertEqual((segment.marks[1].start,segment.marks[1].end),(2,6))
        self.window.save_session()
        self.assertEqual(len(Project.load(self.window.autosave_path).segments[0].marks),2)
        self.window.main_mark_list.setCurrentIndex(0)
        self.window.main_mark_delete.click()
        self.assertEqual([m.kind for m in segment.marks],["vibrato"])
        self.assertTrue(self.window.lyric_labels["original"].isHidden())
        self.assertFalse(self.window.player_expanded)

    def test_main_stage_unicode_point_marks_and_segment_switch(self):
        first = Segment("1",0,1000,pronunciation="🎵가 나",marks=[VocalMark("pronunciation",0,0,"breath")])
        second = Segment("2",1000,2000,pronunciation="다 라")
        self.window.project.segments = [first,second]
        self.window.select_segment(first.id)
        line = self.window.lyric_labels["pronunciation"]
        line.select_raw(2,3)
        self.window.add_main_mark("strong")
        self.assertEqual((first.marks[-1].start,first.marks[-1].end),(2,3))
        self.window.select_segment(second.id)
        self.assertEqual(line.raw_selection(),(0,0))
        self.window.add_main_mark("breath")
        self.assertEqual((second.marks[0].start,second.marks[0].end),(0,0))
        self.assertEqual(len(first.marks),2)

    def test_main_lyric_selection_keeps_space_playback_shortcut(self):
        self.window.free_button.setChecked(False)
        segment = Segment("1",0,1000,pronunciation="헬로")
        self.window.project.segments = [segment]
        self.window.select_segment(segment.id)
        self.window.activateWindow()
        self.window.lyric_labels["pronunciation"].setFocus()
        APP.processEvents()
        with patch.object(self.window,"toggle_play") as toggle:
            self.window.space_pressed()
            toggle.assert_called_once()
        self.window.main_mark_note.setFocus()
        APP.processEvents()
        with patch.object(self.window,"toggle_play") as toggle:
            self.window.space_pressed()
            toggle.assert_not_called()

    def test_mark_point_and_rebase_editor(self):
        dialog = SegmentDialog(self.window,Segment("a",0,1000,pronunciation="가나다"),0)
        editor = dialog.editors["pronunciation"]
        cursor = editor.textCursor()
        cursor.setPosition(1)
        editor.setTextCursor(cursor)
        dialog.mark_buttons["breath"].click()
        self.assertEqual((dialog.marks[0].start,dialog.marks[0].end),(1,1))
        cursor.setPosition(0)
        editor.setTextCursor(cursor)
        editor.insertPlainText("아")
        self.assertEqual((dialog.marks[0].start,dialog.marks[0].end),(2,2))
        dialog.deleteLater()

    def test_focus_at_unchanged_cursor_marks_correct_line(self):
        dialog = SegmentDialog(self.window,Segment("a",0,1000,"Hello","헬로","안녕"),0)
        dialog.show()
        dialog.editors["pronunciation"].setFocus()
        APP.processEvents()
        dialog.editors["original"].setFocus()
        APP.processEvents()
        dialog.mark_buttons["breath"].click()
        self.assertEqual(dialog.marks[0].line,"original")
        dialog.close()
        dialog.deleteLater()

    def test_real_audio_navigation_continues_and_repeat_is_explicit_with_fade(self):
        self.window.volume.setValue(80)
        path = Path(self.temp.name)/"테스트.wav"
        rate = 22050
        with wave.open(str(path),"wb") as stream:
            stream.setparams((1,2,rate,0,"NONE","not compressed"))
            stream.writeframes(b"".join(struct.pack("<h",int(2000*math.sin(2*math.pi*220*i/rate))) for i in range(rate*3)))
        self.window.load_audio(path)
        self.assertTrue(wait_for(lambda:self.window.duration == 3000),self.window.player.errorString())
        segment = Segment("첫 구간",300,700,"Hello","헬로","안녕")
        other = Segment("둘째",1000,2000,"Bye","바이","잘 가")
        self.window.project.segments = [segment,other]
        self.window.select_segment(segment.id)
        self.window.loop_button.setChecked(True)
        rect = self.window.segment_list.visualItemRect(self.window.segment_list.item(0))
        QTest.mouseClick(self.window.segment_list.viewport(),Qt.MouseButton.LeftButton,pos=rect.center())
        self.assertFalse(self.window.project.loop)
        self.assertTrue(wait_for(lambda:self.window.player.position()>1100))
        self.assertEqual(self.window.player.playbackState(),QMediaPlayer.PlaybackState.PlayingState)
        self.assertEqual(self.window.stage_title.text(),"둘째")
        self.assertEqual(self.window.loop_count,0)
        self.assertAlmostEqual(self.window.output.volume(),0.8,places=3)
        self.window.player.pause()
        self.window.select_segment(segment.id)
        self.window.speed_combo.setCurrentIndex(2)
        self.assertAlmostEqual(self.window.player.playbackRate(),0.75)
        volumes = []
        self.window.output.volumeChanged.connect(volumes.append)
        self.window.loop_button.setChecked(True)
        self.window.play()
        self.assertTrue(wait_for(lambda:self.window.loop_count >= 2),self.window.player.errorString())
        self.assertLess(self.window.player.position(),900)
        self.assertTrue(any(0.05 < volume < 0.65 for volume in volumes),volumes)
        self.window.loop_button.setChecked(False)
        self.assertTrue(wait_for(lambda:self.window.player.position()>1100))
        self.assertEqual(self.window.player.playbackState(),QMediaPlayer.PlaybackState.PlayingState)
        self.window.player.pause()
        self.window.full_song()
        self.window.seek(1200)
        self.assertEqual(self.window.stage_title.text(),"둘째")
        self.window.navigate_to_segment(segment.id)
        self.assertEqual(self.window.project.selected_id,segment.id)
        self.window.navigate_to_segment(other.id)
        self.assertEqual(self.window.project.selected_id,other.id)

    def test_inline_lyrics_edit_auto_saves_and_rebases_marks(self):
        segment = Segment("1",0,1000,"Hello","헬로 친구","안녕",marks=[VocalMark("pronunciation",3,5,"head")])
        self.window.project.segments = [segment]
        self.window.select_segment(segment.id)
        self.window.main_edit_button.click()
        line = self.window.lyric_labels["pronunciation"]
        self.assertFalse(line.isReadOnly())
        self.assertEqual(line.toPlainText(),"헬로 친구")
        cursor = line.textCursor()
        cursor.setPosition(0)
        line.setTextCursor(cursor)
        line.insertPlainText("오 ")
        self.assertEqual(segment.pronunciation,"오 헬로 친구")
        self.assertEqual((segment.marks[0].start,segment.marks[0].end),(5,7))
        self.assertEqual(line.textCursor().position(),2)
        self.window.lyric_labels["meaning"].setPlainText("새로운 뜻")
        self.window.save_session()
        saved = Project.load(self.window.autosave_path).segments[0]
        self.assertEqual(saved.meaning,"새로운 뜻")
        self.assertEqual(saved.pronunciation,"오 헬로 친구")
        self.window.main_edit_button.click()
        self.assertTrue(line.isReadOnly())
        self.assertIn("H.V",line.toPlainText())
        self.assertEqual(segment.pronunciation,"오 헬로 친구")

    def test_inline_empty_line_accepts_text_without_saving_placeholder(self):
        segment = Segment("1",0,1000)
        self.window.project.segments = [segment]
        self.window.select_segment(segment.id)
        self.window.only_button.click()
        self.window.main_edit_button.click()
        line = self.window.lyric_labels["pronunciation"]
        self.assertEqual(line.toPlainText(),"")
        line.insertPlainText("첫 발음")
        self.assertEqual(segment.pronunciation,"첫 발음")
        self.assertEqual(segment.original,"")

    def test_fade_restores_user_volume_when_paused_or_repeat_disabled(self):
        self.window.duration = 10000
        self.window.range_start,self.window.range_end = 1000,2000
        self.window.project.loop = True
        self.window.volume.setValue(60)
        with patch.object(self.window.player,"position",return_value=1850), patch.object(self.window.player,"playbackState",return_value=QMediaPlayer.PlaybackState.PlayingState):
            self.window.update_output_volume()
            self.assertAlmostEqual(self.window.output.volume(),0.3,places=3)
            self.window.loop_changed(False)
            self.assertAlmostEqual(self.window.output.volume(),0.6,places=3)
        self.window.update_output_volume()
        self.assertAlmostEqual(self.window.output.volume(),0.6,places=3)


if __name__ == "__main__":
    unittest.main()
