# domain

Data passed between layers. Nothing here does I/O or imports another layer.

| File | Holds |
|---|---|
| `feeds.py` | Feeds to fetch and validated feed entries |
| `news.py` | Stored news, statuses, feed state and daily counts |
| `evaluation.py` | AI candidates, verdicts and digest entries |
| `control.py` | Owner switches and statistics |
| `drafting.py` | Draft sources, post text and drafts |
| `publishing.py` | Posts and results |
