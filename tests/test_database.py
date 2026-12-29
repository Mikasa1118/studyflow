import sqlite3
from datetime import date
from pathlib import Path

import pytest

from studyflow.database import open_database
from studyflow.services import StudyFlow


def test_foreign_keys_and_transaction_rollback(tmp_path: Path) -> None:
    path = tmp_path / "courses.db"
    with open_database(path) as db:
        flow = StudyFlow(db)
        course = flow.add_course("Biology")
        flow.add_task(course.id, "Lab", date(2027, 3, 1))

    with (
        pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"),
        open_database(path) as db,
    ):
        StudyFlow(db).rename_course(course.id, "Chemistry")
        db.execute("DELETE FROM courses WHERE id = ?", (course.id,))

    with open_database(path) as db:
        assert StudyFlow(db).get_task(1).course == course
