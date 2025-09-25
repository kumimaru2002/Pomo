"""Typer-powered CLI for the Pomodoro application."""

from __future__ import annotations

import asyncio
import signal
from datetime import datetime
from typing import Optional

import typer
from rich import box
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.progress import Progress, TextColumn, BarColumn
from rich.table import Table

from . import db
from .models import Session, Task
from .service import PomodoroService, format_duration

app = typer.Typer(add_completion=False)
console = Console()
service = PomodoroService()


def _ensure_db() -> None:
    db.initialize()


@app.callback()
def main() -> None:
    """Pomodoro CLI."""
    _ensure_db()


@app.command()
def tasks_add(
    title: str = typer.Argument(..., help="タスク名", show_default=False),
    target_sets: int = typer.Option(1, "--target-sets", min=1, help="想定するポモドーロセット数"),
    notes: Optional[str] = typer.Option(None, help="補足メモ"),
) -> None:
    task = service.add_task(title=title, target_sets=target_sets, notes=notes)
    console.print(f"[green]タスクを追加しました[/] (ID={task.id})")


@app.command()
def tasks_edit(
    task_id: int = typer.Argument(..., help="変更対象のタスクID"),
    title: Optional[str] = typer.Option(None, help="新しいタスク名"),
    target_sets: Optional[int] = typer.Option(None, "--target-sets", min=1, help="新しい想定セット数"),
    notes: Optional[str] = typer.Option(None, help="新しい補足"),
) -> None:
    task = service.edit_task(task_id, title=title, target_sets=target_sets, notes=notes)
    console.print(f"[green]タスクを更新しました[/] (ID={task.id})")


@app.command()
def tasks_delete(task_id: int = typer.Argument(..., help="削除対象のタスクID")) -> None:
    service.remove_task(task_id)
    console.print(f"[red]タスクを削除しました[/] (ID={task_id})")


@app.command()
def tasks_list() -> None:
    tasks = service.list_today_tasks()
    table = Table(title="Today's Tasks", box=box.SIMPLE_HEAVY)
    table.add_column("ID", justify="right")
    table.add_column("Title")
    table.add_column("Target Sets", justify="right")
    table.add_column("Notes")
    for task in tasks:
        table.add_row(str(task.id), task.title, str(task.target_sets), task.notes or "")
    console.print(table)


@app.command()
def start(
    task_id: Optional[int] = typer.Option(None, help="紐付けるタスクID"),
    break_mode: bool = typer.Option(False, "--break", help="休憩タイマーを開始"),
    long_break: bool = typer.Option(False, "--long", help="長めの休憩を開始"),
) -> None:
    if break_mode:
        session = service.start_break(long=long_break)
    else:
        session = service.start_focus(task_id)
    console.print("[green]タイマーを開始しました[/]")
    _render_live(session)


@app.command()
def pause() -> None:
    session = service.pause()
    console.print("[yellow]タイマーを一時停止しました[/]")
    console.print(_session_summary(session))


@app.command()
def resume() -> None:
    session = service.resume()
    console.print("[green]タイマーを再開しました[/]")
    _render_live(session)


@app.command()
def stop(
    complete: bool = typer.Option(False, "--complete", help="完了扱いで終了する"),
) -> None:
    session = service.stop(complete=complete)
    console.print("[red]タイマーを停止しました[/]")
    console.print(_session_summary(session))


@app.command()
def status() -> None:
    session = service.status()
    if not session:
        console.print("[grey]アクティブなセッションはありません[/]")
    else:
        console.print(_session_summary(session))


@app.command()
def today() -> None:
    summary = service.today_summary()
    tasks: list[Task] = summary["tasks"]
    sessions: list[Session] = summary["sessions"]
    usage = summary["task_usage"]

    table = Table(title="Today's Tasks", box=box.SIMPLE_HEAVY)
    table.add_column("Task")
    table.add_column("Target Sets", justify="right")
    table.add_column("Actual Sets", justify="right")
    table.add_column("Completed Time")

    if not tasks:
        console.print("[grey]本日のタスクはまだありません[/]")
    else:
        for task in tasks:
            task_sessions = usage.get(task.id, [])
            total_seconds = sum(s.elapsed_seconds for s in task_sessions if s.status == "completed")
            actual_sets = sum(1 for s in task_sessions if s.mode == "focus" and s.status == "completed")
            table.add_row(task.title, str(task.target_sets), str(actual_sets), format_duration(total_seconds))
        console.print(table)

    if sessions:
        console.print("\n[bold]セッション履歴[/bold]")
        history = Table(box=box.SIMPLE_HEAVY)
        history.add_column("開始時刻")
        history.add_column("モード")
        history.add_column("状態")
        history.add_column("経過時間")
        for s in sessions:
            history.add_row(
                s.started_at,
                s.mode,
                s.status,
                format_duration(s.elapsed_seconds),
            )
        console.print(history)


@app.command()
def tui() -> None:
    """TextualベースのTUIを起動する"""
    console.print("[blue]TUIを起動します…[/]")
    from .tui import run_app

    run_app()


# ------- UI helpers -------------------------------------------------


def _session_summary(session: Session) -> str:
    now = datetime.utcnow()
    remaining = session.remaining_seconds(now=now)
    elapsed = session.current_elapsed_seconds(now=now)
    return (
        f"[bold]{session.mode}[/bold] "
        f"状態: [cyan]{session.status}[/] "
        f"経過: {format_duration(elapsed)} "
        f"残り: {format_duration(remaining)}"
    )


def _render_live(session: Session) -> None:
    stop_event = asyncio.Event()

    def handle_sigint(signum, frame) -> None:  # type: ignore[override]
        stop_event.set()

    signal.signal(signal.SIGINT, handle_sigint)

    async def run() -> None:
        nonlocal session
        progress = Progress(
            TextColumn("{task.description}"),
            BarColumn(bar_width=None),
            TextColumn("{task.percentage:>5.1f}%"),
        )
        task_id = progress.add_task("タイマー", total=session.target_seconds)
        with Live(progress, refresh_per_second=4) as live:
            while not stop_event.is_set():
                now = datetime.utcnow()
                elapsed = session.current_elapsed_seconds(now=now)
                remaining = session.remaining_seconds(now=now)
                progress.update(task_id, completed=elapsed)
                panel = Panel(
                    progress,
                    title=f"{session.mode.title()} ({format_duration(session.target_seconds)})",
                    subtitle=f"残り {format_duration(remaining)}",
                    border_style="green" if session.mode == "focus" else "blue",
                )
                live.update(panel)
                await asyncio.sleep(1)
                latest = service.status()
                if latest:
                    session = latest
                if session.status != "running":
                    break
        stop_event.set()

    asyncio.run(run())


