# app

The long-running process started by `python -m buzztap run`.

| File | Holds |
|---|---|
| `context.py` | Composition root: builds and injects every object |
| `scheduler.py` | Heartbeat, collect, expire and evaluate jobs, crash guard |
| `pipeline.py` | Wires the evaluator, digest and news bot |
| `runtime.py` | Start, stop and SIGHUP reload |
