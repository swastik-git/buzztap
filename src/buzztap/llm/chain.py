"""The fallback order of models. Model ids come only from settings."""

from collections.abc import Collection

from buzztap.config import Settings
from buzztap.llm.models import ModelRef, Task


def build_chain(settings: Settings, task: Task, available: Collection[str]) -> list[ModelRef]:
    """List the models to try for a task.

    Args:
        settings: Source of model ids.
        task: `eval` or `draft`.
        available: Providers that have an API key.

    Returns:
        Groq task model, Groq fallback, then OpenRouter models, without duplicates.
    """
    first = settings.GROQ_EVAL_MODEL if task == "eval" else settings.GROQ_DRAFT_MODEL
    models = [ModelRef("groq", first), ModelRef("groq", settings.GROQ_FALLBACK_MODEL)]
    models += [ModelRef("openrouter", model) for model in settings.or_models]
    return list(dict.fromkeys(m for m in models if m.model and m.provider in available))
