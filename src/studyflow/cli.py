"""Argument parsing, command dispatch, and terminal output."""

import argparse
import sqlite3
import sys
from datetime import date
from io import TextIOWrapper
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.text import Text

from .database import open_database
from .models import (
    Course,
    Priority,
    StudyFlowError,
    Task,
    TaskType,
    parse_date,
    parse_id,
)
from .reports import Progress, WeekPlan, export_csv, statistics, weekly_plan
from .services import StudyFlow, overdue_tasks, upcoming_tasks


def _id(value: str) -> int:
    try:
        return parse_id(value)
    except StudyFlowError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def _date(value: str) -> date:
    try:
        return parse_date(value)
    except StudyFlowError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def _days(value: str) -> int:
    if not value.isdecimal() or int(value) < 1:
        raise argparse.ArgumentTypeError("Days must be a positive integer.")
    return int(value)


def _task_fields(parser: argparse.ArgumentParser, *, adding: bool) -> None:
    if adding:
        parser.add_argument("title", help="Task title")
    else:
        parser.add_argument("--title", help="New task title")
    parser.add_argument(
        "--course", type=_id, required=adding, metavar="ID", help="Course ID"
    )
    parser.add_argument(
        "--due", type=_date, required=adding, metavar="YYYY-MM-DD", help="Due date"
    )
    parser.add_argument(
        "--description", default="" if adding else None, help="Optional task details"
    )
    parser.add_argument(
        "--type",
        dest="task_type",
        type=TaskType,
        choices=list(TaskType),
        default=TaskType.ASSIGNMENT if adding else None,
        help="Task type (default: assignment)" if adding else "New task type",
    )
    parser.add_argument(
        "--priority",
        type=Priority,
        choices=list(Priority),
        default=Priority.MEDIUM if adding else None,
        help="Priority (default: medium)" if adding else "New priority",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="studyflow", description="Manage courses and study tasks locally."
    )
    parser.add_argument(
        "--db",
        type=Path,
        metavar="PATH",
        help="SQLite file (default: ~/.studyflow/studyflow.db)",
    )
    groups = parser.add_subparsers(dest="group", required=True)
    courses = groups.add_parser("course", help="Manage courses").add_subparsers(
        dest="action", required=True
    )
    courses.add_parser("add", help="Create a course").add_argument("name")
    courses.add_parser("list", help="Show course IDs and names")
    rename = courses.add_parser("rename", help="Change a course name")
    rename.add_argument("course_id", type=_id)
    rename.add_argument("name", help="New course name")

    tasks = groups.add_parser("task", help="Manage study tasks").add_subparsers(
        dest="action", required=True
    )
    _task_fields(tasks.add_parser("add", help="Create an open task"), adding=True)
    listing = tasks.add_parser("list", help="Show tasks in due date order")
    listing.add_argument("--course", type=_id, metavar="ID", help="Only this course")
    listing.add_argument(
        "--status",
        choices=["all", "open", "completed"],
        default="all",
        help="Filter by completion status (default: all)",
    )
    edit = tasks.add_parser("edit", help="Change one or more task fields")
    edit.add_argument("task_id", type=_id)
    _task_fields(edit, adding=False)
    for action, help_text in [
        ("complete", "Mark an open task completed"),
        ("reopen", "Reopen a completed task"),
        ("delete", "Delete a task after confirmation"),
    ]:
        command = tasks.add_parser(action, help=help_text, allow_abbrev=False)
        command.add_argument("task_id", type=_id)
        if action == "delete":
            command.add_argument("--yes", action="store_true", help="Skip confirmation")

    upcoming = tasks.add_parser("upcoming", help="Show open tasks due from today")
    upcoming.add_argument(
        "--days",
        type=_days,
        default=7,
        help="Days including the first day (default: 7)",
    )
    overdue = tasks.add_parser("overdue", help="Show open tasks past their due date")
    reports = groups.add_parser(
        "report", help="Plan and review study progress"
    ).add_subparsers(dest="action", required=True)
    week = reports.add_parser("week", help="Group open tasks by day for seven days")
    week.add_argument(
        "--start", type=_date, metavar="YYYY-MM-DD", help="First day (default: today)"
    )
    stats = reports.add_parser("stats", help="Show overall and per-course progress")
    for command in (upcoming, overdue, stats):
        command.add_argument(
            "--as-of",
            type=_date,
            metavar="YYYY-MM-DD",
            help="Reference date (default: today)",
        )

    exports = groups.add_parser("export", help="Export local data").add_subparsers(
        dest="action", required=True
    )
    csv = exports.add_parser("csv", help="Export all tasks to CSV", allow_abbrev=False)
    csv.add_argument("path", type=Path, metavar="PATH", help="Destination CSV file")
    csv.add_argument("--force", action="store_true", help="Replace an existing file")
    return parser


def _show_courses(console: Console, courses: list[Course]) -> None:
    if not courses:
        console.print("No courses yet.")
        return
    table = Table("ID", "Course", title="Courses")
    for course in courses:
        table.add_row(str(course.id), Text(course.name))
    console.print(table)


def _show_tasks(
    console: Console, tasks: list[Task], heading: str | None = None
) -> None:
    if not tasks:
        if heading:
            console.print(heading, style="bold")
        console.print("No matching tasks.")
        return
    table = Table(title=heading or "Tasks", show_lines=True)
    table.add_column("ID", justify="right")
    table.add_column("Course", overflow="fold")
    table.add_column("Task", overflow="fold")
    table.add_column("Due", no_wrap=True)
    compact = console.width < 100
    if not compact:
        table.add_column("Type")
        table.add_column("Priority")
    table.add_column("Status")
    for task in tasks:
        title = Text(task.title, style="bold")
        if task.description:
            title.append("\n" + task.description, style="dim")
        details = [task.task_type.value, task.priority.value]
        if compact:
            title.append(f"\n{task.task_type} / {task.priority} priority", style="cyan")
        table.add_row(
            str(task.id),
            Text(task.course.name),
            title,
            task.due.isoformat(),
            *([] if compact else details),
            "completed" if task.completed else "open",
        )
    console.print(table)


