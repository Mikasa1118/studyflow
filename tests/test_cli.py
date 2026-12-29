"""End-to-end command tests, each with an isolated SQLite file."""

import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

import studyflow
from studyflow.cli import main
from studyflow.database import open_database
from studyflow.services import StudyFlow


@pytest.fixture(autouse=True)
def terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COLUMNS", "140")
    monkeypatch.setenv("NO_COLOR", "1")


def invoke(db: Path, *args: str, code: int = 0) -> str:
    stdout, stderr = StringIO(), StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            result = main(["--db", str(db), *args])
        except SystemExit as error:
            result = error.code
    assert result == code, (stdout.getvalue(), stderr.getvalue())
    assert "Traceback" not in stderr.getvalue()
    if not code:
        assert not stderr.getvalue()
        return stdout.getvalue()
    assert stderr.getvalue()
    return stderr.getvalue()


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "data" / "study.db"
    invoke(path, "course", "add", "Math")
    invoke(path, "task", "add", "Quiz", "--course", "1", "--due", "2028-02-29")
    return path


def test_entry_point_and_default_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(sys, "argv", ["studyflow", "course", "add", "Physics"])
    assert studyflow.main() == 0
    assert "Added course 1" in capsys.readouterr().out
    default = tmp_path / ".studyflow" / "studyflow.db"
    assert default.is_file()
    assert "Physics" in invoke(default, "course", "list")


def test_help_and_empty_lists(tmp_path: Path) -> None:
    path = tmp_path / "demo.db"
    assert "--db" in invoke(path, "--help")
    assert "YYYY-MM-DD" in invoke(path, "task", "add", "--help")
    assert not path.exists()
    assert "No courses" in invoke(path, "course", "list")
    assert "No matching tasks" in invoke(path, "task", "list")


def test_course_uniqueness_and_rename(db: Path) -> None:
    assert "course 2" in invoke(db, "course", "add", "  Физик  ")
    assert "already exists" in invoke(db, "course", "add", "физик", code=1)
    assert "already exists" in invoke(db, "course", "rename", "1", " ФИЗИК ", code=1)
    assert "Math" in invoke(db, "course", "list")
    invoke(db, "course", "rename", "1", "Algebra")
    courses = invoke(db, "course", "list")
    assert all(value in courses for value in ["1", "Algebra", "2", "Физик"])
    assert "Math" not in courses
    assert "Algebra" in invoke(db, "task", "list")


def test_literal_unicode_and_sql_parameters(tmp_path: Path) -> None:
    path = tmp_path / "tasks.db"
    course = "[red]数学[/red]"
    title = "O'Neil :star: [bold]Тест[/bold]"
    description = "'); DROP TABLE courses; --"
    assert course in invoke(path, "course", "add", course)
    assert course in invoke(path, "course", "list")
    assert course in invoke(path, "course", "add", course, code=1)
    invoke(
        path,
        "task",
        "add",
        title,
        "--course",
        "1",
        "--due",
        "2027-01-02",
        "--description",
        description,
        "--type",
        "study",
        "--priority",
        "high",
    )
    listing = invoke(path, "task", "list")
    for value in (course, title, description, "study", "high", "2027-01-02"):
        assert value in listing


def test_edit_all_fields_and_preserve_omitted_fields(db: Path) -> None:
    original = invoke(db, "task", "list")
    assert all(word in original for word in ["assignment", "medium", "open"])
    invoke(db, "course", "add", "Physics")
    invoke(db, "task", "complete", "1")
    invoke(
        db,
        "task",
        "edit",
        "1",
        "--course",
        "2",
        "--title",
        "Final",
        "--description",
        "Read notes",
        "--due",
        "2027-11-30",
        "--priority",
        "low",
        "--type",
        "exam",
    )
    assert "Read notes" in invoke(db, "task", "list")
    invoke(db, "task", "edit", "1", "--description", "")
    with open_database(db) as conn:
        task = StudyFlow(conn).get_task(1)
        assert task.course.id == 2
        assert task.title == "Final"
        assert task.due.isoformat() == "2027-11-30"
        assert task.priority == "low"
        assert task.task_type == "exam"
        assert task.completed
        assert task.description == ""


def test_order_filters_and_transitions(db: Path) -> None:
    invoke(db, "course", "add", "Art")
    for course, title in [("2", "Sketch"), ("1", "Equations")]:
        invoke(db, "task", "add", title, "--course", course, "--due", "2027-01-01")
    tasks = invoke(db, "task", "list")
    assert tasks.index("Sketch") < tasks.index("Equations") < tasks.index("Quiz")
    invoke(db, "task", "complete", "1")
    assert "already completed" in invoke(db, "task", "complete", "1", code=1)
    opened = invoke(db, "task", "list", "--course", "1", "--status", "open")
    assert "Equations" in opened and "Sketch" not in opened and "Quiz" not in opened
    done = invoke(db, "task", "list", "--status", "completed")
    assert "Quiz" in done and "Sketch" not in done and "Equations" not in done
    invoke(db, "task", "reopen", "1")
    assert "already open" in invoke(db, "task", "reopen", "1", code=1)
    assert "Quiz" in invoke(db, "task", "list", "--status", "open")


