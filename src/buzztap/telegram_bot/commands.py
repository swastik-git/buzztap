"""Answers to the bot's commands, as Telegram HTML."""

import html
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from buzztap.collector.report import format_feed_report
from buzztap.common.clock import Clock, from_iso, utc_now
from buzztap.digest.formatting import story_list
from buzztap.telegram_bot.ports import BotStore, FeedReports, Reloader, TopStories

TOP_LIMIT = 5
STATS_DAYS = 7
FEEDS_DAYS = 14
MAX_REPLY_CHARS = 3800

HELP_TEXT = "\n".join(
    [
        "<b>BuzzTap commands</b>",
        "/top - the 5 best stories right now",
        "/status - what the app is doing",
        f"/stats - last {STATS_DAYS} days, with your 👍 share",
        f"/feeds - counts per feed, last {FEEDS_DAYS} days",
        "/reload - re-read sources.yaml",
        "/pause and /resume - stop or restart digests",
        "/quiet on|off - keep or ignore quiet hours",
        "/help - this list",
    ]
)


@dataclass(frozen=True)
class CommandDeps:
    """What the commands read and change."""

    store: BotStore
    feeds: FeedReports
    top: TopStories
    sources: Reloader
    local_time: Callable[[datetime], datetime]
    quiet_hours: str


class Commands:
    """One method per command."""

    def __init__(self, deps: CommandDeps, clock: Clock = utc_now) -> None:
        """Every collaborator is injected."""
        self._deps = deps
        self._clock = clock
        self._handlers: dict[str, Callable[[Sequence[str]], str]] = {
            "top": self._top,
            "status": self._status,
            "stats": self._stats,
            "feeds": self._feeds,
            "reload": self._reload,
            "pause": self._pause,
            "resume": self._resume,
            "quiet": self._quiet,
            "help": self._help,
            "start": self._help,
        }

    @property
    def names(self) -> tuple[str, ...]:
        """Every command the bot answers."""
        return tuple(self._handlers)

    def handle(self, name: str, args: Sequence[str] = ()) -> str:
        """Run a command and return the reply; unknown names get the help text."""
        return self._handlers.get(name, self._help)(args)

    def _help(self, args: Sequence[str]) -> str:
        return HELP_TEXT

    def _top(self, args: Sequence[str]) -> str:
        picks = self._deps.top.top(TOP_LIMIT)
        if not picks:
            return "No evaluated story meets the bar right now."
        return f"<b>Top {len(picks)} now</b>\n\n{story_list(picks)}"

    def _status(self, args: Sequence[str]) -> str:
        store = self._deps.store
        controls = store.controls()
        last = store.last_digest_at()
        when = f"{self._deps.local_time(from_iso(last)):%d %b %H:%M}" if last else "never"
        quiet = f"on ({self._deps.quiet_hours})" if controls.respect_quiet_hours else "off"
        counts = store.status_counts()
        stories = ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "none"
        requests = store.llm_requests(self._clock().strftime("%Y-%m-%d"))
        return "\n".join(
            [
                "<b>BuzzTap status</b>",
                f"Digests: {'paused' if controls.paused else 'active'}",
                f"Quiet hours: {quiet}",
                f"Last digest: {when}",
                f"Stories: {html.escape(stories)}",
                f"AI requests today (UTC): {requests}",
            ]
        )

    def _stats(self, args: Sequence[str]) -> str:
        stats = self._deps.store.stats(self._clock() - timedelta(days=STATS_DAYS))
        share = "no votes yet" if stats.liked_pct is None else f"{stats.liked_pct}% 👍"
        return "\n".join(
            [
                f"<b>Last {STATS_DAYS} days</b>",
                f"Collected: {stats.collected}",
                f"Evaluated: {stats.evaluated}",
                f"Digests: {stats.digests} with {stats.shortlisted} stories",
                f"Rejected: {stats.rejected}",
                f"Votes: 👍 {stats.liked}  👎 {stats.disliked} ({share})",
                "Drafting starts once at least 50% of picks are 👍.",
            ]
        )

    def _feeds(self, args: Sequence[str]) -> str:
        since = (self._clock() - timedelta(days=FEEDS_DAYS - 1)).strftime("%Y-%m-%d")
        table = format_feed_report(self._deps.feeds.report(since), FEEDS_DAYS)
        return f"<pre>{html.escape(table[:MAX_REPLY_CHARS])}</pre>"

    def _reload(self, args: Sequence[str]) -> str:
        ok, message = self._deps.sources.reload()
        icon = "✅" if ok else "❌ Kept the previous file."
        return f"{icon} {html.escape(message[:MAX_REPLY_CHARS])}"

    def _pause(self, args: Sequence[str]) -> str:
        self._deps.store.set_paused(True)
        return "Digests paused. Collection and evaluation continue. /resume to restart."

    def _resume(self, args: Sequence[str]) -> str:
        self._deps.store.set_paused(False)
        return "Digests resumed."

    def _quiet(self, args: Sequence[str]) -> str:
        choice = args[0].lower() if args else ""
        if choice not in ("on", "off"):
            return "Use /quiet on or /quiet off."
        self._deps.store.set_respect_quiet_hours(choice == "on")
        if choice == "on":
            return f"Quiet hours on: no digests {self._deps.quiet_hours}."
        return "Quiet hours off: digests may arrive at night."
