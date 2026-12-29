"""CSV interoperability, spreadsheet safeguards, and file handling."""

import codecs
import csv
from datetime import date
from pathlib import Path

from test_cli import invoke

from studyflow.database import open_database
from studyflow.models import Priority, TaskType
from studyflow.services import StudyFlow


def read_rows(path: Path) -> list[list[str]]:
    assert path.read_bytes().startswith(codecs.BOM_UTF8)
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.reader(file, strict=True))


def test_csv_round_trip(tmp_path: Path) -> None:
    db = tmp_path / "tasks.db"
    target = tmp_path / "Миний даалгавар.csv"
    title = 'Review "A", part 2'
    description = 'Line 1,\r\n"Line 2"\n数学'
    with open_database(db) as conn:
        flow = StudyFlow(conn)
        course = flow.add_course("Хэл, 文")
        completed = flow.add_task(
            course.id,
            title,
            date(2028, 2, 29),
            description,
            TaskType.EXAM,
            Priority.HIGH,
        )
        flow.set_completed(completed, True)
        flow.add_task(course.id, "Read", date(2028, 2, 28))
    assert "Exported 2 tasks" in invoke(db, "export", "csv", str(target))
    assert read_rows(target) == [
        [
            "id",
            "course",
            "title",
            "description",
            "due_date",
            "type",
            "priority",
            "status",
        ],
        ["2", course.name, "Read", "", "2028-02-28", "assignment", "medium", "open"],
        [
            "1",
            course.name,
            title,
            description,
            "2028-02-29",
            "exam",
            "high",
            "completed",
        ],
    ]


def test_spreadsheet_protection_preserves_source(tmp_path: Path) -> None:
    db = tmp_path / "formulas.db"
    target = tmp_path / "report.csv"
    descriptions = [
        "=1+1",
        "+1",
        "-2",
        "@name",
        "  =2",
        "\ttext",
        "\rtext",
        "\ntext",
        " \t+1",
        "\ufeff=1",
        "＝1",
        "＋1",
        "－2",
        "＠name",
    ]
    with open_database(db) as conn:
        flow = StudyFlow(conn)
        course = flow.add_course("=Course")
        for text in descriptions:
            flow.add_task(course.id, "+Title", date(2029, 1, 1), text)
    invoke(db, "export", "csv", str(target))
    rows = read_rows(target)[1:]
    assert [row[1:4] for row in rows] == [
        ["'=Course", "'+Title", "'" + text] for text in descriptions
    ]
    with open_database(db) as conn:
        assert [
            task.description for task in StudyFlow(conn).list_tasks()
        ] == descriptions


def test_existing_file_requires_full_force_flag(tmp_path: Path) -> None:
    db = tmp_path / "empty.db"
    target = tmp_path / "output.csv"
    target.write_bytes(b"keep this")
    args = ("export", "csv", str(target))
    assert "--force" in invoke(db, *args, code=1)
    assert "--fo" in invoke(db, *args, "--fo", code=2)
    assert target.read_bytes() == b"keep this"
    assert "Exported 0 tasks" in invoke(db, *args, "--force")
    assert len(read_rows(target)) == 1


def test_invalid_destination_and_database_protection(tmp_path: Path) -> None:
    db = tmp_path / "data.db"
    invoke(db, "course", "add", "Physics")
    for path in (tmp_path, tmp_path / "missing" / "out.csv", db):
        assert "Cannot export CSV" in invoke(
            db, "export", "csv", str(path), "--force", code=1
        )
    assert "Physics" in invoke(db, "course", "list")
