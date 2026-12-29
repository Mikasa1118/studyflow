# StudyFlow

StudyFlow is an open-source Python CLI project for students. Its goal is to
help students decide what to study next, plan the week across courses, and
see how much work they have completed. It is an independent university course
project by Mikasa1118.

## Features

StudyFlow manages courses and tasks locally. You can set deadlines and
priorities, edit tasks, mark them complete, reopen them, and delete them.
Rich tables show course IDs and tasks in due date order. Task lists can be
filtered by course, completion status, or both. Review upcoming and overdue
work, plan seven days at a time, compare progress across courses, and export
all your tasks to CSV.

## Run from a checkout

Install Python 3.13 or newer and uv, then run these commands from the
repository root.

```sh
uv sync --locked --group dev
uv run studyflow --help
```

## Build and install StudyFlow

From the repository root, use uv 0.14.0 to match CI.

```sh
uv build
```

Version 0.1.0 produces two files under `dist/`.

| File | Purpose |
| --- | --- |
| `studyflow-0.1.0-py3-none-any.whl` | Python wheel for direct installation on Windows or Linux |
| `studyflow-0.1.0.tar.gz` | Source distribution for building and installing from source |

To install the CLI independently of the checkout, activate a fresh Python
3.13 or newer virtual environment with pip. Install **one** distribution.
For the wheel, run the following from the repository root.

```sh
python -m pip install ./dist/studyflow-0.1.0-py3-none-any.whl
```

To build from the source distribution instead, use this command.

```sh
python -m pip install ./dist/studyflow-0.1.0.tar.gz
```

Pip resolves runtime dependencies, including Rich. A source installation
also needs the `uv_build` backend. If you downloaded the CI artifact, extract
the ZIP and adjust the package path to the extracted file.

With the environment active, run the installed command from any directory.
For example, use a new database in the current directory.

```sh
studyflow --help
studyflow --db sample.db course add "Biology"
studyflow --db sample.db task add "Read chapter 3" --course 1 --due 2027-03-12 --type study
studyflow --db sample.db task list
```

### Try a separate database

The longer example below runs from the checkout. If you installed the package,
replace `uv run studyflow` with `studyflow` throughout.
Start with an unused database filename so the first course and task each get
ID 1. The example uses `demo.db` and writes `tasks.csv` in the current directory.
Choose fresh names throughout if either file already exists.

```sh
uv run studyflow --db demo.db course add "Calculus"
uv run studyflow --db demo.db course list
uv run studyflow --db demo.db course rename 1 "Calculus I"
uv run studyflow --db demo.db task add "Problem set" --course 1 --due 2027-03-12 --priority high
uv run studyflow --db demo.db task edit 1 --description "Exercises 1-5"
uv run studyflow --db demo.db task complete 1
uv run studyflow --db demo.db task list --course 1 --status completed
uv run studyflow --db demo.db task reopen 1
uv run studyflow --db demo.db task add "Review notes" --course 1 --due 2027-03-09 --type study
uv run studyflow --db demo.db task add "Quiz" --course 1 --due 2027-03-10 --type exam
uv run studyflow --db demo.db task complete 3
uv run studyflow --db demo.db task list --status open
uv run studyflow --db demo.db task upcoming --days 7 --as-of 2027-03-10
uv run studyflow --db demo.db task overdue --as-of 2027-03-10
uv run studyflow --db demo.db report week --start 2027-03-10
uv run studyflow --db demo.db report stats --as-of 2027-03-10
uv run studyflow --db demo.db export csv tasks.csv
```

The March 10–16 plan shows **Problem set** on March 12 and **Review notes**
in the separate overdue section. The completed quiz appears in the CSV and
counts toward progress. Expect 3 tasks, 1 completed, 2 incomplete, 1 overdue,
and 33.3% completion. To remove the example quiz, run
`uv run studyflow --db demo.db task delete 3` and confirm at the prompt.

## Command reference

Run `studyflow [--db PATH]` followed by one command below. From the checkout,
prefix the command with `uv run`. Brackets indicate optional arguments.
Use `--help` after any command for its options.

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
task upcoming [--days N] [--as-of YYYY-MM-DD]
task overdue [--as-of YYYY-MM-DD]

