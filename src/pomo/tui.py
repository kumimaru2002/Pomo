"""Textual-based TUI entry point for the Pomodoro CLI."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal
from textual.timer import Timer
from textual.widgets import DataTable, Footer, Header, OptionList, Static
from textual.widgets.option_list import Option

from .models import Session, Task
from .service import PomodoroService, format_duration


class PomoApp(App):
    """Textual application providing a visual interface for the Pomodoro CLI."""

    CSS = """
    Screen {
        layout: vertical;
    }

    #main {
        layout: horizontal;
        padding: 1 2;
        height: 1fr;
    }

    .panel {
        border: tall $accent-darken-1;
        border-title-color: $text;
        border-subtitle-color: $text-muted;
        border-title-align: left;
        padding: 1 2;
        height: 1fr;
    }

    #tasks-panel {
        width: 2fr;
    }

    #session-panel {
        width: 1fr;
        min-width: 40;
    }

    #controls {
        layout: horizontal;
        overflow-y: auto;
        padding-top: 1;
    }

    Button {
        min-width: 14;
    }
    """

    BINDINGS = [
        ("q", "quit", "終了"),
        ("r", "refresh", "更新"),
    ]

    def __init__(self, service: Optional[PomodoroService] = None) -> None:
        super().__init__()
        self.service = service or PomodoroService()
        self.selected_task_id: Optional[int] = None
        self.current_session: Optional[Session] = None
        self._session_timer: Optional[Timer] = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Container(
            Horizontal(
                Container(
                    Static("本日のタスク", classes="panel-title"),
                    DataTable(id="tasks-table"),
                    id="tasks-panel",
                    classes="panel",
                ),
                Container(
                    Static("セッション", classes="panel-title"),
                    Static("アクティブなセッションはありません", id="session-info"),
                    OptionList(
                        Option("集中セッション開始", id="start-focus"),
                        Option("休憩開始", id="start-break"),
                        Option("長め休憩", id="start-long"),
                        Option("一時停止", id="pause"),
                        Option("再開", id="resume"),
                        Option("完了で停止", id="stop-complete"),
                        Option("停止", id="stop-cancel"),
                        Option("再読み込み", id="refresh"),
                        id="controls",
                    ),
                    id="session-panel",
                    classes="panel",
                ),
                id="body",
            ),
            id="main",
        )
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.cursor_type = "row"
        table.show_header = True
        table.add_columns("ID", "タイトル", "予定セット", "実績セット", "完了時間")
        self.refresh_all()
        self._session_timer = self.set_interval(1.0, self.refresh_session)

    def action_refresh(self) -> None:
        self.refresh_all()

    def refresh_all(self) -> None:
        self.refresh_tasks()
        self.refresh_session()

    def refresh_tasks(self) -> None:
        summary = self.service.today_summary()
        tasks: list[Task] = summary["tasks"]
        usage = summary["task_usage"]

        table = self.query_one(DataTable)
        table.clear()
        for task in tasks:
            sessions = usage.get(task.id, [])
            total_seconds = sum(
                s.elapsed_seconds for s in sessions if s.status == "completed"
            )
            actual_sets = sum(
                1 for s in sessions if s.mode == "focus" and s.status == "completed"
            )
            table.add_row(
                str(task.id),
                task.title,
                str(task.target_sets),
                str(actual_sets),
                format_duration(total_seconds),
                key=str(task.id),
            )

        if tasks:
            row_key = str(self.selected_task_id or tasks[0].id)
            try:
                coordinate = table.get_row_coordinate(row_key)
            except Exception:
                coordinate = table.get_row_coordinate(str(tasks[0].id))
                self.selected_task_id = tasks[0].id
            table.cursor_coordinate = coordinate
        else:
            self.selected_task_id = None

    def refresh_session(self) -> None:
        session = self.service.status()
        self.current_session = session
        info = self.query_one("#session-info", Static)

        if session is None:
            info.update("[grey]アクティブなセッションはありません[/]")
        else:
            now = datetime.utcnow()
            elapsed = session.current_elapsed_seconds(now=now)
            remaining = session.remaining_seconds(now=now)
            task_title = "-"
            if session.task_id:
                task = self.service.get_task(session.task_id)
                if task:
                    task_title = task.title
            info.update(
                "\n".join(
                    [
                        f"[bold]タスク[/]: {task_title}",
                        f"[bold]モード[/]: {session.mode}",
                        f"[bold]状態[/]: {session.status}",
                        f"[bold]経過[/]: {format_duration(elapsed)}",
                        f"[bold]残り[/]: {format_duration(remaining)}",
                    ]
                )
            )
        self._update_controls_state()

    def _update_controls_state(self) -> None:
        session = self.current_session
        running = session is not None and session.status == "running"
        paused = session is not None and session.status == "paused"

        controls = self.query_one("#controls", OptionList)
        for option in controls.options:
            option.disabled = False

        def disable(option_id: str) -> None:
            try:
                controls.disable_option(option_id)
            except Exception:
                pass

        if session is not None:
            for option_id in ("start-focus", "start-break", "start-long"):
                disable(option_id)
        if not running:
            disable("pause")
        if not paused:
            disable("resume")
        if session is None:
            for option_id in ("stop-complete", "stop-cancel"):
                disable(option_id)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        handlers = {
            "start-focus": self._handle_start_focus,
            "start-break": self._handle_start_break,
            "start-long": self._handle_start_long_break,
            "pause": self._handle_pause,
            "resume": self._handle_resume,
            "stop-complete": lambda: self._handle_stop(complete=True),
            "stop-cancel": lambda: self._handle_stop(complete=False),
            "refresh": self.refresh_all,
        }
        handler = handlers.get(event.option.id or "")
        if handler:
            handler()

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        try:
            self.selected_task_id = int(event.row_key)
        except (TypeError, ValueError):
            self.selected_task_id = None

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        try:
            self.selected_task_id = int(event.row_key)
        except (TypeError, ValueError):
            self.selected_task_id = None

    def on_data_table_cell_selected(self, event: DataTable.CellSelected) -> None:
        try:
            row_key = event.cell_key.row_key
            if row_key is not None:
                self.selected_task_id = int(row_key)
        except (AttributeError, ValueError, TypeError):
            self.selected_task_id = None

    def _handle_start_focus(self) -> None:
        task_id = self._require_task_selection()
        if task_id is None:
            return
        try:
            session = self.service.start_focus(task_id)
        except Exception as exc:  # pragma: no cover - textual runtime feedback
            self.notify(str(exc), severity="error")
            return
        self.current_session = session
        self.refresh_session()
        self.notify("集中セッションを開始しました", severity="information")

    def _handle_start_break(self) -> None:
        try:
            session = self.service.start_break(long=False)
        except Exception as exc:
            self.notify(str(exc), severity="error")
            return
        self.current_session = session
        self.refresh_session()
        self.notify("休憩を開始しました", severity="information")

    def _handle_start_long_break(self) -> None:
        try:
            session = self.service.start_break(long=True)
        except Exception as exc:
            self.notify(str(exc), severity="error")
            return
        self.current_session = session
        self.refresh_session()
        self.notify("長めの休憩を開始しました", severity="information")

    def _handle_pause(self) -> None:
        try:
            session = self.service.pause()
        except Exception as exc:
            self.notify(str(exc), severity="error")
            return
        self.current_session = session
        self.refresh_session()
        self.notify("タイマーを一時停止しました", severity="warning")

    def _handle_resume(self) -> None:
        try:
            session = self.service.resume()
        except Exception as exc:
            self.notify(str(exc), severity="error")
            return
        self.current_session = session
        self.refresh_session()
        self.notify("タイマーを再開しました", severity="information")

    def _handle_stop(self, *, complete: bool) -> None:
        try:
            session = self.service.stop(complete=complete)
        except Exception as exc:
            self.notify(str(exc), severity="error")
            return
        self.current_session = session
        self.refresh_session()
        msg = "完了としてタイマーを停止しました" if complete else "タイマーを停止しました"
        self.notify(msg, severity="information")
        self.refresh_tasks()

    def _require_task_selection(self) -> Optional[int]:
        if self.selected_task_id is None:
            self.notify("タスクを選択してください", severity="warning")
            return None
        return self.selected_task_id


def run_app() -> None:
    """Launch the Textual application."""

    PomoApp().run()
