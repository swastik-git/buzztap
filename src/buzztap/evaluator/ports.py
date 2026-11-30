"""Interfaces the evaluator depends on."""

from collections.abc import Sequence
from typing import Protocol

from buzztap.domain.evaluation import Candidate, Evaluation
from buzztap.llm.models import LLMResult, Task


class EvaluationStore(Protocol):
    """Reads stories to judge and saves verdicts."""

    def pending(self, limit: int) -> list[Candidate]:
        """New stories, best rule score first."""
        ...

    def save(self, evaluations: Sequence[Evaluation]) -> None:
        """Store verdicts and statuses."""
        ...


class JsonModel(Protocol):
    """A model that answers with a JSON object."""

    async def complete_json(
        self, task: Task, system: str, user: str, *, max_tokens: int = ...
    ) -> LLMResult:
        """Return the reply or raise `LLMError`."""
        ...
