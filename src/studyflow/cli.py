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
from .services import StudyFlow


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
    return parser


def _show_courses(console: Console, courses: list[Course]) -> None:
    if not courses:
        console.print("No courses yet.")
        return
    table = Table("ID", "Course", title="Courses")
    for course in courses:
        table.add_row(str(course.id), Text(course.name))
    console.print(table)


def _show_tasks(console: Console, tasks: list[Task]) -> None:
    if not tasks:
        console.print("No matching tasks.")
        return
    table = Table(title="Tasks", show_lines=True)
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


def _dispatch(
    args: argparse.Namespace, flow: StudyFlow, console: Console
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
        case "task", "delete":
            if not args.yes:
                task = flow.get_task(args.task_id)
                console.print(
                    Text(f'Delete task {task.id} "{task.title}"? [y/N] '), end=""
                )
                try:
                    answer = input().strip().casefold()
                except EOFError:
                    answer = ""
                if answer not in {"y", "yes"}:
                    return "Deletion cancelled."
            flow.delete_task(args.task_id)
            return f"Deleted task {args.task_id}."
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
        with open_database(path) as db:
            message = _dispatch(args, StudyFlow(db), console)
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
