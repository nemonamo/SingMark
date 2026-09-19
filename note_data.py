"""Validation for portable, fixed-coordinate drawing data."""
from copy import deepcopy
import math
import re


def validate_notes(notes):
    if not isinstance(notes,list) or len(notes)>1000:
        raise ValueError("자유 노트는 소절당 최대 1,000개까지 저장할 수 있습니다.")
    for note in notes:
        if not isinstance(note,dict) or note.get("kind") not in ("pen","line","arrow","ellipse","text"):
            raise ValueError("자유 노트의 도구 형식이 올바르지 않습니다.")
        if not isinstance(note.get("color"),str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",note["color"]):
            raise ValueError("자유 노트의 색상이 올바르지 않습니다.")
        width = note.get("width")
        if type(width) not in (int,float) or not math.isfinite(width) or not 1<=width<=20:
            raise ValueError("자유 노트의 선 굵기가 올바르지 않습니다.")
        points = note.get("points")
        if not isinstance(points,list) or not 1<=len(points)<=10000:
            raise ValueError("자유 노트의 좌표가 올바르지 않습니다.")
        for point in points:
            if not isinstance(point,list) or len(point)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in point) or not (0<=point[0]<=1000 and 0<=point[1]<=460):
                raise ValueError("자유 노트 좌표가 가사지 범위를 벗어납니다.")
        if note["kind"] in ("line","arrow","ellipse") and len(points)!=2:
            raise ValueError("도형의 좌표는 두 개여야 합니다.")
        if note["kind"] == "text":
            if not isinstance(note.get("text"),str) or len(note["text"])>5000 or type(note.get("size")) is not int or not 10<=note["size"]<=60:
                raise ValueError("자유 메모의 내용이나 크기가 올바르지 않습니다.")
    return deepcopy(notes)
