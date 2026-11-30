# publishing

Runs when you tap ✅ Post to Instagram or ✔ I posted on X.

```
lock the draft -> quota -> container (saved) -> wait FINISHED -> publish -> permalink -> cooldown
```

| File | Holds |
|---|---|
| `service.py` | Approve, "I posted on X" and recovery |
| `container.py` | The Instagram steps and failure handling |
| `tokens.py` | Weekly token refresh and expiry warning |
| `ports.py` | Interfaces |

**Never twice:** only the draft that moves from `READY` to `PUBLISHING` continues; the database
allows one live post per draft and platform; the container id is saved before publishing, and
after a crash or network error the app asks Instagram about that container instead of making a
new one. With `DRY_RUN=true` nothing is sent to Instagram. `X_MODE=intent` shares through a
link; API posting is not implemented.
