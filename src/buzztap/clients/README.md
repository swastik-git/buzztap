# clients

Adapters to outside services. Business code depends on interfaces (`ops/ports.py`,
`llm/ports.py`), so tests can replace anything here.

| File | Talks to |
|---|---|
| `http.py` | Client factory and retry with backoff |
| `telegram.py` | Bot API: send text or HTML with buttons, check a bot and chat |
| `kuma.py` | Uptime Kuma push monitors |
| `ftp.py`, `media.py` | Hostinger over explicit FTPS: checks and card upload |
| `article.py` | Publisher article text, public addresses only |
| `instagram.py` | Instagram publishing and token refresh |
| `n8n.py` | Optional webhook for confirmed posts |
| `publisher_search.py` | Finds a story on its publisher's own site |
| `openai_chat.py` | Groq and OpenRouter chat completions |
