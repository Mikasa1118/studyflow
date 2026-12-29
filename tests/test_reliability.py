"""File safety, date boundaries and SQLite transaction regressions."""

import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
from test_cli import invoke

from studyflow.database import open_database
from studyflow.services import StudyFlow


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "study.db"
    with open_database(path) as db:
        flow = StudyFlow(db)
        course = flow.add_course("Art")
        flow.add_task(course.id, "Sketch", date.min)
    return path


def test_force_preserves_another_sqlite_database(
    database: Path, tmp_path: Path
) -> None:
    backup = tmp_path / "backup"
    backup.write_bytes(database.read_bytes())
    before = backup.read_bytes()
    error = invoke(database, "export", "csv", str(backup), "--force", code=1)
    assert "SQLite" in error
    assert backup.read_bytes() == before


def test_force_rejects_hard_link_to_database(database: Path, tmp_path: Path) -> None:
    alias = tmp_path / "alias.csv"
    alias.hardlink_to(database)
    assert "active database" in invoke(
        database, "export", "csv", str(alias), "--force", code=1
    )
    assert "Sketch" in invoke(database, "task", "list")


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
def test_export_avoids_sqlite_sidecars(database: Path, suffix: str) -> None:
    path = Path(str(database) + suffix)
    assert "Cannot export CSV" in invoke(
        database, "export", "csv", str(path), "--force", code=1
    )
    assert not path.exists()


@pytest.mark.parametrize("force", [False, True])
def test_write_failure_preserves_destination(
    database: Path, tmp_path: Path, force: bool
) -> None:
    target = tmp_path / "tasks.csv"
    if force:
        target.write_bytes(b"previous export")
    before = set(tmp_path.iterdir())
    options = ["--force"] if force else []
    with patch("studyflow.reports.csv.writer", side_effect=OSError("disk full")):
        error = invoke(database, "export", "csv", str(target), *options, code=1)
    assert "disk full" in " ".join(error.split())
    assert set(tmp_path.iterdir()) == before
    if force:
        assert target.read_bytes() == b"previous export"


def test_permission_errors_are_reported(database: Path, tmp_path: Path) -> None:
    with patch(
        "studyflow.database.sqlite3.connect", side_effect=PermissionError("denied")
    ):
        assert "Database error" in invoke(database, "course", "list", code=1)
    target = tmp_path / "tasks.csv"
    with patch("studyflow.reports.csv.writer", side_effect=PermissionError("denied")):
        assert "denied" in invoke(database, "export", "csv", str(target), code=1)


@pytest.mark.parametrize("due", ["2027-02-29", "20280102"])
def test_invalid_stored_date_reports_task_id(database: Path, due: str) -> None:
    with open_database(database) as db:
        db.execute("UPDATE tasks SET due = ? WHERE id = 1", (due,))
    error = invoke(database, "report", "week", code=1)
    assert "task 1" in error.lower() and "date" in error.lower()


def test_calendar_limits(database: Path) -> None:
    assert "Sketch" in invoke(database, "report", "week", "--start", "0001-01-01")
    assert "9999-12-31" in invoke(database, "report", "week", "--start", "9999-12-25")
    assert "YYYY-MM-DD" in invoke(
        database, "report", "week", "--start", "0000-01-01", code=2
    )


def test_connection_closes_on_failure_and_success(database: Path) -> None:
    with pytest.raises(RuntimeError, match="abort"), open_database(database) as failed:
        StudyFlow(failed).add_course("Uncommitted")
        raise RuntimeError("abort")
    with pytest.raises(sqlite3.ProgrammingError):
        failed.execute("SELECT 1")
    with open_database(database) as db:
        assert [c.name for c in StudyFlow(db).list_courses()] == ["Art"]
    with pytest.raises(sqlite3.ProgrammingError):
        db.execute("SELECT 1")


def test_delete_prompt_allows_concurrent_writer(
    database: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def answer() -> str:
        with closing(sqlite3.connect(database, timeout=0)) as other, other:
            other.execute("UPDATE tasks SET title = 'Revised' WHERE id = 1")
        return "yes"

    monkeypatch.setattr("builtins.input", answer)
    error = invoke(database, "task", "delete", "1", code=1)
    assert "changed" in error.lower()
    assert "Revised" in invoke(database, "task", "list")
