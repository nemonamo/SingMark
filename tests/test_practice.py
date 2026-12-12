import tempfile
import unittest
from pathlib import Path

from practice import Project, Segment, VocalMark, format_time, import_lyrics, marked_html, parse_time, rebase_marks, end_fade_gain


class ProjectTests(unittest.TestCase):
    def test_untimed_next_end_beyond_song_does_not_block_current_boundary(self):
        first,second = Segment("27",111850,270000),Segment("28",270000,280000)
        project = Project(segments=[first,second])
        project.set_segment_range(first.id,111850,116000,279520)
        self.assertEqual((first.end,second.start,second.end),(116000,116000,126000))
        project.set_segment_range(second.id,116500,126000,279520)
        self.assertEqual((second.start,second.end),(116500,126000))
        with self.assertRaises(ValueError):
            project.set_segment_range(second.id,116500,281000,279520)

    def test_repeat_is_opt_in_and_fade_is_300ms_at_each_speed(self):
        self.assertFalse(Project().loop)
        self.assertFalse(Project.from_dict({"version":1,"segments":[]}).loop)
        for rate in (0.5,0.75,1.0,1.25):
            self.assertEqual(end_fade_gain(1000-300*rate,1000,rate),1)
            self.assertAlmostEqual(end_fade_gain(1000-150*rate,1000,rate),0.5)
            self.assertEqual(end_fade_gain(1000,1000,rate),0)
        self.assertEqual(end_fade_gain(100,200,1,100),1)
        self.assertAlmostEqual(end_fade_gain(150,200,1,100),0.5)

    def test_end_boundary_shifts_all_later_phrases_and_preserves_lengths(self):
        first = Segment("1",0,10000)
        second = Segment("2",11000,20000,pronunciation="헬로",marks=[VocalMark("pronunciation",0,2,"head")])
        third = Segment("3",20000,30000)
        project = Project(segments=[first,second,third])
        project.set_segment_range(first.id,0,12500,30000)
        self.assertEqual([(s.start,s.end) for s in project.segments],[(0,12500),(12500,21500),(21500,31500)])
        project.set_segment_range(first.id,0,8000,30000)
        self.assertEqual(second.start,8000)
        self.assertEqual((second.end,third.start,third.end),(17000,17000,27000))
        self.assertEqual(second.pronunciation,"헬로")
        self.assertEqual(second.marks[0].kind,"head")
        self.assertEqual(Project.from_dict(project.to_dict()).segments[1].start,8000)

    def test_first_phrase_can_expand_to_40_seconds_beyond_later_placeholders(self):
        first,second,third = Segment("1",0,10000),Segment("2",10000,20000),Segment("3",22000,30000)
        project = Project(segments=[first,second,third])
        project.set_segment_range(first.id,0,40000,45000)
        self.assertEqual([(s.start,s.end) for s in project.segments],[(0,40000),(40000,50000),(52000,60000)])
        project.set_segment_range(second.id,40000,42000,45000)
        self.assertEqual([(s.start,s.end) for s in project.segments],[(0,40000),(40000,42000),(42000,50000)])

    def test_invalid_shift_is_atomic(self):
        first,second = Segment("1",0,10000),Segment("2",10000,20000)
        project = Project(segments=[first,second])
        for end in (550,30001):
            with self.assertRaises(ValueError):
                project.set_segment_range(first.id,500,end,30000)
            self.assertEqual((first.start,first.end,second.start,second.end),(0,10000,10000,20000))
        project.set_segment_range(first.id,0,19900,30000)
        self.assertEqual(second.end-second.start,10000)

    def test_shift_past_storage_limit_is_atomic(self):
        first,second = Segment("1",0,10000),Segment("2",10000,7*24*3600*1000)
        project = Project(segments=[first,second])
        with self.assertRaises(ValueError):
            project.set_segment_range(first.id,0,40000)
        self.assertEqual((first.end,second.start,second.end),(10000,10000,7*24*3600*1000))

    def test_start_only_edit_does_not_join_gaps_and_last_end_is_editable(self):
        first,second = Segment("1",0,10000),Segment("2",11000,20000)
        project = Project(segments=[first,second])
        project.set_segment_range(first.id,500,10000,30000)
        self.assertEqual(second.start,11000)
        project.set_segment_range(second.id,11000,23000,30000)
        self.assertEqual(first.end,10000)
        self.assertEqual(second.end,23000)

    def test_times_and_invalid_inputs(self):
        self.assertEqual(parse_time("1:02.50"),62500)
        self.assertEqual(parse_time("62.5"),62500)
        self.assertEqual(format_time(59999),"1:00.00")
        for value in ("-1","1:60","NaN","1:2:3"):
            with self.assertRaises(ValueError):
                parse_time(value)

    def test_bulk_both_formats_and_track_bounds(self):
        for text in ("Hello | 헬로 | 안녕\nFriend | 프렌드 | 친구","Hello\n헬로\n안녕\n\nFriend\n프렌드\n친구"):
            segments = import_lyrics(text,500,1000,2500)
            self.assertEqual([(s.start,s.end) for s in segments],[(500,1500),(1500,2500)])
            self.assertEqual(segments[1].meaning,"친구")
        self.assertEqual(import_lyrics("Hello | 헬로 | 안녕",0,2000,1000)[0].end,2000)
        with self.assertRaises(ValueError):
            import_lyrics("only two | items",0,1000)

    def test_quoted_multiline_sheet_with_extra_blank_lines_and_pending_times(self):
        first = "小さな音を描こう\n치이사나 오토오 에가코-\n작은 소리를 그려 보자"
        last = "練習ノート\n렌슈- 노-토\n연습 노트"
        text = '"'+first+'\n\n\n'+last+'\n"'
        rows = import_lyrics(text.replace("\n","\r\n"),200000,10000,205000)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0].original,"小さな音を描こう")
        self.assertEqual(rows[1].meaning,"연습 노트")
        self.assertEqual(rows[-1].end,220000)
        with self.assertRaisesRegex(ValueError,"2번째 소절"):
            import_lyrics(first+"\n\n잘못된 소절\n두 줄",0,10000)
        with self.assertRaises(ValueError):
            import_lyrics(first,-1,10000)

    def test_invisible_blank_lines_and_unicode_line_breaks(self):
        first = "さあ　音を描こう？\n사아 오토오 에가코-\n자 소리를 그려 볼까?"
        following = "Note 小さな丸を　ここに\nNote 치이사나 마루오 코코니\n노트 작은 동그라미를 여기에"
        for separator in ("\u200b"," \u200b\u00a0","\ufeff","\u2060"):
            for newline in ("\n","\r\n","\u2028","\u2029"):
                value = (first+"\n"+separator+"\n"+following).replace("\n",newline)
                rows = import_lyrics(value,0,10000)
                self.assertEqual(len(rows),2)
                self.assertEqual(rows[0].original,first.splitlines()[0])
                self.assertEqual(rows[1].meaning,following.splitlines()[2])

    def test_project_roundtrip_including_vocal_marks(self):
        segment = Segment("후렴",1000,3000,"Hello","헬로","안녕",marks=[VocalMark("pronunciation",0,2,"head","가볍게")],directing_note="마지막에 힘 빼기")
        project = Project("song.wav",[segment],segment.id,lines=dict(original=False,pronunciation=True,meaning=False))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"연습.json"
            project.save(path)
            loaded = Project.load(path)
            self.assertEqual(loaded.segments,project.segments)
            self.assertEqual(loaded.lines,project.lines)
            self.assertEqual(loaded.audio_path,str(Path(folder)/"song.wav"))
            self.assertFalse(path.with_name(path.name+".tmp").exists())

    def test_reject_invalid_ranges_and_mark_locations(self):
        data = Project(segments=[Segment("a",0,1000,pronunciation="가")]).to_dict()
        data["segments"][0]["marks"] = [dict(line="pronunciation",start=0,end=8,kind="breath")]
        with self.assertRaises(ValueError):
            Project.from_dict(data)
        data["segments"][0]["marks"] = []
        data["segments"][0]["end"] = -1
        with self.assertRaises(ValueError):
            Project.from_dict(data)

    def test_marks_rebase_and_remove_deleted_text(self):
        marks = [VocalMark("pronunciation",2,4,"vibrato")]
        shifted = rebase_marks(marks,"pronunciation","가 나다","와 가 나다")
        self.assertEqual((shifted[0].start,shifted[0].end),(4,6))
        extended = rebase_marks(marks,"pronunciation","가 나다","가 나아다")
        self.assertEqual((extended[0].start,extended[0].end),(2,5))
        self.assertEqual(rebase_marks(marks,"pronunciation","가 나다","가 "),[])

    def test_html_escapes_user_text_and_symbols_and_point_marks(self):
        text = "<가>&"
        marks = [VocalMark("pronunciation",0,0,"crescendo"),VocalMark("pronunciation",4,4,"break")]
        rendered = marked_html(text,marks,"pronunciation")
        self.assertIn("&lt;가&gt;&amp;",rendered)
        self.assertIn('>&lt;</span>',rendered)
        self.assertIn('>//</span>',rendered)
        self.assertNotIn("〔",rendered)

    def test_unicode_utf16_marks(self):
        s = Segment("a",0,1000,pronunciation="🎵가",marks=[VocalMark("pronunciation",2,3,"breath")])
        self.assertIn("가",marked_html(s.pronunciation,s.marks,"pronunciation"))
        Project.from_dict(Project(segments=[s]).to_dict())
        s.marks[0].start = 1
        with self.assertRaises(ValueError):
            Project.from_dict(Project(segments=[s]).to_dict())


if __name__ == "__main__":
    unittest.main()
