# StudyFlow

StudyFlow is an open-source Python CLI project for students. Its goal is to
help students decide what to study next, plan the week across courses, and
see how much work they have completed. It is an independent university course
project by Mikasa1118.

## Current status

Version 0.1.0 contains the Python package scaffold, project configuration,
and documentation. The `studyflow` command only prints a greeting. No study
features are implemented yet.

## Planned features

- Manage courses and organize study tasks by course.
- Add, edit, complete, reopen, and delete tasks.
- Set deadlines and priorities, then view upcoming and overdue tasks.
- Generate weekly study plans and progress statistics.
- Store course and task data locally in SQLite.
- Export tasks to CSV.
- Display tasks and reports in the terminal using Rich.

## Development setup

The project requires Python 3.13 or newer and uses uv to manage dependencies.
From the repository root, run the following commands to set up the environment
and check the placeholder entry point.

```sh
uv sync --locked
uv run studyflow
```

See [AGENTS.md](AGENTS.md) for the planned module structure, coding conventions,
and testing workflow.

## License

StudyFlow is licensed under the [MIT License](LICENSE).
