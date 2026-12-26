"""``jarvis tasks`` — deterministic SQLite tasks & reminders (zero LLM)."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from openjarvis.core.paths import get_config_dir
from openjarvis.tasks import TaskStore


def _tasks_db() -> Path:
    return get_config_dir() / "tasks.db"


@click.group()
def tasks() -> None:
    """Manage deterministic tasks, deadlines, and smart reminders."""


@tasks.command("add")
@click.argument("title")
@click.option("--area", default="general", show_default=True)
@click.option(
    "--priority",
    type=click.Choice(["urgent", "high", "normal", "low"]),
    default="normal",
    show_default=True,
)
@click.option("--due", default=None, help="ISO date/datetime (naive = local time).")
@click.option("--remind", default=None, help="Reminder ISO datetime (naive = local time).")
@click.option("--project", default="")
@click.option("--minutes", default=None, type=int, help="Estimated duration in minutes.")
@click.option("--follow-up", default=30, show_default=True, type=int, help="Minutes before following up after silent dismiss.")
def tasks_add(
    title: str,
    area: str,
    priority: str,
    due: str | None,
    remind: str | None,
    project: str,
    minutes: int | None,
    follow_up: int,
) -> None:
    """Add a new task deterministically (no LLM needed)."""
    store = TaskStore(_tasks_db())
    try:
        rec = store.add_task(
            title,
            area=area,
            priority=priority,
            due_at=due,
            reminder_at=remind,
            project=project,
            estimated_minutes=minutes,
            follow_up_minutes=follow_up,
        )
    finally:
        store.close()
    click.echo(f"Created {rec.id}: {rec.title} (priority={rec.priority}, due={rec.due_at_utc or '-'})")


@tasks.command("list")
@click.option("--area", default=None)
@click.option("--project", default=None)
@click.option("--all", "include_done", is_flag=True, help="Include completed/archived tasks.")
def tasks_list(area: str | None, project: str | None, include_done: bool) -> None:
    """List tasks sorted by due date and priority."""
    store = TaskStore(_tasks_db())
    try:
        items = store.list_tasks(area=area, project=project, include_done=include_done)
    finally:
        store.close()

    console = Console()
    if not items:
        console.print("[dim]No tasks found.[/dim]")
        return
    table = Table(title="Tasks")
    table.add_column("ID", style="cyan")
    table.add_column("Title")
    table.add_column("Area")
    table.add_column("Priority")
    table.add_column("Status")
    table.add_column("Due (UTC)")
    table.add_column("Postpones")
    for t in items:
        table.add_row(
            t.id,
            t.title,
            t.area,
            t.priority,
            t.status,
            (t.due_at_utc or "-")[:16],
            str(t.postpone_count),
        )
    console.print(table)


@tasks.command("done")
@click.argument("task_id")
def tasks_done(task_id: str) -> None:
    """Mark a task completed."""
    store = TaskStore(_tasks_db())
    try:
        rec = store.complete_task(task_id)
    finally:
        store.close()
    if rec is None:
        click.echo(f"Task not found: {task_id}", err=True)
        sys.exit(1)
    click.echo(f"Completed {rec.id}: {rec.title}")


@tasks.command("postpone")
@click.argument("task_id")
@click.argument("new_due")
def tasks_postpone(task_id: str, new_due: str) -> None:
    """Reschedule a task; warns if repeatedly postponed."""
    store = TaskStore(_tasks_db())
    try:
        res = store.postpone_task(task_id, new_due)
    finally:
        store.close()
    if res is None:
        click.echo(f"Task not found: {task_id}", err=True)
        sys.exit(1)
    rec, review = res
    click.echo(f"Postponed {rec.id} to {rec.due_at_utc} (count={rec.postpone_count}).")
    if review:
        click.echo(
            "This task has been postponed repeatedly — is it still relevant, "
            "or should it be scheduled for later / archived?"
        )


@tasks.command("deadlines")
@click.option("--hours", default=72.0, show_default=True, type=float)
def tasks_deadlines(hours: float) -> None:
    """Show open tasks due within --hours."""
    store = TaskStore(_tasks_db())
    try:
        items = store.upcoming_deadlines(within_hours=hours)
    finally:
        store.close()
    if not items:
        click.echo(f"No deadlines within {hours:.0f}h.")
        return
    for t in items:
        click.echo(f"[{t.priority}] {t.due_at_utc[:16]} — {t.title} ({t.id})")


@tasks.command("review")
def tasks_review() -> None:
    """List repeatedly postponed tasks needing relevance review."""
    store = TaskStore(_tasks_db())
    try:
        items = store.tasks_needing_review()
    finally:
        store.close()
    if not items:
        click.echo("No tasks flagged for relevance review.")
        return
    for t in items:
        click.echo(f"{t.id} (postponed {t.postpone_count}x): {t.title}")


@tasks.command("due")
def tasks_due_reminders() -> None:
    """List reminders currently due."""
    store = TaskStore(_tasks_db())
    try:
        items = store.get_due_reminders()
    finally:
        store.close()
    if not items:
        click.echo("No due reminders.")
        return
    for r in items:
        click.echo(f"[{r.priority}] {r.id}: {r.message} (dismissed={r.dismiss_count})")


@tasks.command("dismiss")
@click.argument("reminder_id")
def tasks_dismiss(reminder_id: str) -> None:
    """Dismiss a reminder without acting (schedules an automatic follow-up)."""
    store = TaskStore(_tasks_db())
    try:
        rec = store.dismiss_reminder(reminder_id)
    finally:
        store.close()
    if rec is None:
        click.echo(f"Reminder not found: {reminder_id}", err=True)
        sys.exit(1)
    click.echo(f"Follow-up scheduled for {rec.fire_at_utc} (dismiss_count={rec.dismiss_count}).")


@tasks.command("snooze")
@click.argument("reminder_id")
@click.argument("minutes", type=int)
def tasks_snooze(reminder_id: str, minutes: int) -> None:
    """Snooze a reminder for MINUTES minutes."""
    store = TaskStore(_tasks_db())
    try:
        rec = store.snooze_reminder(reminder_id, minutes)
    finally:
        store.close()
    if rec is None:
        click.echo(f"Reminder not found: {reminder_id}", err=True)
        sys.exit(1)
    click.echo(f"Snoozed {rec.id} until {rec.fire_at_utc}.")


__all__ = ["tasks"]
