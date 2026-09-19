import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from youtube_audio import cached_audio, download_audio, friendly_error, normalize_youtube_url
from practice import Project

VIDEO_ID = "YE7VzlLtp-4"
URL = f"https://www.youtube.com/watch?v={VIDEO_ID}"


class YouTubeTests(unittest.TestCase):
    def test_supported_links_strip_playlists_timestamps_and_tracking(self):
        links = [URL+"&list=abc&t=3",f"https://youtu.be/{VIDEO_ID}?si=share",f"youtube.com/shorts/{VIDEO_ID}",
                 f"https://music.youtube.com/watch?v={VIDEO_ID}",f"https://www.youtube-nocookie.com/embed/{VIDEO_ID}",
                 f"https://m.youtube.com/live/{VIDEO_ID}"]
        for link in links:
            self.assertEqual(normalize_youtube_url(link),(URL,VIDEO_ID))

    def test_invalid_or_non_video_links_are_rejected(self):
        for link in ("", "https://youtube.com/playlist?list=x", "https://youtube.com/@artist", "https://evil.youtube.com/watch?v="+VIDEO_ID,
                     "https://youtube.com.evil.test/watch?v="+VIDEO_ID, "file:///test", "https://user:pass@youtube.com/watch?v="+VIDEO_ID,
                     "https://youtu.be/../../a", "https://youtube.com:9000/watch?v="+VIDEO_ID):
            with self.assertRaises(ValueError,msg=link):
                normalize_youtube_url(link)

    def test_download_manifest_and_offline_cache_reuse(self):
        with tempfile.TemporaryDirectory() as folder:
            events,captured = [],{}
            class FakeDownloader:
                def __init__(self,options): captured.update(options)
                def __enter__(self): return self
                def __exit__(self,*args): pass
                def extract_info(self,url,download):
                    self.path = Path(captured["outtmpl"].replace("%(ext)s","m4a"))
                    self.path.write_bytes(b"test audio")
                    for hook in captured["progress_hooks"]:
                        hook({"status":"downloading","downloaded_bytes":5,"total_bytes":10})
                        hook({"status":"finished","filename":str(self.path)})
                    return {"title":"테스트 곡","id":VIDEO_ID}
                def prepare_filename(self,info): return str(self.path)
            with patch("youtube_audio.shutil.which",return_value="node.exe"):
                result = download_audio(URL,Path(folder),events.append,FakeDownloader)
            self.assertFalse(result["cached"])
            self.assertEqual(result["title"],"테스트 곡")
            self.assertTrue(captured["noplaylist"])
            self.assertEqual(captured["format"],"bestaudio/best[acodec!=none]")
            self.assertTrue(any(e["type"] == "progress" for e in events))
            with patch("youtube_audio.shutil.which",side_effect=AssertionError("cache must not need network or runtime")):
                cached = download_audio(URL,Path(folder),events.append)
            self.assertTrue(cached["cached"])
            Path(result["path"]).write_bytes(b"broken")
            self.assertIsNone(cached_audio(Path(folder)/VIDEO_ID/"best-audio-v2",URL))

    def test_manifest_cannot_escape_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"audio.json").write_text(json.dumps(dict(url=URL,title="x",filename="../song.m4a",size=4)),encoding="utf-8")
            self.assertIsNone(cached_audio(root,URL))

    def test_source_metadata_old_and_new_project_compatibility(self):
        project = Project(audio_path="a.m4a",source_url=URL,audio_title="노래 제목")
        self.assertEqual(Project.from_dict(project.to_dict()).source_url,URL)
        old = project.to_dict()
        del old["source_url"]
        del old["audio_title"]
        self.assertEqual(Project.from_dict(old).source_url,"")

    def test_friendly_failures(self):
        self.assertIn("로그인",friendly_error(Exception("Sign in to confirm you're not a bot")))
        self.assertIn("접근",friendly_error(Exception("Private video unavailable")))
        self.assertNotIn("token",friendly_error(Exception("HTTP error https://media.test/?token=secret")))


if __name__ == "__main__":
    unittest.main()
