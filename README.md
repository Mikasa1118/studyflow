# StudyFlow

StudyFlow is an open-source Python CLI project for students. Its goal is to
help students decide what to study next, plan the week across courses, and
see how much work they have completed. It is an independent university course
project by Mikasa1118.

## Stage 2

StudyFlow manages courses and tasks locally. You can set deadlines and
priorities, edit tasks, mark them complete, reopen them, and delete them.
Rich tables show course IDs and tasks in due date order. Task lists can be
filtered by course, completion status, or both.

## Quick start

Install Python 3.13 or newer and uv, then run these commands from the
repository root.

```sh
uv sync --locked
uv run studyflow --help
```

### Try a separate database

Start with a new file named `demo.db` so the first course and task each get
ID 1. If that file already exists, use a fresh filename throughout the example.

```sh
uv run studyflow --db demo.db course add "Calculus"
uv run studyflow --db demo.db course list
uv run studyflow --db demo.db course rename 1 "Calculus I"
uv run studyflow --db demo.db task add "Problem set" --course 1 --due 2027-03-12 --priority high
uv run studyflow --db demo.db task edit 1 --description "Exercises 1-5"
uv run studyflow --db demo.db task complete 1
uv run studyflow --db demo.db task list --course 1 --status completed
uv run studyflow --db demo.db task reopen 1
uv run studyflow --db demo.db task list --status open
uv run studyflow --db demo.db task delete 1 --yes
```

The first task listing shows the completed problem set under Calculus I.
The second shows it open again. The last command deletes the example task.

## Command reference

Run `uv run studyflow [--db PATH]` followed by one command below. Brackets
indicate optional arguments. Use `--help` after any command for its options.

```text
course add NAME
course list
course rename COURSE_ID NAME

task add TITLE --course ID --due YYYY-MM-DD [--description TEXT] [--type TYPE] [--priority LEVEL]
task list [--course ID] [--status all|open|completed]
task edit TASK_ID [--title TITLE] [--course ID] [--due YYYY-MM-DD] [--description TEXT] [--type TYPE] [--priority LEVEL]
task complete TASK_ID
task reopen TASK_ID
task delete TASK_ID [--yes]
```

- Course names and task titles cannot be blank. Course names are unique
  after trimming surrounding whitespace and ignoring case.
- New tasks start open and require an existing course and a valid calendar
  date. Types are `assignment` (default), `exam`, and `study`. Priorities are
  `low`, `medium` (default), and `high`.
- Lists include all statuses by default. Tasks with the same due date are
  ordered by ID. A description appears below the task title.
- Edits require at least one field. Omitted fields stay unchanged. Use
  `--description=""` to clear the description.
- Deletion prompts for `y` or `yes` unless you pass `--yes`. Press Enter to cancel.
- Exit codes are 0 for success or declined deletion, 1 for a business rule
  or database error, 2 for invalid command arguments, and 130 for interruption.

## Storage

By default, StudyFlow creates `~/.studyflow/studyflow.db` in your home
directory. Put `--db PATH` before `course` or `task` to select a different
SQLite file. Use the same path on each invocation to access the same data.

The `courses` table stores numeric IDs, display names, and unique case-folded
names. The `tasks` table links each task to a course by foreign key and stores
the title, description, ISO due date, type, priority, and completion flag.
Renaming a course keeps its task links intact. Each command runs in a
transaction with foreign keys enabled.

## Development

```sh
uv run ruff format --check .
uv run ruff check .
uv run pytest --cov=studyflow --cov-report=term-missing
```

Tests use temporary databases. See [AGENTS.md](AGENTS.md) for module
responsibilities and development conventions.

## Planned for the next stage

- Dedicated upcoming and overdue task views.
- Weekly study plans and reports.
- Progress statistics.
- CSV export.

## License

StudyFlow is licensed under the [MIT License](LICENSE).
