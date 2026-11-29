# app

The long-running process started by `python -m buzztap run`.

| File | Holds |
|---|---|
| `context.py` | Composition root: builds and injects every object |
| `scheduler.py` | Heartbeat, hourly collect and expire jobs, crash guard |
| `runtime.py` | Start, stop and SIGHUP reload |
