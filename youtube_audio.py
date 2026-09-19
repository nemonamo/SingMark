"""YouTube audio fetcher. Run as a separate process; stdout is JSON lines."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import sys
import time
from urllib.parse import parse_qs, urlsplit


def normalize_youtube_url(value: str) -> tuple[str, str]:
    value = value.strip()
    if not value or len(value) > 4096:
        raise ValueError("유튜브 동영상 링크를 입력하세요.")
    if "://" not in value:
        value = "https://" + value
    parsed = urlsplit(value)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("https", "http") or parsed.username or parsed.password or parsed.port not in (None,80,443):
        raise ValueError("올바른 유튜브 링크를 입력하세요.")
    parts = parsed.path.strip("/").split("/")
    if host in ("youtu.be", "www.youtu.be"):
        video_id = parts[0] if len(parts) == 1 else ""
    elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com", "www.youtube-nocookie.com"):
        if parsed.path.rstrip("/") == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        elif len(parts) == 2 and parts[0] in ("shorts", "embed", "live", "v"):
            video_id = parts[1]
        else:
            video_id = ""
    else:
        raise ValueError("youtube.com 또는 youtu.be 동영상 링크만 지원합니다.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("동영상 링크를 넣어주세요. 채널이나 재생목록 링크는 지원하지 않습니다.")
    return f"https://www.youtube.com/watch?v={video_id}", video_id


def cached_audio(folder: Path, url: str):
    try:
        data = json.loads((folder / "audio.json").read_text(encoding="utf-8"))
        filename = data.get("filename")
        if not isinstance(filename,str) or Path(filename).name != filename:
            return None
        path = (folder / filename).resolve()
        if path.parent != folder.resolve() or path.suffix.lower() not in (".m4a", ".webm", ".mp4", ".opus", ".ogg", ".mp3"):
            return None
        if data.get("url") != url or not path.is_file() or path.stat().st_size != data.get("size") or path.stat().st_size == 0:
            return None
        if not isinstance(data.get("title"),str):
            return None
        return {"path":str(path), "title":data["title"], "url":url, "cached":True}
    except (OSError,ValueError,TypeError,AttributeError):
        return None


def download_audio(url: str, cache_dir: Path, report=lambda event:None, ydl_factory=None):
    url,video_id = normalize_youtube_url(url)
    folder = cache_dir.resolve() / video_id / "best-audio-v2"
    cached = cached_audio(folder,url)
    if cached:
        report({"type":"status", "message":"저장된 오디오를 불러오는 중…"})
        return cached
    if ydl_factory is None:
        try:
            from yt_dlp import YoutubeDL
        except ImportError as error:
            raise RuntimeError('유튜브 기능 설치가 필요합니다. python -m pip install "yt-dlp[default]"') from error
        ydl_factory = YoutubeDL
    runtimes = {}
    for name in ("deno", "node"):
        executable = shutil.which(name)
        if executable:
            runtimes[name] = {"path":executable}
    if not runtimes:
        raise RuntimeError("유튜브를 불러오려면 Node.js 22 이상 또는 Deno가 필요합니다. 파일 재생은 계속 사용할 수 있습니다.")
    folder.mkdir(parents=True,exist_ok=True)
    last_report = 0.0
    finished_path = None

    def progress(data):
        nonlocal last_report,finished_path
        status = data.get("status")
        if status == "finished":
            finished_path = data.get("filename")
            report({"type":"status", "message":"오디오 확인 중…"})
        elif status == "downloading" and time.monotonic()-last_report >= 0.15:
            last_report = time.monotonic()
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            downloaded = data.get("downloaded_bytes",0)
            percent = min(99,round(downloaded/total*100)) if total else None
            report({"type":"progress", "percent":percent, "downloaded":downloaded})

    class Logger:
        def debug(self,message):
            pass
        def info(self,message):
            pass
        def warning(self,message):
            pass
        def error(self,message):
            pass  # The exception is returned once, without leaking signed media URLs.

    def reject_live(info, *, incomplete=False):
        if info.get("is_live") or info.get("live_status") in ("is_live","is_upcoming","post_live"):
            raise ValueError("진행 중이거나 준비 중인 라이브 방송은 지원하지 않습니다. 업로드된 동영상을 선택하세요.")

    options = {
        "format":"bestaudio/best[acodec!=none]",
        "outtmpl":str(folder / (video_id + ".%(ext)s")),
        "noplaylist":True,
        "quiet":True,
        "no_warnings":True,
        "noprogress":True,
        "logger":Logger(),
        "progress_hooks":[progress],
        "match_filter":reject_live,
        "js_runtimes":runtimes,
        "socket_timeout":20,
        "retries":2,
        "fragment_retries":2,
        "overwrites":False,
        "continuedl":True,
        "windowsfilenames":True,
    }
    report({"type":"status", "message":"유튜브 동영상 정보를 확인하는 중…"})
    with ydl_factory(options) as ydl:
        info = ydl.extract_info(url,download=True)
        if not isinstance(info,dict) or info.get("_type") in ("playlist","multi_video"):
            raise ValueError("단일 동영상의 오디오를 찾지 못했습니다.")
        path = Path(finished_path or ydl.prepare_filename(info)).resolve()
        title = str(info.get("title") or video_id)
    if path.parent != folder.resolve() or not path.is_file() or path.stat().st_size == 0 or path.suffix.lower() not in (".m4a",".webm",".mp4",".opus",".ogg",".mp3"):
        raise RuntimeError("다운로드가 완료된 오디오 파일을 확인하지 못했습니다. 다시 시도하세요.")
    metadata = {"url":url,"title":title,"filename":path.name,"size":path.stat().st_size}
    temp = folder / "audio.json.tmp"
    temp.write_text(json.dumps(metadata,ensure_ascii=False),encoding="utf-8")
    temp.replace(folder / "audio.json")
    return {"path":str(path),"title":title,"url":url,"cached":False}


def friendly_error(error):
    text = str(error)
    lower = text.lower()
    if any(word in lower for word in ("sign in", "confirm you're", "login", "cookies")):
        return "유튜브에서 로그인 또는 본인 확인을 요구했습니다. 다른 공개 동영상이나 로컬 파일을 이용하세요."
    if any(word in lower for word in ("private video", "unavailable", "removed", "not available", "members-only")):
        return "이 동영상에 접근할 수 없습니다. 공개 여부와 지역 제한, 링크를 확인하세요."
    if any(word in lower for word in ("timed out", "network", "connection", "resolve")):
        return "유튜브 연결에 실패했습니다. 인터넷 연결을 확인하고 다시 시도하세요."
    # Keep error details useful without displaying transient signed request URLs.
    text = re.sub(r"https?://\S+", "[URL]",text)
    return text.removeprefix("ERROR: ")[:700]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url",required=True)
    parser.add_argument("--cache-dir",type=Path,required=True)
    args = parser.parse_args()
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    def emit(event):
        print(json.dumps(event,ensure_ascii=False),flush=True)
    try:
        result = download_audio(args.url,args.cache_dir,emit)
        emit({"type":"complete",**result})
        return 0
    except Exception as error:
        emit({"type":"error","message":friendly_error(error)})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
