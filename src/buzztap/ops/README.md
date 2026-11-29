# ops

Monitoring logic. It depends only on the interfaces in `ports.py`.

| File | Holds |
|---|---|
| `ports.py` | Interfaces: message sender, heartbeat pusher, alert store, health probe |
| `alerts.py` | `AlertService`: redacted, once per hour per key |
| `heartbeat.py` | `Heartbeat`: self-check, alive file, Kuma push |
