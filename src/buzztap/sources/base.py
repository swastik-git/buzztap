"""Shared building blocks of the `sources.yaml` models."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Term = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1)]
Percent = Annotated[int, Field(ge=0, le=100)]


class StrictModel(BaseModel):
    """Base model: unknown keys are errors, so a typo cannot be silently ignored."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)
