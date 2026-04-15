from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


@dataclass(slots=True)
class HistoryRecord:
    id: int
    job_id: str
    source_type: str
    source_label: str
    text: str
    srt: str
    created_at: str
    deleted_at: str | None = None


class HistoryStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def save(self, *, job_id: str, source_type: str, source_label: str, text: str, srt: str) -> int:
        created_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        with sqlite3.connect(self.db_path) as connection:
            cursor = connection.execute(
                """
                INSERT INTO history_records (job_id, source_type, source_label, text, srt, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (job_id, source_type, source_label, text, srt, created_at),
            )
            connection.commit()
            return int(cursor.lastrowid)

    def list_records(self) -> list[HistoryRecord]:
        with sqlite3.connect(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT id, job_id, source_type, source_label, text, srt, created_at, deleted_at
                FROM history_records
                WHERE deleted_at IS NULL
                ORDER BY created_at DESC, id DESC
                """
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def list_trash_records(self) -> list[HistoryRecord]:
        with sqlite3.connect(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT id, job_id, source_type, source_label, text, srt, created_at, deleted_at
                FROM history_records
                WHERE deleted_at IS NOT NULL
                ORDER BY deleted_at DESC, id DESC
                """
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def get(self, record_id: int) -> HistoryRecord:
        with sqlite3.connect(self.db_path) as connection:
            row = connection.execute(
                """
                SELECT id, job_id, source_type, source_label, text, srt, created_at, deleted_at
                FROM history_records
                WHERE id = ?
                """,
                (record_id,),
            ).fetchone()
        if row is None:
            raise KeyError(record_id)
        return self._row_to_record(row)

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS history_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL UNIQUE,
                    source_type TEXT NOT NULL,
                    source_label TEXT NOT NULL,
                    text TEXT NOT NULL,
                    srt TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    deleted_at TEXT NULL
                )
                """
            )
            columns = {row[1] for row in connection.execute("PRAGMA table_info(history_records)").fetchall()}
            if "deleted_at" not in columns:
                connection.execute("ALTER TABLE history_records ADD COLUMN deleted_at TEXT NULL")
            connection.commit()

    def soft_delete(self, record_id: int) -> None:
        deleted_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        with sqlite3.connect(self.db_path) as connection:
            cursor = connection.execute(
                "UPDATE history_records SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
                (deleted_at, record_id),
            )
            connection.commit()
        if cursor.rowcount == 0:
            raise KeyError(record_id)

    def restore(self, record_id: int) -> None:
        with sqlite3.connect(self.db_path) as connection:
            cursor = connection.execute(
                "UPDATE history_records SET deleted_at = NULL WHERE id = ? AND deleted_at IS NOT NULL",
                (record_id,),
            )
            connection.commit()
        if cursor.rowcount == 0:
            raise KeyError(record_id)

    def _row_to_record(self, row: tuple) -> HistoryRecord:
        return HistoryRecord(
            id=int(row[0]),
            job_id=str(row[1]),
            source_type=str(row[2]),
            source_label=str(row[3]),
            text=str(row[4]),
            srt=str(row[5]),
            created_at=str(row[6]),
            deleted_at=str(row[7]) if row[7] is not None else None,
        )
