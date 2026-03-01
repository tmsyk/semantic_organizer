"""
database.py – SQLite-backed cache for image metadata and CLIP vectors.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS images (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    path        TEXT    NOT NULL UNIQUE,
    width       INTEGER NOT NULL DEFAULT 0,
    height      INTEGER NOT NULL DEFAULT 0,
    file_size   INTEGER NOT NULL DEFAULT 0,
    blurriness  REAL    NOT NULL DEFAULT 0.0,
    vector      BLOB,               -- JSON-serialised float list
    is_trash    INTEGER NOT NULL DEFAULT 0,
    error       TEXT    NOT NULL DEFAULT '',
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_images_path ON images(path);
"""


class ImageDatabase:
    """
    Thin wrapper around a SQLite connection that stores image metadata and
    CLIP embedding vectors.
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._conn: Optional[sqlite3.Connection] = None

    # ------------------------------------------------------------------ #
    # Lifecycle                                                            #
    # ------------------------------------------------------------------ #

    def open(self) -> None:
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()
        logger.info("Database opened: %s", self.db_path)

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> "ImageDatabase":
        self.open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # ------------------------------------------------------------------ #
    # Write helpers                                                        #
    # ------------------------------------------------------------------ #

    def upsert_image(
        self,
        path: Path,
        width: int,
        height: int,
        file_size: int,
        blurriness: float,
        error: str = "",
    ) -> int:
        """Insert or replace a row; return the row id."""
        assert self._conn
        cur = self._conn.execute(
            """
            INSERT INTO images (path, width, height, file_size, blurriness, error,
                                updated_at)
            VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(path) DO UPDATE SET
                width       = excluded.width,
                height      = excluded.height,
                file_size   = excluded.file_size,
                blurriness  = excluded.blurriness,
                error       = excluded.error,
                updated_at  = excluded.updated_at
            """,
            (str(path), width, height, file_size, blurriness, error),
        )
        self._conn.commit()
        # Fetch the assigned/existing row id
        row = self._conn.execute(
            "SELECT id FROM images WHERE path = ?", (str(path),)
        ).fetchone()
        return row["id"]

    def set_vector(self, image_id: int, vector: np.ndarray) -> None:
        """Persist a numpy vector as JSON blob."""
        assert self._conn
        blob = json.dumps(vector.tolist())
        self._conn.execute(
            "UPDATE images SET vector = ? WHERE id = ?", (blob, image_id)
        )
        self._conn.commit()

    def set_trash_flag(self, image_id: int, is_trash: bool) -> None:
        assert self._conn
        self._conn.execute(
            "UPDATE images SET is_trash = ? WHERE id = ?",
            (1 if is_trash else 0, image_id),
        )
        self._conn.commit()

    # ------------------------------------------------------------------ #
    # Read helpers                                                         #
    # ------------------------------------------------------------------ #

    def get_all_with_vectors(self) -> list[dict]:
        """Return all rows that have an embedding vector stored."""
        assert self._conn
        rows = self._conn.execute(
            "SELECT * FROM images WHERE vector IS NOT NULL"
        ).fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d["vector"] = np.array(json.loads(d["vector"]), dtype=np.float32)
            result.append(d)
        return result

    def get_path_set(self) -> set[str]:
        """Return all known paths (for deduplication during re-scan)."""
        assert self._conn
        rows = self._conn.execute("SELECT path FROM images").fetchall()
        return {r["path"] for r in rows}

    def get_indexed_count(self) -> int:
        assert self._conn
        row = self._conn.execute(
            "SELECT COUNT(*) AS n FROM images WHERE vector IS NOT NULL AND error = ''"
        ).fetchone()
        return row["n"]

    def get_trash_count(self) -> int:
        assert self._conn
        row = self._conn.execute(
            "SELECT COUNT(*) AS n FROM images WHERE is_trash = 1"
        ).fetchone()
        return row["n"]

    def get_all_rows(self) -> list[dict]:
        assert self._conn
        return [dict(r) for r in self._conn.execute("SELECT * FROM images").fetchall()]