@pytest.mark.parametrize("answer", ["n\n", "\n", "", "maybe\n"])
def test_delete_requires_confirmation(
    db: Path, monkeypatch: pytest.MonkeyPatch, answer: str
) -> None:
    monkeypatch.setattr(sys, "stdin", StringIO(answer))
    assert "cancelled" in invoke(db, "task", "delete", "1")
    assert "Quiz" in invoke(db, "task", "list")


@pytest.mark.parametrize("options", [[], ["--yes"]])
def test_confirm_delete(
    db: Path, monkeypatch: pytest.MonkeyPatch, options: list[str]
) -> None:
    monkeypatch.setattr(sys, "stdin", StringIO("" if options else "YES\n"))
    result = invoke(db, "task", "delete", "1", *options)
    assert "Deleted task 1" in result
    assert ("Quiz" in result) == (not options)
    assert "Quiz" not in invoke(db, "task", "list")


@pytest.mark.parametrize(
    "args, code, message",
    [
        (["course", "add", " \t"], 1, "blank"),
        (["course", "rename", "1", " "], 1, "blank"),
        (["course", "rename", "9", "Art"], 1, "Course 9"),
        (["task", "add", " ", "--course", "1", "--due", "2027-01-01"], 1, "blank"),
        (["task", "add", "A", "--course", "8", "--due", "2027-01-01"], 1, "Course 8"),
        (["task", "edit", "1", "--title", "  "], 1, "blank"),
        (["task", "edit", "1", "--course", "9", "--title", "New"], 1, "Course 9"),
        (["task", "edit", "1"], 1, "at least one"),
        (["task", "edit", "1", "--due", "2027-02-29"], 2, "YYYY-MM-DD"),
        (["task", "edit", "1", "--due", "20270101"], 2, "YYYY-MM-DD"),
        (["task", "edit", "1", "--due", "2027-1-1"], 2, "YYYY-MM-DD"),
        (["task", "edit", "1", "--priority", "urgent"], 2, "--priority"),
        (["task", "edit", "1", "--type", "lab"], 2, "--type"),
        (["task", "list", "--status", "unknown"], 2, "--status"),
        (["task", "list", "--course", "9"], 1, "Course 9"),
        (["task", "list", "--course", "0"], 2, "positive"),
        (["task", "list", "--course", "abc"], 2, "positive"),
        (["task", "complete", str(2**63)], 2, "positive"),
        (["task", "edit", "9", "--title", "X"], 1, "Task 9"),
        (["task", "complete", "9"], 1, "Task 9"),
        (["task", "reopen", "9"], 1, "Task 9"),
        (["task", "delete", "9"], 1, "Task 9"),
        (["task", "delete", "9", "--yes"], 1, "Task 9"),
        (["task", "delete", "1", "--y"], 2, "--y"),
    ],
)
def test_reject_invalid_input_without_changes(
    db: Path, args: list[str], code: int, message: str
) -> None:
    before = invoke(db, "task", "list")
    assert message in invoke(db, *args, code=code)
    assert invoke(db, "task", "list") == before


def test_invalid_database_path(tmp_path: Path) -> None:
    assert "Database error" in invoke(tmp_path, "course", "list", code=1)


def test_compact_listing_preserves_task_details(
    db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COLUMNS", "80")
    listing = invoke(db, "task", "list")
    assert "assignment" in listing and "medium" in listing
    assert "2028-02-29" in listing and "Quiz" in listing


def test_unavailable_home(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing_home() -> Path:
        raise RuntimeError("No home directory")

    monkeypatch.setattr(Path, "home", missing_home)
    with redirect_stderr(StringIO()) as errors:
        assert main(["course", "list"]) == 1
    assert "Cannot resolve database path" in errors.getvalue()


def test_interrupted_delete(db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupt() -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupt)
    assert "Cancelled" in invoke(db, "task", "delete", "1", code=130)
    assert "Quiz" in invoke(db, "task", "list")


def test_installed_cli_across_processes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COLUMNS", "80")
    command = ["studyflow", "--db", str(tmp_path / "demo.db")]

    def run(*args: str) -> str:
        result = subprocess.run(
            [*command, *args], capture_output=True, encoding="utf-8", check=False
        )
        assert result.returncode == 0, result.stderr
        return result.stdout

    run("course", "add", "Calculus")
    assert "Calculus" in run("course", "list")
    run("course", "rename", "1", "Calculus I")
    run(
        "task",
        "add",
        "Problem set",
        "--course",
        "1",
        "--due",
        "2027-03-12",
        "--priority",
        "high",
    )
    run("task", "edit", "1", "--description", "Exercises 1-5")
    run("task", "complete", "1")
    assert "Problem set" in run(
        "task", "list", "--course", "1", "--status", "completed"
    )
    run("task", "reopen", "1")
    assert "Exercises 1-5" in run("task", "list", "--status", "open")
    run("task", "edit", "1", "--title", "[red]Математик[/red]")
    listing = run("task", "list", "--status", "open")
    assert "[red]Математик[/red]" in listing and "Calculus I" in listing
    run("task", "delete", "1", "--yes")
    assert "No matching tasks" in run("task", "list")
