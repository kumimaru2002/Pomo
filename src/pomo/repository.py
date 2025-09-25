"""Repository layer wrapping SQLite access."""

from __future__ import annotations

from datetime import date
from typing import Iterable, Optional

from . import db
from .models import Session, Task


def today_str(today: Optional[date] = None) -> str:
    return (today or date.today()).isoformat()


def create_task(title: str, target_sets: int, notes: Optional[str] = None, task_date: Optional[date] = None) -> Task:
    now = db.utcnow_iso()
    with db.get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO tasks (date, title, notes, target_sets, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (today_str(task_date), title, notes, target_sets, now, now),
        )
        task_id = cursor.lastrowid
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_task(row)


def update_task(task_id: int, *, title: Optional[str] = None, notes: Optional[str] = None, target_sets: Optional[int] = None) -> Task:
    now = db.utcnow_iso()
    fields: list[str] = []
    params: list = []
    if title is not None:
        fields.append("title = ?")
        params.append(title)
    if notes is not None:
        fields.append("notes = ?")
        params.append(notes)
    if target_sets is not None:
        fields.append("target_sets = ?")
        params.append(target_sets)
    params.extend([now, task_id])
    with db.get_connection() as conn:
        conn.execute(
            f"UPDATE tasks SET {', '.join(fields)} , updated_at = ? WHERE id = ?",
            tuple(params),
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_task(row)


def delete_task(task_id: int) -> None:
    with db.get_connection() as conn:
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))


def list_tasks(task_date: Optional[date] = None) -> Iterable[Task]:
    with db.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE date = ? ORDER BY created_at ASC",
            (today_str(task_date),),
        ).fetchall()
    return [_row_to_task(row) for row in rows]


def fetch_task(task_id: int) -> Optional[Task]:
    with db.get_connection() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_task(row) if row else None


def create_session(task_id: Optional[int], mode: str, target_seconds: int) -> Session:
    now = db.utcnow_iso()
    with db.get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO pomodoro_sessions (task_id, mode, status, started_at, updated_at, elapsed_seconds, target_seconds)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (task_id, mode, "running", now, now, target_seconds),
        )
        session_id = cursor.lastrowid
        row = conn.execute("SELECT * FROM pomodoro_sessions WHERE id = ?", (session_id,)).fetchone()
    return db.row_to_session(row)


def update_session_state(session_id: int, *, status: str, elapsed_seconds: int, started_at: Optional[str] = None) -> Session:
    now = db.utcnow_iso()
    fields: list[str] = []
    params: list = []
    if started_at is not None:
        fields.append("started_at = ?")
        params.append(started_at)
    fields.extend(["status = ?", "elapsed_seconds = ?", "updated_at = ?"])
    params.extend([status, elapsed_seconds, now, session_id])
    with db.get_connection() as conn:
        conn.execute(
            f"UPDATE pomodoro_sessions SET {', '.join(fields)} WHERE id = ?",
            tuple(params),
        )
        row = conn.execute("SELECT * FROM pomodoro_sessions WHERE id = ?", (session_id,)).fetchone()
    return db.row_to_session(row)


def finalize_session(session_id: int, *, status: str, elapsed_seconds: int) -> Session:
    if status not in {"completed", "cancelled"}:
        raise ValueError("status must be 'completed' or 'cancelled'")
    now = db.utcnow_iso()
    completed_at = now
    with db.get_connection() as conn:
        conn.execute(
            """
            UPDATE pomodoro_sessions
            SET status = ?, elapsed_seconds = ?, completed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, elapsed_seconds, completed_at, now, session_id),
        )
        row = conn.execute("SELECT * FROM pomodoro_sessions WHERE id = ?", (session_id,)).fetchone()
    return db.row_to_session(row)


def find_active_session() -> Optional[Session]:
    with db.get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM pomodoro_sessions
            WHERE status IN ('running', 'paused')
            ORDER BY updated_at DESC
            LIMIT 1
            """
        ).fetchone()
    return db.row_to_session(row) if row else None


def list_sessions_for_date(task_date: Optional[date] = None) -> Iterable[Session]:
    with db.get_connection() as conn:
        rows = conn.execute(
            """
            SELECT s.* FROM pomodoro_sessions s
            LEFT JOIN tasks t ON t.id = s.task_id
            WHERE t.date = ? OR (t.date IS NULL AND date(s.started_at) = ?)
            ORDER BY s.started_at ASC
            """,
            (today_str(task_date), today_str(task_date)),
        ).fetchall()
    return [db.row_to_session(row) for row in rows]


def fetch_session(session_id: int) -> Optional[Session]:
    with db.get_connection() as conn:
        row = conn.execute("SELECT * FROM pomodoro_sessions WHERE id = ?", (session_id,)).fetchone()
    return db.row_to_session(row) if row else None


def _row_to_task(row) -> Task:
    return Task(
        id=row["id"],
        date=row["date"],
        title=row["title"],
        notes=row["notes"],
        target_sets=row["target_sets"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


