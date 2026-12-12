"""Bounded UTF-8 persistence with replace-on-success writes."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

LIMIT = 10 * 1024 * 1024


def read_sheet(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("연습 파일은 10MB 이하만 지원합니다.")
    try:
        result = json.loads(data.decode("utf-8-sig"))
    except (UnicodeError, RecursionError, json.JSONDecodeError) as exc:
        raise ValueError("연습 파일이 손상되었습니다. 다른 JSON 파일을 선택하세요.") from exc
    if not isinstance(result, dict):
        raise ValueError("올바른 연습 파일이 아닙니다.")
    return result


def write_sheet(path: Path, sheet: dict[str, Any]) -> None:
    payload = json.dumps(sheet, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(
        "utf-8"
    )
    if len(payload) > LIMIT:
        raise ValueError("저장 용량 10MB를 초과했습니다. 연습 파일을 나눠 주세요.")
    path.parent.mkdir(exist_ok=True, parents=True)
    pending = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".singmark-", delete=False) as stream:
            pending = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        pending.replace(path)
    finally:
        if pending:
            pending.unlink(missing_ok=True)
