"""Datamodel helpers used by the Pomodoro CLI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from dateutil import parser


@dataclass(slots=True)
class Task:
    id: int
    date: str
    title: str
    notes: Optional[str]
    target_sets: int
    created_at: str
    updated_at: str


@dataclass(slots=True)
class Session:
    id: int
    task_id: Optional[int]
    mode: str
    status: str
    started_at: str
    updated_at: str
    elapsed_seconds: int
    target_seconds: int
    completed_at: Optional[str]

    def current_elapsed_seconds(self, now: Optional[datetime] = None) -> int:
        elapsed = self.elapsed_seconds
        if self.status == "running":
            reference = now or datetime.utcnow()
            started = parser.isoparse(self.started_at)
            delta = reference - started
            if delta.total_seconds() > 0:
                elapsed += int(delta.total_seconds())
        return min(elapsed, self.target_seconds)

    def remaining_seconds(self, now: Optional[datetime] = None) -> int:
        return max(self.target_seconds - self.current_elapsed_seconds(now=now), 0)

    def percent_complete(self, now: Optional[datetime] = None) -> float:
        if self.target_seconds == 0:
            return 1.0
        return self.current_elapsed_seconds(now=now) / self.target_seconds


