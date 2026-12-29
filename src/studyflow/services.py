"""Course and task operations, independent of terminal I/O."""

import sqlite3
from collections.abc import Iterable
from dataclasses import replace
from datetime import date, timedelta

from . import database
from .models import (
    Course,
    Priority,
    StudyFlowError,
    Task,
    TaskDetails,
    TaskType,
    required_text,
)

_PRIORITY_RANK = {Priority.HIGH: 0, Priority.MEDIUM: 1, Priority.LOW: 2}


def _deadline_order(task: Task) -> tuple[date, int, int]:
    return task.due, _PRIORITY_RANK[task.priority], task.id


def upcoming_tasks(tasks: Iterable[Task], as_of: date, days: int) -> list[Task]:
    """Count the reference date as day one."""
    if not 1 <= days <= (date.max - as_of).days + 1:
        raise StudyFlowError(
            "The date range must include at least one day and end by 9999-12-31."
        )
    end = as_of + timedelta(days=days - 1)
    return sorted(
        (task for task in tasks if not task.completed and as_of <= task.due <= end),
        key=_deadline_order,
    )


def overdue_tasks(tasks: Iterable[Task], as_of: date) -> list[Task]:
    return sorted(
        (task for task in tasks if not task.completed and task.due < as_of),
        key=_deadline_order,
    )


class StudyFlow:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db

    def add_course(self, name: str) -> Course:
        name = required_text(name, "Course name")
        try:
            return database.insert_course(self.db, name)
        except sqlite3.IntegrityError as error:
            raise StudyFlowError(f'Course "{name}" already exists.') from error

    def list_courses(self) -> list[Course]:
        return database.list_courses(self.db)

    def get_course(self, course_id: int) -> Course:
        course = database.get_course(self.db, course_id)
        if course is None:
            raise StudyFlowError(f"Course {course_id} does not exist.")
        return course

    def rename_course(self, course_id: int, name: str) -> None:
        self.get_course(course_id)
        name = required_text(name, "Course name")
        try:
            database.rename_course(self.db, course_id, name)
        except sqlite3.IntegrityError as error:
            raise StudyFlowError(f'Course "{name}" already exists.') from error

    def add_task(
        self,
        course_id: int,
        title: str,
        due: date,
        description: str = "",
        task_type: TaskType = TaskType.ASSIGNMENT,
        priority: Priority = Priority.MEDIUM,
    ) -> int:
        details = TaskDetails(
            course=self.get_course(course_id),
            title=required_text(title, "Task title"),
            description=description,
            due=due,
            task_type=task_type,
            priority=priority,
        )
        return database.insert_task(self.db, details)

    def get_task(self, task_id: int) -> Task:
        task = database.get_task(self.db, task_id)
        if task is None:
            raise StudyFlowError(f"Task {task_id} does not exist.")
        return task

    def list_tasks(
        self, course_id: int | None = None, completed: bool | None = None
    ) -> list[Task]:
        if course_id is not None:
            self.get_course(course_id)
        return database.list_tasks(self.db, course_id, completed)

    def edit_task(
        self,
        task_id: int,
        *,
        course_id: int | None = None,
        title: str | None = None,
        due: date | None = None,
        description: str | None = None,
        task_type: TaskType | None = None,
        priority: Priority | None = None,
    ) -> None:
        task = self.get_task(task_id)
        if all(
            value is None
            for value in (course_id, title, due, description, task_type, priority)
        ):
            raise StudyFlowError("Specify at least one field to edit.")
        updated = replace(
            task,
            course=task.course if course_id is None else self.get_course(course_id),
            title=task.title if title is None else required_text(title, "Task title"),
            description=task.description if description is None else description,
            due=due or task.due,
            task_type=task_type or task.task_type,
            priority=priority or task.priority,
        )
        database.update_task(self.db, updated)

    def set_completed(self, task_id: int, completed: bool) -> None:
        task = self.get_task(task_id)
        if task.completed == completed:
            status = "completed" if completed else "open"
            raise StudyFlowError(f"Task {task_id} is already {status}.")
        database.update_task(self.db, replace(task, completed=completed))

    def delete_task(self, task_id: int, *, expected: Task | None = None) -> None:
        current = self.get_task(task_id)
        if expected is not None and current != expected:
            raise StudyFlowError(f"Task {task_id} changed. Review it before deleting.")
        database.delete_task(self.db, task_id)
