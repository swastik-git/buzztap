"""Static checks of the Docker files against the build plan and code standards."""

import yaml

from tests.factories import ROOT


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_compose_limits_and_paths():
    service = yaml.safe_load(read("docker-compose.yml"))["services"]["buzztap"]
    assert service["mem_limit"] == "512m"
    assert service["cpus"] == 0.5
    assert service["restart"] == "unless-stopped"
    assert "ports" not in service
    assert "./data:/data" in service["volumes"]
    assert "./config:/app/config:ro" in service["volumes"]
    assert service["environment"]["TZ"] == "Asia/Kolkata"
    assert service["environment"]["DB_PATH"] == "/data/buzztap.db"
    assert service["environment"]["SOURCES_FILE"] == "/app/config/sources.yaml"
    assert service["logging"]["options"] == {"max-size": "10m", "max-file": "3"}


def test_dockerfile_is_multi_stage_pinned_and_non_root():
    text = read("Dockerfile")
    bases = [line.split()[1] for line in text.splitlines() if line.startswith("FROM ")]
    assert bases == ["python:3.12.10-slim", "python:3.12.10-slim"]
    assert "uv sync --frozen" in text
    assert "USER app" in text
    assert "libfribidi0" in text and "COPY assets" in text
    assert "HEALTHCHECK" in text and "/data/.alive" in text
    assert 'CMD ["python", "-m", "buzztap", "run"]' in text


def test_secrets_and_data_stay_out_of_the_image():
    assert {".env", ".env.*", "data", ".git"} <= set(read(".dockerignore").split())
