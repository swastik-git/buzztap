# app

The long-running process started by `python -m buzztap run`.

| File | Holds |
|---|---|
| `context.py` | Composition root: builds and injects every object |
| `scheduler.py` | Heartbeat, collect, expire and evaluate jobs, crash guard |
| `pipeline.py` | Wires the evaluator, digest and news bot |
| `studio.py`, `parts.py` | Wires drafting and the bot; the shared objects |
| `publishing_wiring.py` | Wires publishing and the token keeper |
| `upkeep_wiring.py` | Wires the scheduled upkeep jobs |
| `runtime.py` | Start, stop and SIGHUP reload |
