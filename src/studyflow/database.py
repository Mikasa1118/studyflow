"""SQLite schema and persistence for courses and tasks."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from .models import (
    Course,
    Priority,
    StudyFlowError,
    Task,
    TaskDetails,
    TaskType,
    parse_date,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    name_key TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id),
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    description TEXT NOT NULL DEFAULT '',
    due TEXT NOT NULL,
    task_type TEXT NOT NULL CHECK (task_type IN ('assignment', 'exam', 'study')),
    priority TEXT NOT NULL CHECK (priority IN ('low', 'medium', 'high')),
    completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1))
);

CREATE INDEX IF NOT EXISTS tasks_by_course ON tasks(course_id);
"""

TASK_QUERY = """
SELECT t.*, c.name AS course_name
FROM tasks AS t JOIN courses AS c ON t.course_id = c.id
"""


@contextmanager
def open_database(path: Path) -> Iterator[sqlite3.Connection]:
    """Initialize the schema and commit the command only if it succeeds."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, autocommit=True)) as db:
        db.row_factory = sqlite3.Row
        # SQLite only allows changing foreign key enforcement outside a transaction.
        db.execute("PRAGMA foreign_keys = ON")
        db.autocommit = False
        with db:
            db.executescript(SCHEMA)
            yield db


def insert_course(db: sqlite3.Connection, name: str) -> Course:
    # SQLite's built-in NOCASE only folds ASCII letters.
    row = db.execute(
        "INSERT INTO courses (name, name_key) VALUES (?, ?) RETURNING id",
        (name, name.casefold()),
    ).fetchone()
    return Course(row["id"], name)


def list_courses(db: sqlite3.Connection) -> list[Course]:
    rows = db.execute("SELECT id, name FROM courses ORDER BY id")
    return [Course(row["id"], row["name"]) for row in rows]


def get_course(db: sqlite3.Connection, course_id: int) -> Course | None:
    row = db.execute(
        "SELECT id, name FROM courses WHERE id = ?", (course_id,)
    ).fetchone()
    return Course(row["id"], row["name"]) if row else None


def rename_course(db: sqlite3.Connection, course_id: int, name: str) -> None:
    db.execute(
        "UPDATE courses SET name = ?, name_key = ? WHERE id = ?",
        (name, name.casefold(), course_id),
    )


def _fields(task: TaskDetails) -> tuple[int, str, str, str, str, str]:
    return (
        task.course.id,
        task.title,
        task.description,
        task.due.isoformat(),
        task.task_type.value,
        task.priority.value,
    )


def insert_task(db: sqlite3.Connection, task: TaskDetails) -> int:
    row = db.execute(
        """INSERT INTO tasks (course_id, title, description, due, task_type, priority)
           VALUES (?, ?, ?, ?, ?, ?) RETURNING id""",
        _fields(task),
    ).fetchone()
    return row["id"]


def _task(row: sqlite3.Row) -> Task:
    try:
        due = parse_date(row["due"])
    except (StudyFlowError, TypeError) as error:
        raise StudyFlowError(
            f"Invalid due date stored for task {row['id']}. Expected YYYY-MM-DD."
        ) from error
    return Task(
        id=row["id"],
        course=Course(row["course_id"], row["course_name"]),
        title=row["title"],
        description=row["description"],
        due=due,
        task_type=TaskType(row["task_type"]),
        priority=Priority(row["priority"]),
        completed=bool(row["completed"]),
    )


def get_task(db: sqlite3.Connection, task_id: int) -> Task | None:
    row = db.execute(TASK_QUERY + " WHERE t.id = ?", (task_id,)).fetchone()
    return _task(row) if row else None


def list_tasks(
    db: sqlite3.Connection, course_id: int | None, completed: bool | None
) -> list[Task]:
    query = TASK_QUERY + " WHERE 1=1"
    params: list[int] = []
    if course_id is not None:
        query += " AND t.course_id = ?"
        params.append(course_id)
    if completed is not None:
        query += " AND t.completed = ?"
        params.append(completed)
    query += " ORDER BY t.due, t.id"
    return [_task(row) for row in db.execute(query, params)]


def update_task(db: sqlite3.Connection, task: Task) -> None:
    db.execute(
        """UPDATE tasks SET course_id = ?, title = ?, description = ?, due = ?,
           task_type = ?, priority = ?, completed = ? WHERE id = ?""",
        (*_fields(task), task.completed, task.id),
    )


def delete_task(db: sqlite3.Connection, task_id: int) -> None:
    db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