report week [--start YYYY-MM-DD]
report stats [--as-of YYYY-MM-DD]
export csv PATH [--force]
```

### Courses and tasks

- Course names and task titles cannot be blank. Course names are unique
  after trimming surrounding whitespace and ignoring case.
- New tasks start open and require an existing course and a valid calendar
  date. Types are `assignment` (default), `exam`, and `study`. Priorities are
  `low`, `medium` (default), and `high`.
- `task list` includes all statuses by default and sorts by due date, then
  ID. A description appears below the task title.
- Edits require at least one field. Omitted fields stay unchanged. Use
  `--description=""` to clear the description.
- Deletion prompts for `y` or `yes` unless you pass `--yes`. Press Enter to cancel.
  StudyFlow releases the database while you decide. If the task changes
  before confirmation, review it and repeat the command.
- Exit codes are 0 for success or declined deletion, 1 for a business rule,
  database, or export error, 2 for invalid command arguments, and 130 for
  interruption.

### Deadlines and weekly planning

Dates use `YYYY-MM-DD`. The reference date defaults to your computer's local
date. Use `--as-of` for deadline views and statistics, or `--start` for a week.

- `task upcoming` shows open tasks over a positive number of calendar days
  (default 7). The first day counts. Use `--days 1` for just that date.
- `task overdue` shows open tasks due strictly before the reference date.
- `report week` groups open tasks by due date for seven consecutive days,
  starting on the requested date. Every day has a count, including empty
  days. Earlier open tasks appear separately. The plan leaves deadlines and
  task status unchanged.

These views sort by earliest deadline, then priority from high to low, then
ascending task ID. Completed tasks are excluded. The date range must end
on or before `9999-12-31`.

### Progress

`report stats` shows overall totals and one row per course. Overdue tasks
are a subset of incomplete tasks. Completion equals completed tasks divided
by total tasks, displayed as a percentage to one decimal place. The overall
percentage uses all tasks across courses. An empty database or course shows
zero counts and 0.0% completion.

### CSV export

`export csv PATH` writes every task in `task list` order. The destination
directory must exist. An existing file requires explicit replacement with
`uv run studyflow --db demo.db export csv tasks.csv --force`. StudyFlow writes
a replacement in the same directory before swapping it into place. If the
write fails, the previous export remains intact. Close the file in Excel if
Windows reports that the destination is locked.

Even with `--force`, StudyFlow rejects the active database, its SQLite
journal, WAL and shared-memory paths, and files with a standard SQLite
database header. Check the destination carefully. Other existing files can
still be replaced.

The file uses comma separators, quoted fields and UTF-8 with a byte order
mark for Excel. Commas, double quotes, Unicode and multiline descriptions
are preserved. An empty export still includes the header.

```text
id,course,title,description,due_date,type,priority,status
```

`course` holds the display name. Status is `open` or `completed`.

To reduce [spreadsheet formula injection](https://owasp.org/www-community/attacks/CSV_Injection),
StudyFlow prefixes a single apostrophe to course names, titles and descriptions
that begin with `=`, `+`, `-`, `@`, their full-width equivalents, a tab, a carriage
return or a line feed. The check also looks past leading spaces and byte order
marks. This changes only the exported field. A CSV reader may display the
apostrophe. Spreadsheet programs can remove escapes when saving a file again,
so import untrusted text columns as text.

## Storage

By default, StudyFlow creates `~/.studyflow/studyflow.db` in your home
directory. Put `--db PATH` before `course`, `task`, `report`, or `export` to
select a different SQLite file. Use the same path on each invocation to
access the same data.

The `courses` table stores numeric IDs, display names, and unique case-folded
names. The `tasks` table links each task to a course by foreign key and stores
the title, description, ISO due date, type, priority, and completion flag.
Renaming a course keeps its task links intact. Database changes run in
transactions with foreign keys enabled. StudyFlow uses the existing Stage 2
schema and requires no migration. Reporting and export use the current data
without updating tasks.

## Known limitations

- The database stores current completion flags without a history of changes.
  `--as-of` changes the deadline comparison. It cannot reconstruct which tasks
  were complete on a past date.
- Plans use due dates only. They do not allocate study hours or reschedule work.
- Reports and exports load the selected tasks into memory and are intended for
  personal study collections. CSV export is one-way and omits empty courses.
- SQLite permits one writer at a time. If another process holds a write lock,
  retry after it finishes. Invalid dates in manually edited databases must
  be corrected in the database or restored from a backup.
- Replacing a CSV requires access to the original file and write permission
  in its directory. It creates a new file, so existing hard links and custom
  file permissions may not carry over.

## Continuous integration

The [CI workflow](.github/workflows/ci.yml) runs on pushes to any branch
and on pull requests targeting `main`. It uses read-only repository contents
access, Python 3.13 and uv 0.14.0.

1. The `test` matrix runs on `ubuntu-latest` and `windows-latest`. Each runner
   installs the project and development dependencies from `uv.lock`, runs
   pytest with statement and branch coverage, and checks Ruff lint and format.
2. After both runners succeed, `package-build` runs `uv build` on Ubuntu.
   It requires one nonempty wheel and one nonempty source archive before
   uploading both as the `studyflow-distributions` artifact.

To check a run, open **Actions → CI** on GitHub and select the relevant
commit. The test logs include coverage results. After a successful upload,
download **studyflow-distributions** under **Artifacts** on the run summary.
The workflow has no publishing step. Packages stay in the workflow artifact.

## Development

Run `uv sync --locked` once from the repository root to populate the environment
and cache. The checks below work offline after setup. Use the same commands
in PowerShell or a Linux shell with Python 3.13 or newer and Git available.

```sh
uv lock --check --offline
uv run --locked --offline ruff check .
uv run --locked --offline ruff format --check .
uv run --locked --offline pytest --cov=studyflow --cov-branch --cov-report=term-missing -q
git diff --check
```

Ruff targets Python 3.13 with an 88-character line length. The selected
lint rules are `E4`, `E7`, `E9`, `F`, `I`, `B` and `UP`.

### Optional pre-commit checks

Validate the configuration and run the checks against tracked Python files
without installing a Git hook.

```sh
uv run --locked --offline pre-commit validate-config
uv run --locked --offline pre-commit run --all-files
```

To enable the checks on staged Python files in your local clone, run this
once. Git needs `uv` on its PATH when you commit.

```sh
uv run --locked --offline pre-commit install
```

Both checks use the Ruff version in `uv.lock` and report issues without
editing files. Run pytest separately.

### Project structure

Tests use temporary databases and export files. In `src/studyflow/`,
`models.py` defines data and validation, `database.py` handles SQLite, and
`services.py` manages tasks, courses and deadline selection. `reports.py`
builds weekly plans, statistics and CSV files. `cli.py` handles arguments and
Rich output through the `studyflow:main` entry point in `__init__.py`.

## License

StudyFlow is licensed under the [MIT License](LICENSE).
