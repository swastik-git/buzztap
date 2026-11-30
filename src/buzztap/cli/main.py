"""Entry point: parse arguments, load settings, run the command."""

import argparse
import asyncio
import io
import sys
from collections.abc import Callable

from pydantic import ValidationError

from buzztap.cli import commands
from buzztap.cli.parser import build_parser
from buzztap.common.logging import configure_logging
from buzztap.config import Settings, load_settings
from buzztap.doctor.deps import Options
from buzztap.doctor.runner import run_doctor


def main(argv: list[str] | None = None) -> int:
    """Run one command.

    Args:
        argv: Arguments without the program name; defaults to `sys.argv`.

    Returns:
        Process exit code.
    """
    _use_utf8_output()
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings()
    except ValidationError as exc:
        _print_settings_errors(exc)
        return commands.EXIT_CONFIG_ERROR
    return _dispatch(args, settings)


def _dispatch(args: argparse.Namespace, settings: Settings) -> int:
    handlers: dict[str, Callable[[], int]] = {
        "validate-sources": lambda: commands.validate_sources(settings, args.path),
        "run": lambda: commands.run(settings),
        "collect": lambda: commands.collect(settings, force=args.force),
        "feeds-report": lambda: commands.feeds_report(settings, args.days),
        "evaluate": lambda: commands.evaluate(settings),
        "digest": lambda: commands.digest(settings, force=args.force),
        "doctor": lambda: _doctor(args, settings),
        "backup": lambda: commands.backup(settings),
    }
    return handlers[args.command]()


def _doctor(args: argparse.Namespace, settings: Settings) -> int:
    configure_logging("ERROR", settings.secret_values())
    options = Options(args.skip, args.llm_ping, args.send_test, args.ftp_write)
    return asyncio.run(run_doctor(settings, options))


def _use_utf8_output() -> None:
    # Windows consoles default to a codepage that cannot print the status icons.
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _print_settings_errors(exc: ValidationError) -> None:
    # Field names and reasons only: rejected values may be secrets.
    print("Invalid settings (.env or environment):", file=sys.stderr)
    for error in exc.errors():
        field = ".".join(str(part) for part in error["loc"])
        print(f"  - {field}: {error['msg']}", file=sys.stderr)