def _show_week(console: Console, plan: WeekPlan) -> None:
    table = Table("Day", "Count", "Open tasks", title="Weekly plan", show_lines=True)
    for day, tasks in plan.days.items():
        entries = [
            f"#{t.id}  {t.course.name} / {t.title} ({t.priority})" for t in tasks
        ]
        table.add_row(
            f"{day:%a} {day.isoformat()}", str(len(tasks)), Text("\n".join(entries))
        )
    console.print(table)
    _show_tasks(console, plan.overdue, f"Overdue before the plan ({len(plan.overdue)})")


def _show_stats(
    console: Console, as_of: date, overall: Progress, by_course: dict[Course, Progress]
) -> None:
    table = Table(title=f"Study progress as of {as_of}")
    table.add_column("Course", overflow="fold")
    for label in ("Total", "Completed", "Incomplete", "Overdue", "Completion"):
        table.add_column(label, justify="right")

    def add_row(name: str, progress: Progress) -> None:
        table.add_row(
            Text(name),
            str(progress.total),
            str(progress.completed),
            str(progress.incomplete),
            str(progress.overdue),
            f"{progress.percentage:.1f}%",
        )

    add_row("Overall", overall)
    table.add_section()
    for course, progress in by_course.items():
        add_row(course.name, progress)
    console.print(table)


def _delete_task(database: Path, task_id: int, yes: bool, console: Console) -> str:
    confirmed = None
    if not yes:
        # Release the read transaction before waiting for interactive input.
        with open_database(database) as db:
            confirmed = StudyFlow(db).get_task(task_id)
        console.print(
            Text(f'Delete task {task_id} "{confirmed.title}"? [y/N] '), end=""
        )
        try:
            answer = input().strip().casefold()
        except EOFError:
            answer = ""
        if answer not in {"y", "yes"}:
            return "Deletion cancelled."
    with open_database(database) as db:
        StudyFlow(db).delete_task(task_id, expected=confirmed)
    return f"Deleted task {task_id}."


def _dispatch(
    args: argparse.Namespace, flow: StudyFlow, console: Console, database: Path
) -> str | None:
    """Return success messages for display after the transaction commits."""
    match args.group, args.action:
        case "course", "add":
            course = flow.add_course(args.name)
            return f"Added course {course.id}: {course.name}"
        case "course", "list":
            _show_courses(console, flow.list_courses())
        case "course", "rename":
            flow.rename_course(args.course_id, args.name)
            return f"Renamed course {args.course_id}."
        case "task", "add":
            task_id = flow.add_task(
                args.course,
                args.title,
                args.due,
                args.description,
                args.task_type,
                args.priority,
            )
            return f"Added task {task_id}."
        case "task", "list":
            completed = {"all": None, "open": False, "completed": True}[args.status]
            _show_tasks(console, flow.list_tasks(args.course, completed))
        case "task", "upcoming":
            as_of = args.as_of or date.today()
            tasks = upcoming_tasks(flow.list_tasks(completed=False), as_of, args.days)
            unit = "day" if args.days == 1 else "days"
            _show_tasks(console, tasks, f"Upcoming from {as_of} ({args.days} {unit})")
        case "task", "overdue":
            as_of = args.as_of or date.today()
            tasks = overdue_tasks(flow.list_tasks(completed=False), as_of)
            _show_tasks(console, tasks, f"Overdue before {as_of}")
        case "report", "week":
            plan = weekly_plan(
                flow.list_tasks(completed=False), args.start or date.today()
            )
            _show_week(console, plan)
        case "report", "stats":
            as_of = args.as_of or date.today()
            overall, by_course = statistics(
                flow.list_courses(), flow.list_tasks(), as_of
            )
            _show_stats(console, as_of, overall, by_course)
        case "export", "csv":
            tasks = flow.list_tasks()
            export_csv(tasks, args.path, force=args.force, database=database)
            return f"Exported {len(tasks)} tasks to {args.path}."
        case "task", "edit":
            flow.edit_task(
                args.task_id,
                course_id=args.course,
                title=args.title,
                due=args.due,
                description=args.description,
                task_type=args.task_type,
                priority=args.priority,
            )
            return f"Updated task {args.task_id}."
        case "task", "complete" | "reopen":
            complete = args.action == "complete"
            flow.set_completed(args.task_id, complete)
            return f"{'Completed' if complete else 'Reopened'} task {args.task_id}."
    return None


def main(argv: list[str] | None = None) -> int:
    # Redirected Windows streams may use a code page that loses Unicode text.
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            if isinstance(stream, TextIOWrapper) and not stream.isatty():
                stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        try:
            path = (
                args.db.expanduser()
                if args.db
                else Path.home() / ".studyflow" / "studyflow.db"
            )
        except RuntimeError as error:
            raise StudyFlowError(f"Cannot resolve database path. {error}") from error
        console = Console()
        if (args.group, args.action) == ("task", "delete"):
            message = _delete_task(path, args.task_id, args.yes, console)
        else:
            with open_database(path) as db:
                message = _dispatch(args, StudyFlow(db), console, path)
        if message:
            console.print(Text(message))
    except StudyFlowError as error:
        Console(stderr=True).print(Text(f"Error: {error}", style="red"))
        return 1
    except (OSError, sqlite3.Error) as error:
        Console(stderr=True).print(Text(f"Database error: {error}", style="red"))
        return 1
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    return 0
