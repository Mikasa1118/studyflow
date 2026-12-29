"""Build reports and CSV exports from a snapshot of course and task data."""

import csv
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .models import Course, StudyFlowError, Task
from .services import overdue_tasks, upcoming_tasks


@dataclass(frozen=True)
class WeekPlan:
    days: dict[date, list[Task]]
    overdue: list[Task]


def weekly_plan(tasks: list[Task], start: date) -> WeekPlan:
    upcoming = upcoming_tasks(tasks, start, 7)
    days: dict[date, list[Task]] = {start + timedelta(days=i): [] for i in range(7)}
    for task in upcoming:
        days[task.due].append(task)
    return WeekPlan(days, overdue_tasks(tasks, start))


@dataclass(frozen=True)
class Progress:
    total: int
    completed: int
    overdue: int

    @property
    def incomplete(self) -> int:
        return self.total - self.completed

    @property
    def percentage(self) -> float:
        return 100 * self.completed / self.total if self.total else 0.0


def _progress(tasks: list[Task], as_of: date) -> Progress:
    return Progress(
        total=len(tasks),
        completed=sum(task.completed for task in tasks),
        overdue=sum(not task.completed and task.due < as_of for task in tasks),
    )


def statistics(
    courses: list[Course], tasks: list[Task], as_of: date
) -> tuple[Progress, dict[Course, Progress]]:
    by_course: dict[int, list[Task]] = {course.id: [] for course in courses}
    for task in tasks:
        by_course[task.course.id].append(task)
    return _progress(tasks, as_of), {
        course: _progress(by_course[course.id], as_of) for course in courses
    }


def _spreadsheet_text(value: str) -> str:
    """Keep formula-like input literal, including after leading whitespace."""
    for char in value:
        if char in "=+-@＝＋－＠\t\r\n":
            return "'" + value
        if not char.isspace() and char != "\ufeff":
            break
    return value


def export_csv(tasks: list[Task], path: Path, *, force: bool, database: Path) -> None:
    """Create an Excel-friendly CSV, never replacing the active database."""
    try:
        path = path.expanduser()
        if path.exists():
            if not path.is_file():
                raise StudyFlowError(
                    f"Cannot export CSV to {path}. Choose a file path."
                )
            if database.exists() and path.samefile(database):
                raise StudyFlowError("Cannot export CSV over the active database.")
        with path.open("w" if force else "x", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file, quoting=csv.QUOTE_ALL)
            writer.writerow(
                [
                    "id",
                    "course",
                    "title",
                    "description",
                    "due_date",
                    "type",
                    "priority",
                    "status",
                ]
            )
            for task in tasks:
                writer.writerow(
                    [
                        task.id,
                        _spreadsheet_text(task.course.name),
                        _spreadsheet_text(task.title),
                        _spreadsheet_text(task.description),
                        task.due.isoformat(),
                        task.task_type.value,
                        task.priority.value,
                        "completed" if task.completed else "open",
                    ]
                )
    except FileExistsError as error:
        raise StudyFlowError(
            f"{path} already exists. Use --force to replace it."
        ) from error
    except (OSError, RuntimeError, csv.Error) as error:
        raise StudyFlowError(f"Cannot export CSV to {path}: {error}") from error
