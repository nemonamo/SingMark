"""Project data and lyric import; all times are integer milliseconds."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import math
from pathlib import Path
import re
import uuid
import html
import colorsys


MARK_KINDS = {
    "breath": ("숨표", "v", "#dcecf7"),
    "quick_breath": ("짧은 숨", "'", "#dcecf7"),
    "audible_breath": ("숨소리", "(h)", "#dcecf7"),
    "no_breath": ("호흡 금지", "x", "#dcecf7"),
    "inhale": ("들숨", "↓", "#dcecf7"),
    "exhale": ("날숨", "↑", "#dcecf7"),
    "vibrato": ("바이브레이션", "~", "#eee1f7"),
    "head": ("두성", "H.V", "#e1e6fc"),
    "chest": ("진성", "Chest", "#f7e6d5"),
    "falsetto": ("가성", "Fal", "#e9e3fa"),
    "mix": ("믹스", "Mix", "#e0eaf6"),
    "bend": ("벤딩", "↗", "#f6e2e8"),
    "fall": ("폴 다운", "↘", "#f6e2e8"),
    "straight": ("스트레이트", "─", "#eee1f7"),
    "run": ("런·꺾기", "↷", "#eee1f7"),
    "staccato": ("스타카토", "·", "#f7e6d5"),
    "accent": ("악센트", ">", "#f7e6d5"),
    "tenuto": ("길게 유지", "__", "#f7e6d5"),
    "emphasis": ("발음 강조", "○", "#f7e6d5"),
    "diction": ("발음 교정", "Aa", "#f7e6d5"),
    "humming": ("허밍", "(H)", "#e1e6fc"),
    "airy": ("에어리", "Air", "#e1e6fc"),
    "edge": ("엣지", "Edge", "#e1e6fc"),
    "cry": ("울먹임", "Cry", "#e1e6fc"),
    "crescendo": ("점점 크게", "<", "#f7dfda"),
    "decrescendo": ("점점 작게", ">", "#e6eed7"),
    "strong": ("강하게", "f", "#f7dfda"),
    "soft": ("여리게", "p", "#e6eed7"),
    "break": ("완전 정적", "//", "#eee8d8"),
    "connect": ("잇기", "⌒", "#d9efe5"),
    "cut": ("끊기", "|", "#eee8d8"),
}

MARK_GROUPS = {
    "호흡": ("breath","quick_breath","audible_breath","no_breath","inhale","exhale","connect"),
    "음정·벤딩": ("bend","fall","vibrato","straight","run"),
    "발음·어택": ("staccato","accent","tenuto","emphasis","diction","cut"),
    "발성·톤": ("humming","falsetto","head","mix","chest","airy","edge","cry"),
    "강약·감정": ("crescendo","decrescendo","soft","strong","break"),
}


def utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def utf16_slice(text: str, start: int, end: int) -> str:
    return text.encode("utf-16-le")[start*2:end*2].decode("utf-16-le")


def mark_symbol_color(kind: str, dark: bool = False) -> str:
    color = MARK_KINDS[kind][2].lstrip("#")
    rgb = [int(color[i:i+2],16)/255 for i in (0,2,4)]
    hue,lightness,saturation = colorsys.rgb_to_hls(*rgb)
    rgb = colorsys.hls_to_rgb(hue,0.73 if dark else 0.36,max(0.65,saturation))
    return "#"+"".join(f"{round(channel*255):02x}" for channel in rgb)


def marked_html(text: str, marks: list, line: str, dark: bool = False) -> str:
    active = [m for m in marks if m.line == line]
    boundaries = sorted({0,utf16_length(text),*(m.start for m in active),*(m.end for m in active)})
    chunks = []
    for index,start in enumerate(boundaries):
        for m in active:
            if m.start == start:
                name,symbol,color = MARK_KINDS[m.kind]
                chunks.append(f'<span style="color:{mark_symbol_color(m.kind,dark)};font-weight:bold;" title="{html.escape(m.note or name,quote=True)}">{html.escape(symbol)}</span>')
        if index == len(boundaries)-1:
            break
        end = boundaries[index+1]
        content = html.escape(utf16_slice(text,start,end)).replace("\n","<br>")
        covering = [m for m in active if m.start <= start and m.end >= end]
        if covering:
            color = MARK_KINDS[covering[-1].kind][2]
            content = f'<span style="background-color:{color};color:#273b30;text-decoration:underline;">{content}</span>'
        chunks.append(content)
    return "".join(chunks)


def rebase_marks(marks: list, line: str, old: str, new: str) -> list:
    """Keep unaffected marks and expand marks when typing inside them."""
    prefix = 0
    while prefix < min(len(old),len(new)) and old[prefix] == new[prefix]:
        prefix += 1
    suffix = 0
    while suffix < min(len(old)-prefix,len(new)-prefix) and old[len(old)-1-suffix] == new[len(new)-1-suffix]:
        suffix += 1
    start = utf16_length(old[:prefix])
    removed_end = utf16_length(old[:len(old)-suffix] if suffix else old)
    inserted_end = utf16_length(new[:len(new)-suffix] if suffix else new)
    delta = inserted_end-removed_end
    result = []
    for m in marks:
        copy = VocalMark(m.line,m.start,m.end,m.kind,m.note)
        if m.line != line or m.end <= start:
            result.append(copy)
        elif m.start >= removed_end:
            copy.start += delta
            copy.end += delta
            result.append(copy)
        elif start == removed_end:
            copy.end += delta
            result.append(copy)
        # Replacing/deleting marked text removes that mark instead of misplacing it.
    return result


@dataclass
class VocalMark:
    line: str
    start: int
    end: int
    kind: str
    note: str = ""

    @classmethod
    def from_dict(cls, data, texts):
        if not isinstance(data, dict):
            raise ValueError("보컬 마킹 데이터가 올바르지 않습니다.")
        line, kind = data.get("line"), data.get("kind")
        if line not in ("original", "pronunciation", "meaning") or kind not in MARK_KINDS:
            raise ValueError("지원하지 않는 보컬 마킹입니다.")
        start, end = data.get("start"), data.get("end")
        if type(start) is not int or type(end) is not int or not 0 <= start <= end <= utf16_length(texts[line]):
            raise ValueError("보컬 마킹 위치가 가사 범위를 벗어납니다.")
        try:
            utf16_slice(texts[line],0,start)
            utf16_slice(texts[line],start,end)
        except UnicodeDecodeError as error:
            raise ValueError("보컬 마킹이 문자 중간에 위치합니다.") from error
        note = data.get("note", "")
        if not isinstance(note, str) or len(note) > 10000:
            raise ValueError("보컬 메모가 올바르지 않습니다.")
        return cls(line,start,end,kind,note)


def format_time(ms: int) -> str:
    centiseconds = max(0, round(ms / 10))
    minutes, rest = divmod(centiseconds, 6000)
    seconds, fraction = divmod(rest, 100)
    return f"{minutes}:{seconds:02}.{fraction:02}"


def parse_time(text: str) -> int:
    text = text.strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        seconds = float(text)
    else:
        match = re.fullmatch(r"(\d+):([0-5]?\d(?:\.\d+)?)", text)
        if not match:
            raise ValueError("시간은 0:12.50 또는 12.5 형식으로 입력하세요.")
        seconds = int(match[1]) * 60 + float(match[2])
    if not math.isfinite(seconds) or seconds > 7 * 86400:
        raise ValueError("시간이 너무 큽니다.")
    return round(seconds * 1000)


def validate_range(start: int, end: int, duration: int = 0) -> None:
    if type(start) is not int or type(end) is not int or start < 0 or end - start < 100:
        raise ValueError("끝 시간은 시작 시간보다 0.1초 이상 뒤여야 합니다.")
    if end > 7 * 86400 * 1000:
        raise ValueError("구간 시간이 너무 큽니다.")
    if duration and end > duration:
        raise ValueError(f"끝 시간이 노래 길이({format_time(duration)})를 넘습니다.")


def end_fade_gain(position: int, end: int, rate: float = 1.0, start: int = 0) -> float:
    """Linear 300 ms fade in listening time; shorter loops use their full length."""
    if end <= start:
        return 1.0
    fade_span = min(300 * max(0.01,rate),end-start)
    return max(0.0,min(1.0,(end-position)/fade_span))


@dataclass
class Segment:
    title: str
    start: int
    end: int
    original: str = ""
    pronunciation: str = ""
    meaning: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    marks: list[VocalMark] = field(default_factory=list)
    directing_note: str = ""
    free_notes: list[dict] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> Segment:
        if not isinstance(data, dict):
            raise ValueError("구간 데이터가 올바르지 않습니다.")
        validate_range(data.get("start"), data.get("end"))
        values = {}
        for key in ("title", "original", "pronunciation", "meaning", "id"):
            value = data.get(key, uuid.uuid4().hex if key == "id" else "")
            if not isinstance(value, str) or len(value) > 50000:
                raise ValueError("가사 데이터가 올바르지 않습니다.")
            values[key] = value
        raw_marks = data.get("marks", [])
        if not isinstance(raw_marks, list) or len(raw_marks) > 2000:
            raise ValueError("보컬 마킹 목록이 올바르지 않습니다.")
        note = data.get("directing_note", "")
        if not isinstance(note, str) or len(note) > 50000:
            raise ValueError("디렉팅 노트가 올바르지 않습니다.")
        marks = [VocalMark.from_dict(m, values) for m in raw_marks]
        from note_data import validate_notes
        return cls(start=data["start"], end=data["end"], marks=marks, directing_note=note, free_notes=validate_notes(data.get("free_notes",[])), **values)


@dataclass
class Project:
    audio_path: str = ""
    segments: list[Segment] = field(default_factory=list)
    selected_id: str | None = None
    loop: bool = False
    speed: float = 1.0
    lines: dict[str, bool] = field(default_factory=lambda: dict(original=True, pronunciation=True, meaning=True))
    source_url: str = ""
    audio_title: str = ""

    def selected(self) -> Segment | None:
        return next((s for s in self.segments if s.id == self.selected_id), None)

    def validate_segment_range(self, segment_id: str, start: int, end: int, duration: int = 0):
        validate_range(start,end)
        index = next((i for i,s in enumerate(self.segments) if s.id == segment_id),None)
        if index is None:
            raise ValueError("수정할 구간을 찾을 수 없습니다.")
        segment = self.segments[index]
        # Imported lyric times may still extend beyond the song. Validate only
        # the boundary being changed; untouched placeholders must not block timing.
        if duration and start != segment.start and start >= duration:
            raise ValueError(f"시작 시간은 노래 끝({format_time(duration)})보다 앞이어야 합니다.")
        if duration and end != segment.end and end > duration:
            raise ValueError(f"끝 시간이 노래 길이({format_time(duration)})를 넘습니다.")
        following = self.segments[index+1] if index+1 < len(self.segments) else None
        if following is not None and end != segment.end:
            try:
                validate_range(end,following.end)
            except ValueError as error:
                raise ValueError(f'다음 구간 “{following.title}”의 시작도 함께 변경됩니다. '
                                 f'다음 구간 끝({format_time(following.end)})보다 0.1초 이상 앞을 선택하세요.') from error

    def set_segment_range(self, segment_id: str, start: int, end: int, duration: int = 0):
        # Validate both intervals first so a rejected boundary never leaves a partial update.
        self.validate_segment_range(segment_id,start,end,duration)
        index = next(i for i,s in enumerate(self.segments) if s.id == segment_id)
        segment = self.segments[index]
        if end != segment.end and index+1 < len(self.segments):
            self.segments[index+1].start = end
        segment.start,segment.end = start,end

    def to_dict(self) -> dict:
        return {"version": 1, **asdict(self)}

    @classmethod
    def from_dict(cls, data: dict) -> Project:
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError("지원하는 연습 파일이 아닙니다.")
        rows = data.get("segments")
        if not isinstance(rows, list) or len(rows) > 2000:
            raise ValueError("구간 목록이 올바르지 않습니다. 최대 2,000개까지 지원합니다.")
        audio_path = data.get("audio_path", "")
        if not isinstance(audio_path, str) or len(audio_path) > 32000:
            raise ValueError("오디오 경로가 올바르지 않습니다.")
        segments = [Segment.from_dict(s) for s in rows]
        if len({s.id for s in segments}) != len(segments):
            raise ValueError("중복된 구간 ID가 있습니다.")
        selected_id = data.get("selected_id")
        if selected_id not in {s.id for s in segments}:
            selected_id = None
        speed = data.get("speed", 1.0)
        if type(speed) not in (int, float) or speed not in (0.5, 0.65, 0.75, 0.85, 1.0, 1.1, 1.25):
            speed = 1.0
        raw_lines = data.get("lines", {})
        if not isinstance(raw_lines, dict):
            raise ValueError("가사 표시 설정이 올바르지 않습니다.")
        lines = {k: raw_lines.get(k) is not False for k in ("original", "pronunciation", "meaning")}
        metadata = {}
        for key in ("source_url","audio_title"):
            value = data.get(key,"")
            if not isinstance(value,str) or len(value) > 10000:
                raise ValueError("노래 출처 정보가 올바르지 않습니다.")
            metadata[key] = value
        return cls(audio_path, segments, selected_id, data.get("loop") is True, speed, lines, **metadata)

    @classmethod
    def load(cls, path: Path) -> Project:
        if path.stat().st_size > 10 * 1024 * 1024:
            raise ValueError("연습 파일은 10MB 이하만 지원합니다.")
        project = cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
        if project.audio_path and not Path(project.audio_path).is_absolute():
            project.audio_path = str((path.parent / project.audio_path).resolve())
        return project

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp")
        try:
            temp.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def import_lyrics(text: str, start: int, length: int, duration: int = 0, offset: int = 0) -> list[Segment]:
    # Rich-text/web clipboard content may place zero-width characters on an
    # otherwise blank separator line. Normalize line breaks without altering
    # invisible characters inside actual lyrics (e.g. joined emoji).
    invisible_separators = str.maketrans("","","\u200b\ufeff\u2060")
    text = "\n".join(line if line.translate(invisible_separators).strip() else ""
                     for line in text.lstrip("\ufeff").splitlines()).strip()
    if not text:
        raise ValueError("가사를 입력하세요.")
    def parse_rows(value):
        if "|" in value:
            return [[p.strip() for p in line.split("|")] for line in value.splitlines() if line.strip()]
        return [[p.strip() for p in block.splitlines()] for block in re.split(r"\n\s*\n",value)]
    rows = parse_rows(text)
    # Pasted messages often wrap the entire sheet in quotes, with the closing
    # quote alone on the last line. Only unwrap when it repairs the structure.
    if any(len(row) != 3 for row in rows):
        for opening,closing in (("\"","\""),("'","'"),("“","”"),("‘","’")):
            if text.startswith(opening) and text.endswith(closing):
                candidate = parse_rows(text[1:-1].strip())
                if candidate and all(len(row) == 3 for row in candidate):
                    rows = candidate
                    break
    if any(len(row) != 3 for row in rows):
        index = next(i for i,row in enumerate(rows) if len(row) != 3)
        raise ValueError(f"{index+1}번째 소절에 {len(rows[index])}개 항목이 있습니다. 원어·발음·뜻의 세 항목이 필요해요.\n각 소절을 세 줄씩 입력하고 소절 사이를 빈 줄로 구분하세요.")
    if len(rows) + offset > 2000:
        raise ValueError("최대 2,000개 구간까지 지원합니다.")
    # These are placeholders to be timed while listening, not final cue points.
    validate_range(start, start + length)
    validate_range(start, start + length * len(rows))
    return [Segment(f"구간 {offset+i+1}", start+i*length, start+(i+1)*length, *row) for i, row in enumerate(rows)]
