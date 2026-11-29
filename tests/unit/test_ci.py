"""The CI workflow runs every quality gate with least privilege."""

import yaml

from tests.factories import ROOT


def test_ci_runs_every_quality_gate():
    path = ROOT / ".github" / "workflows" / "ci.yml"
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert workflow["permissions"] == {"contents": "read"}
    commands = " ".join(step.get("run", "") for step in workflow["jobs"]["checks"]["steps"])
    for tool in ("ruff check", "ruff format --check", "mypy", "pytest --cov", "pip-audit"):
        assert tool in commands
