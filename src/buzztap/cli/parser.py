"""Arguments of `python -m buzztap`."""

import argparse

from buzztap.doctor.runner import GROUPS

REPORT_DAYS = 14


def build_parser() -> argparse.ArgumentParser:
    """Define every subcommand."""
    parser = argparse.ArgumentParser(prog="python -m buzztap")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run", help="run the app (scheduler and jobs)")
    _add_doctor(commands.add_parser("doctor", help="check every key and URL"))
    validate = commands.add_parser("validate-sources", help="validate sources.yaml")
    validate.add_argument("path", nargs="?", help="default: SOURCES_FILE")
    collect = commands.add_parser("collect", help="fetch due feeds now")
    collect.add_argument("--once", action="store_true", help="one run, then exit (the default)")
    collect.add_argument("--force", action="store_true", help="ignore refresh intervals")
    report = commands.add_parser("feeds-report", help="counts per feed")
    report.add_argument("--days", type=int, default=REPORT_DAYS, help="days to total")
    evaluate = commands.add_parser("evaluate", help="judge the next batch with the AI now")
    evaluate.add_argument("--once", action="store_true", help="one run, then exit (the default)")
    digest = commands.add_parser("digest", help="send a digest to Telegram now")
    digest.add_argument("--once", action="store_true", help="one run, then exit (the default)")
    digest.add_argument("--force", action="store_true", help="ignore pause and quiet hours")
    commands.add_parser("backup", help="write a dated copy of the database now")
    return parser


def _add_doctor(doctor: argparse.ArgumentParser) -> None:
    doctor.add_argument(
        "--skip",
        type=_skip_list,
        default=frozenset(),
        help=f"comma list of: {', '.join(GROUPS)}",
    )
    doctor.add_argument("--llm-ping", action="store_true", help="one tiny call per model")
    doctor.add_argument("--send-test", action="store_true", help="send an Ops bot test message")
    doctor.add_argument(
        "--ftp-write", action="store_true", help="write and delete a file (needs DRY_RUN=false)"
    )


def _skip_list(value: str) -> frozenset[str]:
    names = frozenset(v.strip().lower() for v in value.split(",") if v.strip())
    unknown = names - set(GROUPS)
    if unknown:
        raise argparse.ArgumentTypeError(
            f"unknown check(s) {sorted(unknown)}; choose from {', '.join(GROUPS)}"
        )
    return names
