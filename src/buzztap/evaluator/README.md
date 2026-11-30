# evaluator

Every `EVAL_EVERY_HOURS` at `:15`, or `evaluate --once`.

```
best new stories (by rule score) -> one AI call -> validate -> opportunity score -> save
```

| File | Holds |
|---|---|
| `service.py` | One run, token budget, Kuma "Evaluator" push |
| `prompt.py` | The evaluation prompt |
| `verdicts.py` | Validation of the model's JSON |
| `ports.py` | Interfaces |

Stories flagged with a `risk_skip_flags` entry become `SKIPPED_RISK`; the rest `SCORED`. If every
model fails, stories stay `NEW` for the next run. Batch size and flags are in `sources.yaml`.
