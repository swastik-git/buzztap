"""Check results and how they are printed."""

from dataclasses import dataclass
from enum import StrEnum

from buzztap.common.redaction import Redactor


class Status(StrEnum):
    """Outcome of one check."""

    OK = "ok"
    FAIL = "fail"
    WARN = "warn"
    SKIP = "skip"


ICONS = {Status.OK: "✅", Status.FAIL: "❌", Status.WARN: "⚠️ ", Status.SKIP: "⏭ "}


@dataclass(frozen=True)
class CheckResult:
    """One line of the report."""

    name: str
    status: Status
    detail: str


def ok(name: str, detail: str) -> CheckResult:
    """A passing result."""
    return CheckResult(name, Status.OK, detail)


def fail(name: str, detail: str) -> CheckResult:
    """A failing result."""
    return CheckResult(name, Status.FAIL, detail)


def warn(name: str, detail: str) -> CheckResult:
    """A result that deserves attention but does not fail the run."""
    return CheckResult(name, Status.WARN, detail)


def disabled(name: str, missing: list[str]) -> CheckResult:
    """An optional service that is switched off until its settings are filled in."""
    return CheckResult(name, Status.SKIP, f"disabled; to enable set {', '.join(missing)}")


def has_failures(results: list[CheckResult]) -> bool:
    """True if any check failed."""
    return any(r.status is Status.FAIL for r in results)


def render(results: list[CheckResult], redact: Redactor) -> str:
    """Format the report, masking secrets in every detail."""
    width = max(len(r.name) for r in results)
    lines = [f"{ICONS[r.status]} {r.name:<{width}}  {redact(r.detail)}" for r in results]
    failed = sum(r.status is Status.FAIL for r in results)
    lines += ["", f"{failed} check(s) failed" if failed else "All checks passed"]
    return "\n".join(lines)
