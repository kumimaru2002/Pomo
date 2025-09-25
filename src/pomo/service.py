"""Domain services orchestrating Pomodoro logic."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from . import db, repository
from .models import Session, Task

DEFAULT_FOCUS_MINUTES = 25
DEFAULT_BREAK_MINUTES = 5


@dataclass(slots=True)
class TimerConfig:
    focus_minutes: int = DEFAULT_FOCUS_MINUTES
    break_minutes: int = DEFAULT_BREAK_MINUTES

    @property
    def focus_seconds(self) -> int:
        return self.focus_minutes * 60

    @property
    def break_seconds(self) -> int:
        return self.break_minutes * 60


class PomodoroService:
    def __init__(self, config: Optional[TimerConfig] = None) -> None:
        self.config = config or TimerConfig()

    # Task management -------------------------------------------------
    def add_task(self, title: str, target_sets: int, notes: Optional[str] = None) -> Task:
        return repository.create_task(title=title, target_sets=target_sets, notes=notes)

    def edit_task(self, task_id: int, *, title: Optional[str] = None, notes: Optional[str] = None, target_sets: Optional[int] = None) -> Task:
        if title is None and notes is None and target_sets is None:
            raise ValueError("No fields specified for update")
        return repository.update_task(task_id, title=title, notes=notes, target_sets=target_sets)

    def remove_task(self, task_id: int) -> None:
        repository.delete_task(task_id)

    def list_today_tasks(self) -> list[Task]:
        return list(repository.list_tasks())

    def get_task(self, task_id: int) -> Optional[Task]:
        return repository.fetch_task(task_id)

    # Session management ----------------------------------------------
    def start_focus(self, task_id: Optional[int]) -> Session:
        self._ensure_task_exists(task_id)
        existing = repository.find_active_session()
        if existing is not None:
            raise RuntimeError("既にアクティブなセッションがあります。先に停止または完了してください")
        return repository.create_session(task_id=task_id, mode="focus", target_seconds=self.config.focus_seconds)

    def start_break(self, *, long: bool = False) -> Session:
        existing = repository.find_active_session()
        if existing is not None:
            raise RuntimeError("既にアクティブなセッションがあります。先に停止または完了してください")
        seconds = self.config.break_seconds * (3 if long else 1)
        return repository.create_session(task_id=None, mode="long_break" if long else "break", target_seconds=seconds)

    def pause(self) -> Session:
        session = self._require_active_session()
        if session.status != "running":
            raise RuntimeError("稼働中のセッションがありません")
        now = datetime.utcnow()
        elapsed = session.current_elapsed_seconds(now=now)
        return repository.update_session_state(session.id, status="paused", elapsed_seconds=elapsed)

    def resume(self) -> Session:
        session = self._require_active_session()
        if session.status != "paused":
            raise RuntimeError("一時停止中のセッションがありません")
        now_iso = db.utcnow_iso()
        return repository.update_session_state(session.id, status="running", elapsed_seconds=session.elapsed_seconds, started_at=now_iso)

    def stop(self, *, complete: bool = False) -> Session:
        session = self._require_active_session()
        now = datetime.utcnow()
        elapsed = session.current_elapsed_seconds(now=now)
        status = "completed" if complete else "cancelled"
        return repository.finalize_session(session.id, status=status, elapsed_seconds=elapsed)

    def status(self) -> Optional[Session]:
        return repository.find_active_session()

    def today_summary(self) -> dict:
        tasks = self.list_today_tasks()
        sessions = repository.list_sessions_for_date()
        task_usage: dict[int, list[Session]] = {t.id: [] for t in tasks}
        unassigned: list[Session] = []
        for session in sessions:
            if session.task_id and session.task_id in task_usage:
                task_usage[session.task_id].append(session)
            else:
                unassigned.append(session)
        return {
            "tasks": tasks,
            "sessions": sessions,
            "task_usage": task_usage,
            "unassigned": unassigned,
        }

    def _ensure_task_exists(self, task_id: Optional[int]) -> None:
        if task_id is None:
            return
        if repository.fetch_task(task_id) is None:
            raise ValueError("指定したタスクが存在しません")

    def _require_active_session(self) -> Session:
        session = repository.find_active_session()
        if not session:
            raise RuntimeError("アクティブなセッションがありません")
        return session


def format_duration(seconds: int) -> str:
    minutes, sec = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours:d}h {minutes:02d}m {sec:02d}s"
    return f"{minutes:02d}m {sec:02d}s"


