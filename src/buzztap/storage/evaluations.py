"""Stories awaiting the AI and its verdicts; implements `EvaluationStore`."""

import json
from collections.abc import Sequence

from buzztap.common.clock import Clock, to_iso, utc_now
from buzztap.domain.evaluation import Candidate, Evaluation
from buzztap.domain.news import NewsStatus
from buzztap.storage.database import Database


class SqliteEvaluationStore:
    """Reads and updates the `news` table for the evaluator."""

    def __init__(self, database: Database, clock: Clock = utc_now) -> None:
        """Use an already migrated database."""
        self._db = database
        self._clock = clock

    def pending(self, limit: int) -> list[Candidate]:
        """Return `NEW` stories, best rule score, momentum and credibility first."""
        rows = self._db.conn.execute(
            "SELECT id, title, source_domain, query_id, edition, india_angle, momentum, "
            "novelty, credibility, monetisation FROM news WHERE status = ? "
            "ORDER BY rule_score DESC, momentum DESC, credibility DESC, id LIMIT ?",
            (NewsStatus.NEW, limit),
        )
        return [
            Candidate(
                id=row["id"],
                title=row["title"],
                publisher=row["source_domain"] or "",
                query_id=row["query_id"] or "",
                edition=row["edition"] or "",
                india_angle=bool(row["india_angle"]),
                momentum=row["momentum"] or 0,
                novelty=row["novelty"] or 0,
                credibility=row["credibility"] or 0,
                monetisation=row["monetisation"] or 0,
            )
            for row in rows
        ]

    def save(self, evaluations: Sequence[Evaluation]) -> None:
        """Store verdicts in one transaction.

        A story that expired while the AI was thinking keeps its status.
        """
        now = to_iso(self._clock())
        self._db.conn.execute("BEGIN")
        try:
            for e in evaluations:
                self._db.conn.execute(
                    "UPDATE news SET status = ?, status_changed_at = ?, usefulness = ?, "
                    "content_potential = ?, ai_score = ?, final_score = ?, platform = ?, "
                    "category = ?, hook_reason = ?, risk_flags = ?, "
                    "language = COALESCE(NULLIF(?, ''), language), is_major_update = ? "
                    "WHERE id = ? AND status = ?",
                    (
                        e.status,
                        now,
                        e.usefulness,
                        e.content_potential,
                        e.ai_score,
                        e.final_score,
                        e.platform,
                        e.category,
                        e.hook,
                        json.dumps(e.risk_flags),
                        e.language,
                        int(e.is_major_update),
                        e.news_id,
                        NewsStatus.NEW,
                    ),
                )
        except BaseException:
            self._db.conn.execute("ROLLBACK")
            raise
        self._db.conn.execute("COMMIT")
