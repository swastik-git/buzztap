"""Validate the AI's reply. Model output is untrusted input."""

import logging
from collections.abc import Collection
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

log = logging.getLogger(__name__)

PLATFORMS = ("X", "IG", "BOTH", "NONE")
MAX_HOOK_CHARS = 200
MAX_LANGUAGE_CHARS = 8


class ItemVerdict(BaseModel):
    """One judged story. Out-of-range values are corrected rather than rejected."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    i: int
    u: int
    c: int
    p: str = "NONE"
    cat: str = ""
    h: str = ""
    r: tuple[str, ...] = ()
    lang: str = ""
    mu: bool = False

    @field_validator("u", "c", mode="before")
    @classmethod
    def _clamp(cls, value: object) -> object:
        if isinstance(value, int | float) and not isinstance(value, bool):
            return max(0, min(100, round(value)))
        return value

    @field_validator("p", mode="before")
    @classmethod
    def _platform(cls, value: object) -> str:
        text = str(value).strip().upper()
        return text if text in PLATFORMS else "NONE"

    @field_validator("cat", "h", "lang", mode="before")
    @classmethod
    def _text(cls, value: object) -> str:
        return "" if value is None else str(value).strip()

    @field_validator("r", mode="before")
    @classmethod
    def _flags(cls, value: object) -> object:
        if value is None:
            return ()
        if isinstance(value, str):
            value = [value]
        if isinstance(value, list):
            return tuple(str(flag).strip().lower() for flag in value)
        return value


def parse_verdicts(
    data: dict[str, Any],
    wanted: Collection[int],
    categories: Collection[str],
    flags: Collection[str],
) -> dict[int, ItemVerdict]:
    """Keep the usable verdicts.

    Args:
        data: Parsed JSON reply.
        wanted: Ids that were sent.
        categories: Allowed category ids; others are blanked.
        flags: Allowed risk flags; others are discarded.

    Returns:
        Verdicts by story id. Unknown ids and malformed entries are skipped.
    """
    entries = data.get("items")
    if not isinstance(entries, list):
        return {}
    verdicts: dict[int, ItemVerdict] = {}
    for entry in entries:
        try:
            verdict = ItemVerdict.model_validate(entry)
        except ValidationError as exc:
            log.warning("verdict skipped", extra={"problems": exc.error_count()})
            continue
        if verdict.i not in wanted:
            continue
        verdicts[verdict.i] = verdict.model_copy(
            update={
                "cat": verdict.cat if verdict.cat in categories else "",
                "h": verdict.h[:MAX_HOOK_CHARS],
                "lang": verdict.lang[:MAX_LANGUAGE_CHARS].lower(),
                "r": tuple(flag for flag in verdict.r if flag in flags),
            }
        )
    return verdicts
