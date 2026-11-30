# config

`sources.yaml` is the single source of truth for feeds, search queries, keywords, India tags,
block and flag lists, rules, source tiers, score weights, the points behind each rule score
(`scoring_rules`), collection, evaluation and drafting settings and the global/India mix. Edit it, not
the code.

After editing:

```bash
uv run python -m buzztap validate-sources
docker compose kill -s HUP buzztap   # on the server; a broken file is rejected
```

A query's `url` must match its `query` text. The validator prints the correct URL if not.
The reasoning behind the values is in [../docs/keyword_strategy.md](../docs/keyword_strategy.md).
