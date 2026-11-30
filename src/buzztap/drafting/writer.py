"""Write a post's text: article, then model, then template if needed."""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from buzztap.domain.drafting import DraftSource, PostCopy
from buzztap.drafting.copy_rules import CopyError, build_copy, copies_source
from buzztap.drafting.ports import ArticleReader
from buzztap.drafting.prompt import SYSTEM_PROMPT, build_user_prompt
from buzztap.drafting.template import TEMPLATE_WARNING, template_copy
from buzztap.evaluator.ports import JsonModel
from buzztap.llm.errors import LLMError
from buzztap.llm.tokens import estimate_tokens

log = logging.getLogger(__name__)

TEMPLATE_MODEL = "template"
HEADLINE_ONLY_WARNING = "Written from the headline only: open the article and check the facts."
COPIED_WARNING = "Repeats the source's wording: edit before posting."
NOT_HINDI_WARNING = "The story is in Hindi but the draft is not: edit or regenerate."
_DEVANAGARI = range(0x0900, 0x0980)


@dataclass(frozen=True)
class Written:
    """Finished text, who wrote it and what to check."""

    copy: PostCopy
    model: str
    warnings: tuple[str, ...]
    source_url: str = ""  # the article used, if one was read


class CopyWriter:
    """Produces post text for a story."""

    def __init__(
        self,
        articles: ArticleReader,
        model: JsonModel,
        style: str,
        hashtags: Callable[[], Sequence[str]],
        *,
        max_call_tokens: int,
        max_output_tokens: int,
    ) -> None:
        """`hashtags` supplies the template's tags from the current sources file."""
        self._articles = articles
        self._model = model
        self._style = style
        self._hashtags = hashtags
        self._max_output = max_output_tokens
        self._budget = max_call_tokens - max_output_tokens - estimate_tokens(SYSTEM_PROMPT)

    async def write(self, source: DraftSource) -> Written:
        """Write the post. Falls back to a template; never raises for model failures."""
        article = await self._articles.read(source.title, source.url, source.publisher)
        warnings = [] if article.text else [HEADLINE_ONLY_WARNING]
        prompt = build_user_prompt(source, article.text, self._style, self._budget)
        try:
            result = await self._model.complete_json(
                "draft", SYSTEM_PROMPT, prompt, max_tokens=self._max_output
            )
            copy = build_copy(
                result.data,
                source.publisher,
                hindi=source.in_hindi,
                detailed=bool(article.text),
            )
        except (LLMError, CopyError) as exc:
            log.warning("model draft failed, using the template: %s", exc)
            copy = template_copy(source, self._hashtags())
            return Written(copy, TEMPLATE_MODEL, (TEMPLATE_WARNING,))
        if copies_source(copy, f"{source.title}\n{article.text}"):
            warnings.append(COPIED_WARNING)
        if source.in_hindi and not any(ord(c) in _DEVANAGARI for c in copy.x_text):
            warnings.append(NOT_HINDI_WARNING)
        return Written(copy, result.model, tuple(warnings), article.url if article.text else "")
