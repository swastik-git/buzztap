"""Read, parse and validate `sources.yaml`."""

import hashlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from buzztap.sources.checks import find_errors, find_warnings
from buzztap.sources.models import SourcesConfig
from buzztap.sources.rules import DropRule, parse_drop_rule


class SourcesError(Exception):
    """sources.yaml could not be loaded; `errors` holds one readable line per problem."""

    def __init__(self, path: Path, errors: list[str]) -> None:
        """Format all problems into one message."""
        self.path = path
        self.errors = errors
        lines = "\n".join(f"  - {e}" for e in errors)
        super().__init__(f"{path} is invalid ({len(errors)} problem(s)):\n{lines}")


@dataclass(frozen=True)
class LoadedSources:
    """A validated config with what was derived from it."""

    config: SourcesConfig
    sha256: str
    path: Path
    funding_only: DropRule
    academic_only: DropRule
    warnings: tuple[str, ...] = ()


def load_sources(path: Path | str) -> LoadedSources:
    """Load and validate the sources file.

    Args:
        path: Location of `sources.yaml`.

    Returns:
        The validated config.

    Raises:
        SourcesError: The file is unreadable or invalid; lists every problem found.
    """
    path = Path(path)
    raw, data = _read_yaml(path)
    config = _validate(path, data)
    errors = find_errors(config)
    rules: dict[str, DropRule] = {}
    for name in ("funding_only", "academic_only"):
        try:
            rules[name] = parse_drop_rule(name, getattr(config.rules, name))
        except ValueError as exc:
            errors.append(str(exc))
    if errors:
        raise SourcesError(path, errors)
    return LoadedSources(
        config=config,
        sha256=hashlib.sha256(raw).hexdigest(),
        path=path,
        funding_only=rules["funding_only"],
        academic_only=rules["academic_only"],
        warnings=tuple(find_warnings(config)),
    )


def summarise(loaded: LoadedSources) -> str:
    """Describe a loaded config in a few lines."""
    cfg = loaded.config
    active = cfg.active_queries
    editions = Counter(q.edition for q in active)
    priorities = Counter(k.priority for k in cfg.keywords)
    blocked = sum(len(v) for v in cfg.block_keywords.values())
    feeds = cfg.direct_feeds.feeds
    return "\n".join(
        [
            f"categories: {len(cfg.categories)}",
            f"queries: {len(cfg.rss_queries)} total, {len(active)} active "
            f"({editions['global']} global, {editions['india']} india)",
            f"keywords: {len(cfg.keywords)} (P0 {priorities['P0']}, P1 {priorities['P1']}, "
            f"P2 {priorities['P2']}); weak {len(cfg.weak_keywords)}; "
            f"india tags {len(cfg.india_angle.keywords)}",
            f"block phrases: {blocked} in {len(cfg.block_keywords)} groups; "
            f"flag phrases: {len(cfg.flag_keywords)}",
            f"score weights: {sum(cfg.score_weights.model_dump().values())} total",
            f"direct feeds: {len(feeds)} ({sum(f.enabled for f in feeds)} enabled)",
        ]
    )


def _read_yaml(path: Path) -> tuple[bytes, dict[str, Any]]:
    try:
        raw = path.read_bytes()
        data = yaml.safe_load(raw.decode("utf-8"))
    except OSError as exc:
        raise SourcesError(path, [f"cannot read file: {exc.strerror or exc}"]) from exc
    except UnicodeDecodeError as exc:
        raise SourcesError(path, [f"file is not valid UTF-8: {exc}"]) from exc
    except yaml.YAMLError as exc:
        raise SourcesError(path, [_describe_yaml_error(exc)]) from exc
    if not isinstance(data, dict):
        raise SourcesError(path, ["the top level must be a mapping"])
    return raw, data


def _describe_yaml_error(exc: yaml.YAMLError) -> str:
    mark = getattr(exc, "problem_mark", None)
    where = f"line {mark.line + 1}, column {mark.column + 1}: " if mark else ""
    return f"YAML syntax error: {where}{getattr(exc, 'problem', exc)}"


def _validate(path: Path, data: dict[str, Any]) -> SourcesConfig:
    try:
        return SourcesConfig.model_validate(data)
    except ValidationError as exc:
        errors = [f"{_format_location(e['loc'])}: {e['msg']}" for e in exc.errors()]
        raise SourcesError(path, errors) from exc


def _format_location(location: tuple[int | str, ...]) -> str:
    text = ""
    for part in location:
        if isinstance(part, int):
            text += f"[{part}]"
        else:
            text += f".{part}" if text else str(part)
    return text or "(top level)"
