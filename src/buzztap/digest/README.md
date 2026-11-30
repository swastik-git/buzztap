# digest

Runs after each evaluation, or `digest --once`.

```
scored stories -> drop already seen -> gates, 60+ -> India cap, cooldown -> top 8 -> Telegram
```

| File | Holds |
|---|---|
| `service.py` | One run: pause, quiet hours, delivery |
| `selection.py` | Which stories make the digest |
| `formatting.py` | Message and buttons |
| `ports.py` | Interfaces |

A failed send leaves the stories `SCORED`, so the next run offers them again. A story is
`SHORTLISTED` once it has been shown, so it is never shown twice.
