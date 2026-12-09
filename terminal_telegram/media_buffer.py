"""Album / media_group_id batching so multi-photo uploads arrive as one terminal prompt."""
from __future__ import annotations

import time

MEDIA_GROUP_WINDOW_S = 1.2
MEDIA_GROUP_MIN_WAIT_S = 4.8
MEDIA_GROUP_MAX_WAIT_S = 8.0
MEDIA_GROUP_MAX_ITEMS = 10


class MediaGroupBuffer:
    def __init__(
        self,
        *,
        window_s: float = MEDIA_GROUP_WINDOW_S,
        min_wait_s: float = MEDIA_GROUP_MIN_WAIT_S,
        max_wait_s: float = MEDIA_GROUP_MAX_WAIT_S,
        max_items: int = MEDIA_GROUP_MAX_ITEMS,
    ) -> None:
        self.window_s = window_s
        self.min_wait_s = min_wait_s
        self.max_wait_s = max_wait_s
        self.max_items = max_items
        self._groups: dict[str, dict] = {}

    def add(
        self,
        group_id: str,
        *,
        update_id: int,
        date: float,
        caption: str,
        path: str | None,
        now: float | None = None,
    ) -> None:
        ts = time.monotonic() if now is None else now
        grp = self._groups.get(group_id)
        if grp is None:
            grp = {
                "group_id": group_id,
                "first_ts": ts,
                "last_ts": ts,
                "update_id": update_id,
                "date": date,
                "captions": [],
                "files": [],
                "failed": 0,
            }
            self._groups[group_id] = grp
        else:
            grp["last_ts"] = ts
            grp["update_id"] = update_id
            if date and (not grp["date"] or date > grp["date"]):
                grp["date"] = date
        if caption and caption not in grp["captions"]:
            grp["captions"].append(caption)
        if path:
            grp["files"].append(path)
        else:
            grp["failed"] += 1

    def has_pending(self) -> bool:
        return bool(self._groups)

    def pop_ready(self, now: float | None = None) -> list[dict]:
        ts = time.monotonic() if now is None else now
        ready_ids = []
        for gid, grp in self._groups.items():
            waited = ts - grp["first_ts"]
            idle = ts - grp["last_ts"]
            if (idle >= self.window_s and waited >= self.min_wait_s) or waited >= self.max_wait_s:
                ready_ids.append(gid)
        out = []
        for gid in ready_ids:
            grp = self._groups.pop(gid)
            out.append(
                {
                    "group_id": gid,
                    "update_id": grp["update_id"],
                    "date": grp["date"],
                    "text": " ".join(grp["captions"]).strip(),
                    "files": grp["files"][: self.max_items],
                    "failed": grp["failed"],
                }
            )
        return out
