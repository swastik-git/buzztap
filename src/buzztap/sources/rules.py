"""Turn the prose drop rules in `sources.yaml` into data, so no term is hard-coded."""

import re
from dataclasses import dataclass

_DROP_RULE_RE = re.compile(r"^drop if title has \(([^()]+)\) AND no \(([^()]+)\) term$")


@dataclass(frozen=True)
class DropRule:
    """Drop a title that has any of `drop_if_any` and none of `unless_any`."""

    drop_if_any: tuple[str, ...]
    unless_any: tuple[str, ...]


def parse_drop_rule(name: str, text: str) -> DropRule:
    """Parse `drop if title has (a|b) AND no (x|y) term`.

    Args:
        name: Rule name, used in error messages.
        text: The rule as written in the YAML.

    Returns:
        The two term lists, lower case.

    Raises:
        ValueError: The text does not follow the pattern or a list is empty.
    """
    match = _DROP_RULE_RE.match(text.strip())
    if not match:
        raise ValueError(
            f"rules.{name}: expected 'drop if title has (a|b) AND no (x|y) term', got {text!r}"
        )
    drop, unless = (_split_terms(group) for group in match.groups())
    if not drop or not unless:
        raise ValueError(f"rules.{name}: both term lists must be non-empty")
    return DropRule(drop, unless)


def _split_terms(group: str) -> tuple[str, ...]:
    return tuple(t.strip().lower() for t in group.split("|") if t.strip())
