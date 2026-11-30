# tests

No test touches the network.

| Folder or file | Holds |
|---|---|
| `unit/` | Logic in isolation, with fakes behind the interfaces |
| `integration/` | Real wiring with mocked services (respx) and a temporary database |
| `fixtures/` | Sample Google News and Trends feeds |
| `factories.py`, `news_factory.py` | Fake settings, a controllable clock, test stories |
| `conftest.py` | Shared fixtures; keeps your real environment out of tests |

Run with `uv run pytest --cov`.
