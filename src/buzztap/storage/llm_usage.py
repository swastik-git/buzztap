"""Daily LLM request and token counts."""

from buzztap.llm.models import UsageTotals
from buzztap.storage.database import Database


class SqliteUsageStore:
    """`llm_usage` table; implements the LLM `UsageStore` interface."""

    def __init__(self, database: Database) -> None:
        """Use an already migrated database."""
        self._db = database

    def record(self, day: str, provider: str, model: str, tokens_in: int, tokens_out: int) -> None:
        """Add one request to a model's totals for a UTC day."""
        self._db.conn.execute(
            "INSERT INTO llm_usage(day, provider, model, requests, tokens_in, tokens_out) "
            "VALUES (?, ?, ?, 1, ?, ?) ON CONFLICT(day, provider, model) DO UPDATE SET "
            "requests = requests + 1, tokens_in = tokens_in + excluded.tokens_in, "
            "tokens_out = tokens_out + excluded.tokens_out",
            (day, provider, model, tokens_in, tokens_out),
        )

    def totals(self, day: str, provider: str, model: str | None = None) -> UsageTotals:
        """Sum a day's usage for a provider, or for one of its models."""
        row = self._db.conn.execute(
            "SELECT COALESCE(SUM(requests), 0), COALESCE(SUM(tokens_in + tokens_out), 0) "
            "FROM llm_usage WHERE day = ?1 AND provider = ?2 AND (?3 IS NULL OR model = ?3)",
            (day, provider, model),
        ).fetchone()
        return UsageTotals(requests=int(row[0]), tokens=int(row[1]))
