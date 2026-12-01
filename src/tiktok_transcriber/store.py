import json
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .models import VideoMeta

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
    aweme_id   TEXT PRIMARY KEY,
    handle     TEXT NOT NULL,
    meta       TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'pending',
    mode       TEXT,
    analysis   TEXT,
    error      TEXT,
    updated_at TEXT NOT NULL
)
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.execute(SCHEMA)
        self.conn.commit()

    def upsert_meta(self, meta: VideoMeta) -> None:
        self.conn.execute(
            """
            INSERT INTO videos (aweme_id, handle, meta, updated_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(aweme_id) DO UPDATE SET meta = excluded.meta, updated_at = excluded.updated_at
            """,
            (meta.aweme_id, meta.handle, json.dumps(asdict(meta), ensure_ascii=False), _now()),
        )
        self.conn.commit()

    def needs_processing(self, aweme_id: str, mode: str) -> bool:
        row = self.conn.execute(
            "SELECT status, mode FROM videos WHERE aweme_id = ?", (aweme_id,)
        ).fetchone()
        if row is None or row[0] != "done":
            return True
        return mode == "full" and row[1] == "audio"

    def mark_done(self, aweme_id: str, mode: str, analysis: dict) -> None:
        self.conn.execute(
            "UPDATE videos SET status = 'done', mode = ?, analysis = ?, error = NULL, updated_at = ? WHERE aweme_id = ?",
            (mode, json.dumps(analysis, ensure_ascii=False), _now(), aweme_id),
        )
        self.conn.commit()

    def mark_failed(self, aweme_id: str, error: str) -> None:
        self.conn.execute(
            """
            UPDATE videos
            SET error = ?, updated_at = ?, status = CASE WHEN status = 'done' THEN 'done' ELSE 'failed' END
            WHERE aweme_id = ?
            """,
            (error, _now(), aweme_id),
        )
        self.conn.commit()

    def done_records(self, handles: list[str]) -> list[tuple[VideoMeta, str, dict]]:
        placeholders = ",".join("?" * len(handles))
        rows = self.conn.execute(
            f"SELECT meta, mode, analysis FROM videos WHERE status = 'done' AND handle IN ({placeholders}) ORDER BY handle, aweme_id",
            handles,
        ).fetchall()
        return [(VideoMeta(**json.loads(meta)), mode, json.loads(analysis)) for meta, mode, analysis in rows]
