"""Database helpers for the Pomodoro CLI."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional


from .models import Session


DEFAULT_DB_ENV_VAR = "POMO_DB_PATH"


def _default_db_path() -> Path:
    data_dir = Path.home() / ".local" / "share" / "pomo"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "pomo.db"


def get_db_path() -> Path:
    custom = os.environ.get(DEFAULT_DB_ENV_VAR)
    if custom:
        path = Path(custom).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    return _default_db_path()


def _connect() -> sqlite3.Connection:
    path = get_db_path()
    conn = sqlite3.connect(path, detect_types=sqlite3.PARSE_DECLTYPES, check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def initialize() -> None:
    with get_connection() as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                title TEXT NOT NULL,
                notes TEXT,
                target_sets INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pomodoro_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER,
                mode TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                elapsed_seconds INTEGER NOT NULL DEFAULT 0,
                target_seconds INTEGER NOT NULL,
                completed_at TEXT,
                FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE SET NULL
            )
            """
        )


def utcnow_iso() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat()


def row_to_session(row: sqlite3.Row) -> Session:
    return Session(
        id=row["id"],
        task_id=row["task_id"],
        mode=row["mode"],
        status=row["status"],
        started_at=row["started_at"],
        updated_at=row["updated_at"],
        elapsed_seconds=row["elapsed_seconds"],
        target_seconds=row["target_seconds"],
        completed_at=row["completed_at"],
    )


