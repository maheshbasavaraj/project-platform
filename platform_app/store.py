"""SQLite persistence layer for the learning platform.

Replaces the in-memory submission dict (SWE Quiz) and adds a durable game
registry (Game Forge). Uses only the Python standard library so there are no
extra installation requirements.

Writes are serialised through a single module-level lock; SQLite handles the
rest. All queries are parameterised — no string interpolation of user data.

Schema changes go through :data:`_MIGRATIONS` and are tracked with
``PRAGMA user_version`` so an existing database is upgraded in place.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from typing import Any

from platform_app.config import settings

# Ordered, append-only migrations. Index i upgrades user_version i -> i + 1.
_MIGRATIONS: list[tuple[str, ...]] = [
    # 0 -> 1: initial schema
    (
        """
        CREATE TABLE IF NOT EXISTS swe_quiz_submissions (
            id            TEXT PRIMARY KEY,
            scenario_id   TEXT NOT NULL,
            score         REAL NOT NULL,
            selections    TEXT NOT NULL,
            feedback      TEXT NOT NULL,
            created_at    REAL NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS game_forge_games (
            id            TEXT PRIMARY KEY,
            name          TEXT NOT NULL,
            topic         TEXT,
            audience      TEXT,
            html_path     TEXT NOT NULL,
            bytes         INTEGER NOT NULL,
            created_at    REAL NOT NULL
        )
        """,
    ),
    # 1 -> 2: lookup indexes for listing / filtering history
    (
        "CREATE INDEX IF NOT EXISTS idx_swe_quiz_submissions_scenario_created"
        " ON swe_quiz_submissions (scenario_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_game_forge_games_created"
        " ON game_forge_games (created_at)",
    ),
    # 2 -> 3: Idempotency-Key replay cache for POST submissions
    (
        """
        CREATE TABLE IF NOT EXISTS idempotency_keys (
            key          TEXT NOT NULL,
            path         TEXT NOT NULL,
            status       INTEGER NOT NULL,
            content_type TEXT NOT NULL,
            body         BLOB NOT NULL,
            created_at   REAL NOT NULL,
            PRIMARY KEY (key, path)
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_idempotency_keys_created"
        " ON idempotency_keys (created_at)",
    ),
    # 3 -> 4: remember the Content-Encoding of cached responses (gzip replay)
    (
        "ALTER TABLE idempotency_keys ADD COLUMN encoding TEXT NOT NULL DEFAULT ''",
    ),
]

SCHEMA_VERSION = len(_MIGRATIONS)

_lock = threading.Lock()


class Store:
    """Thread-safe, connection-per-operation SQLite store."""

    def __init__(self, path) -> None:
        self._path = str(path)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    # ---------------- migrations ---------------- #
    def schema_version(self) -> int:
        with self._connect() as conn:
            return int(conn.execute("PRAGMA user_version").fetchone()[0])

    def migrate(self, conn: sqlite3.Connection) -> int:
        """Apply pending migrations in order; returns the resulting version."""
        current = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if current > SCHEMA_VERSION:
            # Database was written by a newer build: leave it alone.
            return current
        for version in range(current, SCHEMA_VERSION):
            for statement in _MIGRATIONS[version]:
                conn.execute(statement)
            # PRAGMA does not accept bound parameters; version is an int index.
            conn.execute(f"PRAGMA user_version = {int(version) + 1}")
        return SCHEMA_VERSION

    def _init(self) -> None:
        with _lock, self._connect() as conn:
            self.migrate(conn)

    # ---------------- SWE Quiz ---------------- #
    def save_submission(
        self,
        scenario_id: str,
        score: float,
        selections: dict[str, str],
        feedback: dict[str, Any],
        submission_id: str | None = None,
    ) -> str:
        """Insert a submission and return its id (generated unless supplied)."""
        submission_id = submission_id or uuid.uuid4().hex
        with _lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO swe_quiz_submissions"
                " (id, scenario_id, score, selections, feedback, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    submission_id,
                    scenario_id,
                    float(score),
                    json.dumps(selections),
                    json.dumps(feedback),
                    time.time(),
                ),
            )
        return submission_id

    def count_submissions(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM swe_quiz_submissions").fetchone()
        return int(row["n"]) if row else 0

    def get_submission(self, submission_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM swe_quiz_submissions WHERE id = ?",
                (submission_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "scenario_id": row["scenario_id"],
            "score": row["score"],
            "selections": json.loads(row["selections"]),
            "feedback": json.loads(row["feedback"]),
            "created_at": row["created_at"],
        }

    # ---------------- Idempotency-Key cache ---------------- #
    def get_idempotent(self, key: str, path: str) -> dict[str, Any] | None:
        """Return a stored replayable response for ``(key, path)`` if fresh."""
        cutoff = time.time() - settings.idempotency_ttl_seconds
        with self._connect() as conn:
            row = conn.execute(
                "SELECT status, content_type, encoding, body, created_at FROM idempotency_keys"
                " WHERE key = ? AND path = ? AND created_at >= ?",
                (key, path, cutoff),
            ).fetchone()
        if row is None:
            return None
        return {
            "status": int(row["status"]),
            "content_type": row["content_type"],
            "encoding": row["encoding"] or "",
            "body": bytes(row["body"]),
            "created_at": row["created_at"],
        }

    def save_idempotent(
        self,
        key: str,
        path: str,
        status: int,
        content_type: str,
        body: bytes,
        encoding: str = "",
    ) -> None:
        """Remember the response for ``(key, path)``; prunes expired entries."""
        now = time.time()
        cutoff = now - settings.idempotency_ttl_seconds
        with _lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO idempotency_keys"
                " (key, path, status, content_type, encoding, body, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (key, path, int(status), content_type, encoding, sqlite3.Binary(body), now),
            )
            conn.execute("DELETE FROM idempotency_keys WHERE created_at < ?", (cutoff,))

    # ---------------- Game Forge ---------------- #
    def register_game(
        self,
        name: str,
        html_path: str,
        bytes_size: int,
        topic: str | None = None,
        audience: str | None = None,
    ) -> str:
        game_id = uuid.uuid4().hex
        with _lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO game_forge_games"
                " (id, name, topic, audience, html_path, bytes, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (game_id, name, topic, audience, html_path, bytes_size, time.time()),
            )
        return game_id

    def list_games(self, limit: int | None = None, offset: int = 0) -> list[dict[str, Any]]:
        """Newest first; ``limit``/``offset`` are optional (no cap applied here)."""
        sql = "SELECT * FROM game_forge_games ORDER BY created_at DESC"
        params: list[Any] = []
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            params.extend([max(0, int(limit)), max(0, int(offset))])
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            {
                "id": row["id"],
                "name": row["name"],
                "topic": row["topic"],
                "audience": row["audience"],
                "html_path": row["html_path"],
                "bytes": row["bytes"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def count_games(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM game_forge_games").fetchone()
        return int(row["n"]) if row else 0

    def delete_game(self, game_id: str) -> bool:
        with _lock, self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM game_forge_games WHERE id = ?", (game_id,)
            )
        return cursor.rowcount > 0

    def healthy(self) -> bool:
        """Lightweight readiness probe: can we read the schema?"""
        try:
            with self._connect() as conn:
                conn.execute("SELECT 1 FROM swe_quiz_submissions LIMIT 1").fetchone()
            return True
        except sqlite3.Error:
            return False


store = Store(settings.database_path)
