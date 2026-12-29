"""StudyFlow command-line entry point."""


def main() -> int:
    from .cli import main as run

    return run()
