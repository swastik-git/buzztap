"""One evaluation run: pick the best new stories, ask the AI once, score and save them."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from buzztap.domain.evaluation import Candidate, Evaluation
from buzztap.domain.news import NewsStatus
from buzztap.evaluator.ports import EvaluationStore, JsonModel
from buzztap.evaluator.prompt import SYSTEM_PROMPT, build_user_prompt
from buzztap.evaluator.verdicts import ItemVerdict, parse_verdicts
from buzztap.llm.errors import LLMError
from buzztap.llm.tokens import estimate_tokens
from buzztap.ops.ports import HeartbeatPusher
from buzztap.scoring.opportunity import ScoreParts, ai_score, opportunity_score
from buzztap.sources.holder import SourcesHolder
from buzztap.sources.models import SourcesConfig

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class EvaluationReport:
    """What one run did."""

    sent: int = 0
    scored: int = 0
    risky: int = 0
    model: str = ""
    error: str = ""

    @property
    def succeeded(self) -> bool:
        """True when nothing failed, including when there was nothing to do."""
        return not self.error


class Evaluator:
    """Judges stories in one batched call, every two hours."""

    def __init__(
        self,
        sources: SourcesHolder,
        store: EvaluationStore,
        model: JsonModel,
        pusher: HeartbeatPusher,
        push_url: str,
        *,
        max_call_tokens: int,
    ) -> None:
        """`push_url` is the Kuma "Evaluator" monitor."""
        self._sources = sources
        self._store = store
        self._model = model
        self._pusher = pusher
        self._push_url = push_url
        self._max_call_tokens = max_call_tokens

    async def run(self) -> EvaluationReport:
        """Evaluate the next batch.

        Returns:
            Counts, or the error. A failed batch stays `NEW` and is retried next run.

        Side effects:
            Calls the AI, updates stories and pushes the Kuma monitor on success.
        """
        report = await self._evaluate()
        log.info(
            "evaluation finished",
            extra={"sent": report.sent, "scored": report.scored, "risky": report.risky},
        )
        if report.succeeded:
            await self._pusher.push(self._push_url)
        return report

    async def _evaluate(self) -> EvaluationReport:
        config = self._sources.current.config
        batch = self._fit(self._store.pending(config.evaluation.batch_size), config)
        if not batch:
            return EvaluationReport()
        try:
            result = await self._model.complete_json(
                "eval",
                SYSTEM_PROMPT,
                _prompt(batch, config),
                max_tokens=config.evaluation.max_output_tokens,
            )
        except LLMError as exc:
            # The LLM client has already alerted the owner.
            return EvaluationReport(sent=len(batch), error=str(exc))
        verdicts = parse_verdicts(
            result.data,
            {c.id for c in batch},
            config.categories,
            _all_flags(config),
        )
        if not verdicts:
            return EvaluationReport(sent=len(batch), model=result.model, error="no usable verdicts")
        evaluations = [_judge(c, verdicts[c.id], config) for c in batch if c.id in verdicts]
        self._store.save(evaluations)
        risky = sum(e.status is NewsStatus.SKIPPED_RISK for e in evaluations)
        return EvaluationReport(len(batch), len(evaluations) - risky, risky, result.model)

    def _fit(self, batch: list[Candidate], config: SourcesConfig) -> list[Candidate]:
        """Drop the lowest-ranked stories until the call fits the token budget."""
        budget = self._max_call_tokens - config.evaluation.max_output_tokens
        while (
            batch
            and estimate_tokens(SYSTEM_PROMPT) + estimate_tokens(_prompt(batch, config)) > budget
        ):
            batch = batch[:-1]
        return batch


def _all_flags(config: SourcesConfig) -> Sequence[str]:
    return [*config.evaluation.risk_skip_flags, *config.evaluation.risk_warn_flags]


def _prompt(batch: Sequence[Candidate], config: SourcesConfig) -> str:
    return build_user_prompt(batch, list(config.categories), _all_flags(config))


def _judge(candidate: Candidate, verdict: ItemVerdict, config: SourcesConfig) -> Evaluation:
    parts = ScoreParts(
        usefulness=verdict.u,
        content_potential=verdict.c,
        momentum=candidate.momentum,
        novelty=candidate.novelty,
        credibility=candidate.credibility,
        monetisation=candidate.monetisation,
        india_angle=candidate.india_angle,
    )
    skipped = set(verdict.r) & set(config.evaluation.risk_skip_flags)
    return Evaluation(
        news_id=candidate.id,
        status=NewsStatus.SKIPPED_RISK if skipped else NewsStatus.SCORED,
        usefulness=verdict.u,
        content_potential=verdict.c,
        ai_score=ai_score(verdict.u, verdict.c, config.score_weights),
        final_score=opportunity_score(parts, config.score_weights),
        platform=verdict.p,
        category=verdict.cat,
        hook=verdict.h,
        risk_flags=verdict.r,
        language=verdict.lang,
        is_major_update=verdict.mu,
    )
