"""Plain-text tables of collector results, for the command line and the bot."""

from buzztap.collector.results import RunReport
from buzztap.domain.news import FeedStats

_HEADERS = ("feed", "fetched", "new", "blocked", "errors", "last")


def format_run(report: RunReport) -> str:
    """Summarise one collector run."""
    if not report.due:
        return "Nothing was due. Use --force to fetch every feed now."
    totals = (
        f"{report.due} feed(s) fetched, {report.failed} failed; {report.fetched} items, "
        f"{report.new} new, {report.blocked} blocked"
    )
    return f"{_table(list(report.feeds))}\n\n{totals}"


def format_feed_report(rows: list[FeedStats], days: int) -> str:
    """Show counts per feed."""
    if not rows:
        return f"No feed has been collected in the last {days} day(s)."
    return f"Last {days} day(s):\n{_table(rows)}"


def _table(rows: list[FeedStats]) -> str:
    cells = [_HEADERS] + [
        (
            r.query_id,
            str(r.fetched),
            str(r.new_after_dedupe),
            str(r.blocked),
            str(r.errors),
            r.last_http,
        )
        for r in rows
    ]
    widths = [max(len(row[i]) for row in cells) for i in range(len(_HEADERS))]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in cells
    )
