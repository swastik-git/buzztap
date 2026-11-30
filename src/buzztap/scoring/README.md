# scoring

Pure logic: no network or database. Every phrase and point comes from `config/sources.yaml`.

| File | Holds |
|---|---|
| `engine.py` | Filter chain: block, funding-only, academic-only, niche, flag, India tag |
| `niche.py` | Keyword rules and the niche score (`rule_score`) |
| `matching.py` | Whole-phrase matching |
| `publishers.py` | Domain, source tier and credibility |
| `parts.py` | Momentum, novelty and monetisation |
| `similarity.py` | Fuzzy title comparison |
| `language.py` | Language from the writing script |
| `opportunity.py` | Final score and quality gates (used after the AI step) |

The niche score ranks items before the AI step (Phase 2). It is not part of the final score.
