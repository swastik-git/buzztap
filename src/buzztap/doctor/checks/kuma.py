"""Uptime Kuma push URLs."""

from urllib.parse import urlsplit

import httpx

from buzztap.clients.kuma import PUSH_PATH, KumaClient
from buzztap.doctor.deps import DoctorDeps, missing_settings
from buzztap.doctor.results import CheckResult, fail, ok

# Only the first monitor is pushed: pushing the others would turn them falsely green.
PUSHED_MONITOR = "alive"
MONITORS = (
    (PUSHED_MONITOR, "KUMA_PUSH_ALIVE"),
    ("collector", "KUMA_PUSH_COLLECTOR"),
    ("feed", "KUMA_PUSH_FEED"),
    ("evaluator", "KUMA_PUSH_EVALUATOR"),
)


async def check_kuma(deps: DoctorDeps) -> list[CheckResult]:
    """Check all four monitor URLs."""
    return [await _check_monitor(deps, label, field) for label, field in MONITORS]


async def _check_monitor(deps: DoctorDeps, label: str, field: str) -> CheckResult:
    name = f"kuma {label}"
    if missing := missing_settings(name, deps.settings, field):
        return missing
    url = getattr(deps.settings, field).get_secret_value()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or PUSH_PATH not in parts.path:
        return fail(name, f"not a push URL (expected https://host{PUSH_PATH}<token>)")
    if label == PUSHED_MONITOR:
        pushed = await KumaClient(deps.http).push(url, msg="doctor")
        return ok(name, "heartbeat accepted") if pushed else fail(name, "push failed")
    try:
        await deps.http.head(f"{parts.scheme}://{parts.netloc}/")
    except httpx.HTTPError as exc:
        return fail(name, f"host unreachable: {type(exc).__name__}")
    return ok(name, "URL format ok, host reachable (not pushed)")
