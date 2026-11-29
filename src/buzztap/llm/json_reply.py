"""Validate model output: it is untrusted input."""

import json
import re
from typing import Any

from buzztap.llm.errors import InvalidJSONError

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a reply that must be one JSON object, with or without a code fence.

    Raises:
        InvalidJSONError: It is not valid JSON, or not an object.
    """
    try:
        data = json.loads(_FENCE_RE.sub("", text.strip()))
    except ValueError as exc:
        raise InvalidJSONError("reply is not valid JSON") from exc
    if not isinstance(data, dict):
        raise InvalidJSONError("reply is not a JSON object")
    return data
