"""Pure timing and selection services. Time units are integer milliseconds."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from practice import Project, Segment

Bounds = tuple[int, int]
Snapshot = dict[str, Bounds]


class CueIndex:
    def __init__(self, rows: list[Segment]):
        self.rows = rows
        self.starts = [row.start for row in rows]
        self.by_id = {row.id: i for i, row in enumerate(rows)}
        self.disjoint = all(a.end <= b.start for a, b in zip(rows, rows[1:]))

    def get(self, key: str | None) -> Segment | None:
        pos = self.by_id.get(key) if key else None
        return self.rows[pos] if pos is not None else None

    def at(self, ms: int) -> Segment | None:
        if not self.rows:
            return None
        if self.disjoint:
            return self.rows[max(0, bisect_right(self.starts, ms) - 1)]
        # Older sheets can contain overlapping or unordered phrases.
        previous = None
        for cue in self.rows:
            if cue.start <= ms < cue.end:
                return cue
            if cue.start <= ms and (previous is None or cue.start > previous.start):
                previous = cue
        return previous or min(self.rows, key=lambda row: row.start)


def plan_edit(
    project: Project, key: str, start: int, end: int, duration: int
) -> list[tuple[Segment, Bounds]]:
    from practice import format_time, validate_range

    validate_range(start, end)
    rows = project.segments
    i = next((n for n, row in enumerate(rows) if row.id == key), -1)
    if i < 0:
        raise ValueError("수정할 구간을 찾을 수 없습니다.")
    cue = rows[i]
    if duration and ((start != cue.start and start >= duration) or (end != cue.end and end > duration)):
        raise ValueError(f"노래 길이({format_time(duration)}) 안에서 시간을 지정하세요.")
    edits = [(cue, (start, end))]
    if end != cue.end and i + 1 < len(rows):
        shift = end - rows[i + 1].start
        if shift:
            for other in rows[i + 1 :]:
                bounds = other.start + shift, other.end + shift
                validate_range(*bounds)
                edits.append((other, bounds))
    return edits


@dataclass(frozen=True)
class TimingCommand:
    target: str | None
    before: Bounds
    after: Bounds
    changes: dict[str, tuple[Bounds, Bounds]]


class History:
    def __init__(self) -> None:
        self.undo: list[TimingCommand] = []
        self.redo: list[TimingCommand] = []

    def record(self, project: Project, snapshot: Snapshot, before: Bounds, after: Bounds) -> None:
        changes = {}
        for s in project.segments:
            current = (s.start, s.end)
            old = snapshot.get(s.id, current)
            if old != current:
                changes[s.id] = (old, current)
        if changes or before != after:
            self.undo.append(TimingCommand(project.selected_id, before, after, changes))
            del self.undo[:-100]
            self.redo.clear()

    def restore(self, project: Project, forward: bool) -> Bounds | None:
        src, dst = (self.redo, self.undo) if forward else (self.undo, self.redo)
        if not src:
            return None
        action = src[-1]
        rows = {s.id: s for s in project.segments}
        if not rows.keys() >= action.changes.keys():
            raise ValueError("삭제된 구간이 있어 시간 변경을 복원할 수 없습니다.")
        for key, pair in action.changes.items():
            rows[key].start, rows[key].end = pair[int(forward)]
        if action.target in rows:
            project.selected_id = action.target
        dst.append(src.pop())
        return action.after if forward else action.before
