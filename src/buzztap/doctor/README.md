# doctor

`uv run python -m buzztap doctor` checks every key and URL and exits 1 if any fails.

| File | Holds |
|---|---|
| `runner.py` | Runs the check groups (`--skip` names are its keys) |
| `deps.py` | Injected dependencies and options |
| `results.py` | Result type and report formatting |
| `checks/` | One module per service |

To add a check, write `async def check_x(deps) -> list[CheckResult]` and register it in
`runner.CHECKS`.
