# sources

Loads `config/sources.yaml`, the single source of truth for feeds, keywords, rules and weights.

| File | Holds |
|---|---|
| `models.py`, `scoring_models.py`, `base.py` | Strict Pydantic models for the file |
| `checks.py` | Cross-field errors and warnings |
| `query_url.py` | Google News URL versus query and edition |
| `rules.py` | Parses the `funding_only` and `academic_only` rule text |
| `loader.py` | `load_sources`, `SourcesError`, `summarise` |
| `holder.py` | `SourcesHolder`: reload that keeps the last good config |

Check the file with `uv run python -m buzztap validate-sources`.
