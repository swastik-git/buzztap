# drafting

Runs when you tap ✍️ in Telegram.

```
story -> article text (or headline only) -> model (or template) -> limits -> card -> upload
```

| File | Holds |
|---|---|
| `service.py` | `Drafter`: create, regenerate, edit |
| `writer.py` | Article, model and template fallback, warnings |
| `prompt.py` | The drafting prompt |
| `copy_rules.py` | Post limits, source line, copied-wording check |
| `template.py` | Draft without a model |
| `card.py`, `layout.py` | 1080x1350 image card, Latin and Devanagari text |
| `ports.py` | Interfaces |

Google News links lead to a script-only page, so those stories are written from the headline and
snippet, and the preview says so. With `DRY_RUN=true` the card is not uploaded. Hindi shaping
needs `libfribidi` (installed in the Docker image).
