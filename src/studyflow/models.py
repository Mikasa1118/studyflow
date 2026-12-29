"""Domain types and input validation for StudyFlow."""

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class StudyFlowError(ValueError):
    """A problem that can be explained directly to the user."""


class TaskType(StrEnum):
    ASSIGNMENT = "assignment"
    EXAM = "exam"
    STUDY = "study"


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


def required_text(value: str, label: str) -> str:
    value = value.strip()
    if not value:
        raise StudyFlowError(f"{label} cannot be blank.")
    return value


def parse_date(value: str) -> date:
    # fromisoformat alone also accepts compact dates and ISO week dates.
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise StudyFlowError("Enter a valid date in YYYY-MM-DD format.")


def parse_id(value: str) -> int:
    if re.fullmatch(r"[0-9]{1,19}", value) and 0 < int(value) < 2**63:
        return int(value)
    raise StudyFlowError("ID must be a positive integer within SQLite's ID range.")


@dataclass(frozen=True)
class Course:
    id: int
    name: str


@dataclass(frozen=True)
class TaskDetails:
    course: Course
    title: str
    description: str
    due: date
    task_type: TaskType
    priority: Priority


@dataclass(frozen=True)
class Task(TaskDetails):
    id: int
    completed: bool
