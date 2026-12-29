# StudyFlow development guide

StudyFlow is an independent university course project. The repository currently
contains a package scaffold. Implement features only when they are requested,
and keep the README's current status and planned features accurate.

## Planned architecture

Keep application code in `src/studyflow/`. The following modules are planned.

| Module | Responsibility |
| --- | --- |
| `models.py` | Define courses, tasks, priorities, and completion states. |
| `database.py` | Manage SQLite connections, schema, transactions, and queries. |
| `services.py` | Validate course and task changes, enforce task transitions, and select upcoming and overdue work. |
| `reporting.py` | Generate weekly plans, calculate progress statistics, and export tasks to CSV. |
| `cli.py` | Parse commands, call services and reporting functions, and display results and errors with Rich. |

Keep the existing `studyflow:main` entry point in `__init__.py` thin. Once the
CLI exists, delegate to it. Keep SQL in the database module and terminal I/O in
the CLI. Pass model data into reporting functions so reports can be tested
without a database or terminal.

## Coding conventions

- Support Python 3.13. Follow PEP 8 and use Ruff for formatting and linting.
- Use type hints for function parameters and return values. Use `snake_case`
  for functions and variables and `PascalCase` for classes.
- Use parameterized SQLite queries and the standard library's `csv` module.
- Pass the reference date into deadline and weekly planning logic so tests
  can exercise date boundaries reliably.

## Testing requirements

- Add pytest tests under `tests/` for each new behavior and a regression test
  for each bug fix. Name test files `test_*.py`.
- Cover valid and invalid task transitions, tasks due today, overdue tasks,
  week boundaries, and empty progress reports as those features are added.
- Use an in-memory SQLite database or pytest's `tmp_path` for persistence
  tests. Keep test databases and CSV exports separate from user data.
- Check CLI output and exit codes for successful commands and invalid input.
  Verify CSV quoting with task titles containing commas and quotes.

## Development workflow

1. Run `uv sync --locked` from the repository root to install the locked dependencies.
2. Keep changes focused. Use `uv add` or `uv add --dev` for dependency changes
   and review the resulting `pyproject.toml` and `uv.lock` together.
3. For Python changes, run `uv run ruff format --check .` and `uv run ruff check .`.
4. Once tests exist, run `uv run pytest --cov=studyflow --cov-report=term-missing`
   and review uncovered behavior.
5. Review `git status --short`, the diff, and any new files. Keep local data,
   secrets, and generated files out of version control.
