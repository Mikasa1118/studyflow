# StudyFlow development guide

StudyFlow is an independent university course project. Implement features only
when requested. Keep the CLI, examples, and documented limitations in sync.
Preserve compatibility with existing SQLite databases and command names.

## Architecture

Keep application code in `src/studyflow/`.

| Module | Responsibility |
| --- | --- |
| `models.py` | Define courses, tasks, priorities, and completion states. |
| `database.py` | Manage SQLite connections, schema, transactions, and queries. |
| `services.py` | Validate course and task changes, enforce task transitions, and select upcoming and overdue work. |
| `reports.py` | Generate weekly plans, calculate progress statistics, and export tasks to CSV. |
| `cli.py` | Parse commands, call services and reporting functions, and display results and errors with Rich. |

Keep the existing `studyflow:main` entry point in `__init__.py` thin and
delegate to the CLI. Keep SQL in the database module and terminal I/O in
the CLI. Pass model data into reporting functions so reports can be tested
without a database or terminal.

## Coding conventions

- Support Python 3.13 and follow PEP 8. Ruff targets `py313` with line length 88 and lint
  groups `E4`, `E7`, `E9`, `F`, `I`, `B` and `UP` in `pyproject.toml`.
- Use type hints for function parameters and return values. Use `snake_case`
  for functions and variables and `PascalCase` for classes.
- Use parameterized SQLite queries and the standard library's `csv` module.
- Pass the reference date into deadline and weekly planning logic so tests
  can exercise date boundaries reliably.

## Testing requirements

- Add pytest tests under `tests/` for each new behavior and a regression test
  for each bug fix. Name test files `test_*.py`.
- Cover valid and invalid task transitions, tasks due today, overdue tasks,
  week boundaries, extreme dates, and empty progress reports.
- Use an in-memory SQLite database or pytest's `tmp_path` for persistence
  tests. Keep test databases and CSV exports separate from user data.
- Check CLI output and exit codes for successful commands and invalid input.
  Verify Unicode, CSV quoting, formula protection and overwrite safeguards.
  Check rollback, connection closure, and write failures using temporary files.
- Review missing statements and branches. Do not suppress lint rules or
  exclude code from coverage to improve the numbers.

## Development workflow

Run `uv sync --locked` from the repository root to prepare the environment.
The offline commands require cached dependencies. For dependency changes,
use `uv add` or `uv add --dev` and review `pyproject.toml` and `uv.lock` together.

```sh
uv lock --check --offline
uv run --locked --offline ruff check .
uv run --locked --offline ruff format --check .
uv run --locked --offline pytest --cov=studyflow --cov-branch --cov-report=term-missing -q
git diff --check
```

Review `git status --short`, the diff, and any new files. Keep local data,
secrets, and generated reports out of version control.

## Pre-commit

The two local checks use the uv-locked Ruff executable to check Python files
without editing them. Run both manually with no hook installation.

```sh
uv run --locked --offline pre-commit validate-config
uv run --locked --offline pre-commit run --all-files
```

Developers who want automatic checks at commit time can install the hook
in their own clone with `uv run --locked --offline pre-commit install`.
Keep `uv` available on Git's PATH. The hook checks staged Python files only.
Run pytest separately.

## Known limitations

- Reports use current completion flags. There is no historical completion log.
- SQLite permits one writer at a time. Release the read transaction before
  waiting for deletion confirmation and check the task again before deletion.
- Exports load tasks into memory. Forced replacement needs directory write
  access and can fail if another program locks the destination on Windows.
  Preserve the active database, its working files, and existing SQLite backups.
