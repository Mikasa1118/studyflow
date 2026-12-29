"""Deadline and progress reports against a fixed leap-year calendar."""

from datetime import date, timedelta
from pathlib import Path

import pytest
from test_cli import invoke

from studyflow import cli
from studyflow.database import open_database
from studyflow.models import Priority
from studyflow.reports import Progress, statistics, weekly_plan
from studyflow.services import StudyFlow, overdue_tasks, upcoming_tasks

START = date(2028, 2, 27)


@pytest.fixture
def calendar_db(tmp_path: Path) -> Path:
    path = tmp_path / "calendar.db"
    with open_database(path) as db:
        flow = StudyFlow(db)
        math = flow.add_course("Math")
        art = flow.add_course("[red]Art[/red]")
        flow.add_course("Empty")
        for course, title, offset, priority in [
            (math, "Low", 0, Priority.LOW),
            (math, "First", 0, Priority.HIGH),
            (art, "Second", 0, Priority.HIGH),
            (art, "Middle", 0, Priority.MEDIUM),
            (math, "Leap", 2, Priority.MEDIUM),
            (art, "Last", 6, Priority.LOW),
            (art, "Outside", 7, Priority.HIGH),
            (math, "Late", -1, Priority.LOW),
            (art, "Urgent", -1, Priority.HIGH),
            (art, "Older", -2, Priority.LOW),
        ]:
            flow.add_task(
                course.id, title, START + timedelta(days=offset), priority=priority
            )
        for offset in (-1, 0, 6):
            task_id = flow.add_task(
                math.id, f"Finished {offset}", START + timedelta(days=offset)
            )
            flow.set_completed(task_id, True)
    return path


def test_deadlines_sort_boundaries_and_exclusions(calendar_db: Path) -> None:
    with open_database(calendar_db) as db:
        tasks = StudyFlow(db).list_tasks()
    tasks.reverse()
    assert [t.title for t in upcoming_tasks(tasks, START, 7)] == [
        "First",
        "Second",
        "Middle",
        "Low",
        "Leap",
        "Last",
    ]
    assert [t.title for t in overdue_tasks(tasks, START)] == ["Older", "Urgent", "Late"]
    upcoming = invoke(calendar_db, "task", "upcoming", "--as-of", str(START))
    assert (
        "Last" in upcoming and "Outside" not in upcoming and "Finished" not in upcoming
    )
    assert upcoming.index("First") < upcoming.index("Second") < upcoming.index("Middle")
    today = invoke(
        calendar_db, "task", "upcoming", "--days", "1", "--as-of", str(START)
    )
    assert "First" in today and "Leap" not in today and "Late" not in today
    overdue = invoke(calendar_db, "task", "overdue", "--as-of", str(START))
    assert overdue.index("Older") < overdue.index("Urgent") < overdue.index("Late")
    assert "First" not in overdue and "Finished" not in overdue


def test_week_shows_all_days_and_separate_backlog(calendar_db: Path) -> None:
    with open_database(calendar_db) as db:
        tasks = StudyFlow(db).list_tasks()
    plan = weekly_plan(tasks, START)
    assert list(plan.days) == [START + timedelta(days=i) for i in range(7)]
    assert [len(items) for items in plan.days.values()] == [4, 0, 1, 0, 0, 0, 1]
    assert [t.title for t in plan.overdue] == ["Older", "Urgent", "Late"]
    output = invoke(calendar_db, "report", "week", "--start", str(START))
    week, backlog = output.split("Overdue before the plan (3)")
    assert all(str(day) in week for day in plan.days)
    assert "Last" in week and "Leap" in week and "Urgent" not in week
    assert "Urgent" in backlog and "First" not in backlog
    assert "Outside" not in output and "Finished" not in output
    assert "[red]Art[/red]" in week


def test_progress_and_read_only_commands(calendar_db: Path, tmp_path: Path) -> None:
    before = calendar_db.read_bytes()
    with open_database(calendar_db) as db:
        flow = StudyFlow(db)
        courses, tasks = flow.list_courses(), flow.list_tasks()
    overall, by_course = statistics(courses, tasks, START)
    assert overall == Progress(total=13, completed=3, overdue=3)
    assert overall.incomplete == 10
    assert overall.percentage == pytest.approx(300 / 13)
    assert list(by_course.values()) == [
        Progress(7, 3, 1),
        Progress(6, 0, 2),
        Progress(0, 0, 0),
    ]
    assert statistics(courses, tasks, START + timedelta(days=1))[0].overdue == 7
    output = invoke(calendar_db, "report", "stats", "--as-of", str(START))
    assert "Overall" in output and "23.1%" in output and "42.9%" in output
    assert "[red]Art[/red]" in output and "Empty" in output and "0.0%" in output
    invoke(calendar_db, "report", "week", "--start", str(START))
    invoke(calendar_db, "task", "upcoming", "--as-of", str(START))
    invoke(calendar_db, "task", "overdue", "--as-of", str(START))
    invoke(calendar_db, "export", "csv", str(tmp_path / "all.csv"))
    assert calendar_db.read_bytes() == before


def test_empty_reports_and_local_date_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FixedDate(date):
        @classmethod
        def today(cls) -> date:
            return date(2027, 12, 31)

    monkeypatch.setattr(cli, "date", FixedDate)
    path = tmp_path / "empty.db"
    for action in ("upcoming", "overdue"):
        output = invoke(path, "task", action)
        assert "2027-12-31" in output and "No matching tasks" in output
    week = invoke(path, "report", "week")
    assert "2027-12-31" in week and "2028-01-06" in week and "2028-01-07" not in week
    assert "Overdue before the plan (0)" in week
    stats = invoke(path, "report", "stats")
    assert "Overall" in stats and "0.0%" in stats and "2027-12-31" in stats


@pytest.mark.parametrize("days", ["0", "-1", "1.5", "seven"])
def test_invalid_day_counts(tmp_path: Path, days: str) -> None:
    error = invoke(tmp_path / "db", "task", "upcoming", "--days", days, code=2)
    assert "positive integer" in error


@pytest.mark.parametrize(
    "command",
    [
        ("task", "upcoming", "--as-of"),
        ("task", "overdue", "--as-of"),
        ("report", "stats", "--as-of"),
        ("report", "week", "--start"),
    ],
)
def test_report_dates_must_be_valid(tmp_path: Path, command: tuple[str, ...]) -> None:
    assert "YYYY-MM-DD" in invoke(tmp_path / "db", *command, "2027-02-29", code=2)


def test_date_overflow_is_reported(tmp_path: Path) -> None:
    db = tmp_path / "db"
    assert "9999-12-31" in invoke(db, "report", "week", "--start", "9999-12-26", code=1)
    assert "9999-12-31" in invoke(
        db, "task", "upcoming", "--days", "999999999999", code=1
    )
    assert "No matching" in invoke(
        db, "task", "upcoming", "--as-of", "9999-12-31", "--days", "1"
    )
