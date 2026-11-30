import json

import httpx
import pytest
import respx

from buzztap.cli import commands
from buzztap.cli.main import main
from tests.factories import FIXTURES, SOURCES_PATH

EMPTY_FEED = b'<rss version="2.0"><channel><title>x</title></channel></rss>'


def quiet_publisher_feeds(router):
    """Answer every other address with an empty feed. Register this last."""
    router.get(url__startswith="https://").respond(200, content=EMPTY_FEED)


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    """No real .env is read and nothing is written into the repository."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "data" / "cli.db"))
    monkeypatch.setenv("SOURCES_FILE", str(SOURCES_PATH))


def test_validate_sources_prints_summary_and_warnings(capsys):
    assert main(["validate-sources"]) == 0
    out = capsys.readouterr().out
    assert "33 total, 25 active (21 global, 4 india)" in out and "warning(s)" in out


def test_validate_sources_rejects_a_broken_file(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("a: [1,", encoding="utf-8")
    assert main(["validate-sources", str(bad)]) == 2
    assert "YAML syntax error" in capsys.readouterr().err


def test_run_fails_fast_on_a_broken_sources_file(tmp_path, monkeypatch, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("- nope", encoding="utf-8")
    monkeypatch.setenv("SOURCES_FILE", str(bad))
    assert main(["run"]) == 2
    assert "cannot start" in capsys.readouterr().out


def test_run_serves_until_interrupted(monkeypatch):
    async def interrupted(context):
        await context.close()
        raise KeyboardInterrupt

    monkeypatch.setattr(commands, "run_app", interrupted)
    assert main(["run"]) == 0


def test_doctor_command(capsys):
    skip = "groq,openrouter,telegram,ig,ftp,kuma"
    assert main(["doctor", "--skip", skip]) == 0
    assert "All checks passed" in capsys.readouterr().out


def test_unknown_skip_name_is_an_error(capsys):
    with pytest.raises(SystemExit):
        main(["doctor", "--skip", "nothing"])
    assert "unknown check" in capsys.readouterr().err


def test_invalid_settings_do_not_echo_the_value(monkeypatch, capsys):
    monkeypatch.setenv("QUIET_HOURS", "late-night-value")
    assert main(["validate-sources"]) == 2
    err = capsys.readouterr().err
    assert "QUIET_HOURS" in err and "late-night-value" not in err


def test_collect_then_report(monkeypatch, capsys):
    monkeypatch.setenv("FETCH_SPACING_SEC", "0")
    news = (FIXTURES / "google_news.xml").read_bytes()
    trends = (FIXTURES / "trends.xml").read_bytes()
    with respx.mock() as router:
        router.get(url__startswith="https://news.google.com").respond(200, content=news)
        router.get(url__startswith="https://trends.google.com").mock(
            return_value=httpx.Response(200, content=trends)
        )
        quiet_publisher_feeds(router)
        assert main(["collect", "--once"]) == 0
        assert "33 feed(s) fetched, 0 failed" in capsys.readouterr().out
        assert main(["collect", "--once"]) == 0
        assert "Nothing was due" in capsys.readouterr().out
        assert main(["collect", "--once", "--force"]) == 0
        assert "0 new, 0 blocked" in capsys.readouterr().out
    assert main(["feeds-report"]) == 0
    out = capsys.readouterr().out
    assert "q01" in out and "trends_in" in out


def test_empty_report(capsys):
    assert main(["feeds-report", "--days", "1"]) == 0
    assert "No feed has been collected" in capsys.readouterr().out


def test_collect_fails_when_every_feed_fails(monkeypatch, capsys):
    monkeypatch.setenv("FETCH_SPACING_SEC", "0")
    with respx.mock() as router:
        router.get(url__startswith="https://").respond(404)
        assert main(["collect", "--once"]) == 1


def test_collect_rejects_a_broken_sources_file(tmp_path, monkeypatch, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("- nope", encoding="utf-8")
    monkeypatch.setenv("SOURCES_FILE", str(bad))
    assert main(["collect", "--once"]) == 2


def test_backup_writes_a_copy(tmp_path, capsys):
    assert main(["backup"]) == 0
    assert "Backup written" in capsys.readouterr().out
    assert list((tmp_path / "data" / "backups").glob("buzztap-*.db"))


def test_evaluate_with_nothing_to_judge(capsys):
    assert main(["evaluate", "--once"]) == 0
    assert "No new story" in capsys.readouterr().out


def test_digest_with_nothing_to_send(capsys):
    assert main(["digest", "--once", "--force"]) == 0
    assert "nothing new" in capsys.readouterr().out


def test_digest_in_quiet_hours_says_how_to_override(monkeypatch, capsys):
    monkeypatch.setenv("QUIET_HOURS", "00:00-23:59")
    assert main(["digest", "--once"]) == 0
    assert "--force" in capsys.readouterr().out


def test_evaluate_reports_a_failure(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("FETCH_SPACING_SEC", "0")
    news = (FIXTURES / "google_news.xml").read_bytes()
    with respx.mock() as router:
        router.get(url__startswith="https://news.google.com").respond(200, content=news)
        router.get(url__startswith="https://trends.google.com").respond(200, content=news)
        quiet_publisher_feeds(router)
        assert main(["collect", "--once"]) == 0
    # No API key is configured, so every model is unavailable.
    assert main(["evaluate", "--once"]) == 1
    assert "Evaluation failed" in capsys.readouterr().err


def test_evaluate_and_digest_end_to_end(monkeypatch, capsys):
    monkeypatch.setenv("FETCH_SPACING_SEC", "0")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_" + "e" * 30)
    monkeypatch.setenv("TG_NEWS_BOT_TOKEN", "333333333:" + "C" * 35)
    monkeypatch.setenv("TELEGRAM_ALLOWED_CHAT_ID", "42")
    monkeypatch.setenv("DIGEST_MIN_FINAL", "50")
    news = (FIXTURES / "google_news.xml").read_bytes()

    def judge(request):
        prompt = json.loads(request.content)["messages"][1]["content"]
        items = json.loads(prompt.split("ITEMS: ")[1])
        verdicts = [{"i": item["i"], "u": 90, "c": 80, "p": "BOTH"} for item in items]
        message = {"role": "assistant", "content": json.dumps({"items": verdicts})}
        body = {
            "id": "x",
            "object": "chat.completion",
            "created": 0,
            "model": "m",
            "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
        }
        return httpx.Response(200, json=body)

    with respx.mock() as router:
        router.get(url__startswith="https://news.google.com").respond(200, content=news)
        router.get(url__startswith="https://trends.google.com").respond(200, content=news)
        router.post("https://api.groq.com/openai/v1/chat/completions").mock(side_effect=judge)
        send = router.post(url__regex=r".*/sendMessage").respond(200, json={"ok": True})
        quiet_publisher_feeds(router)
        assert main(["collect", "--once"]) == 0
        assert main(["evaluate", "--once"]) == 0
        assert main(["digest", "--once", "--force"]) == 0
        assert main(["digest", "--once", "--force"]) == 0
    out = capsys.readouterr().out
    assert "Digest: sent" in out and "nothing new" in out
    assert send.call_count == 1
    sent = json.loads(send.calls[0].request.content)
    assert "ChatGPT rolls out a new feature" in sent["text"] and sent["reply_markup"]
