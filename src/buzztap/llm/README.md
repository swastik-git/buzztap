# llm

JSON answers from free models: Groq first, then OpenRouter `:free` models.

| File | Holds |
|---|---|
| `client.py` | `LLMClient`: fallback, one repair retry, token cap |
| `chain.py` | Model order per task (ids come from `.env`) |
| `quota.py` | Usage records and the daily-limit warning |
| `json_reply.py`, `tokens.py` | Output validation and token estimate |
| `ports.py`, `models.py`, `errors.py` | Interfaces, data and exceptions |
| `factory.py` | Wiring from settings to concrete providers |
