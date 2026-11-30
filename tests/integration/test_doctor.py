import asyncio
import ftplib

import httpx
import pytest
import respx

from buzztap.doctor.deps import DoctorDeps, Options
from buzztap.doctor.results import Status
from buzztap.doctor.runner import GROUPS, run_checks, run_doctor
from buzztap.storage.database import Database
from tests.factories import GROQ_KEY, KUMA, NEWS_TOKEN, OPS_TOKEN, OR_KEY, make_settings

NOT_CONFIGURED = frozenset({"ig", "ftp"})
GROQ_MODELS = "https://api.groq.com/openai/v1/models"
OR_URL = "https://openrouter.ai/api/v1"
IG_ME = "https://graph.instagram.com/v25.0/me"


@pytest.fixture
def full(tmp_path):
    return make_settings(
        tmp_path,
        KUMA_PUSH_COLLECTOR=f"{KUMA}/api/push/collector1",
        KUMA_PUSH_FEED=f"{KUMA}/api/push/feed1",
        KUMA_PUSH_EVALUATOR=f"{KUMA}/api/push/eval1",
    )


def models(*ids):
    return httpx.Response(200, json={"data": [{"id": i} for i in ids]})


def mock_services(router, settings):
    groq = (settings.GROQ_EVAL_MODEL, settings.GROQ_DRAFT_MODEL, settings.GROQ_FALLBACK_MODEL)
    router.get(GROQ_MODELS).mock(return_value=models(*groq))
    router.get(f"{OR_URL}/key").respond(200, json={"data": {"limit": 0}})
    router.get(f"{OR_URL}/models").mock(return_value=models(*settings.or_models))
    for token, name in ((NEWS_TOKEN, "BuzzTapBot"), (OPS_TOKEN, "BuzzTapOpsBot")):
        bot = f"https://api.telegram.org/bot{token}"
        router.get(f"{bot}/getMe").respond(200, json={"result": {"username": name}})
        router.get(url__startswith=f"{bot}/getChat").respond(200, json={"ok": True})
    router.get(url__startswith=f"{KUMA}/api/push/alive123").respond(200, json={"ok": True})
    router.head(f"{KUMA}/").respond(200)


def run(settings, options=None):
    return asyncio.run(run_doctor(settings, options or Options(skip=NOT_CONFIGURED)))


def check(settings, group, ftp_probe=None, **options):
    """Run one group and return {name: result}."""
    chosen = Options(skip=frozenset(GROUPS) - {group}, **options)

    async def go():
        database = Database(settings.DB_PATH)
        database.migrate()
        async with httpx.AsyncClient() as http:
            extra = {"ftp_probe": ftp_probe} if ftp_probe else {}
            try:
                return await run_checks(DoctorDeps(settings, database, http, chosen, **extra))
            finally:
                database.close()

    return {r.name: r for r in asyncio.run(go()) if r.status is not Status.SKIP}


def test_all_checks_pass_with_skips(full, capsys):
    with respx.mock(assert_all_called=True) as router:
        mock_services(router, full)
        code = run(full)
        pushes = [c for c in router.calls if "/api/push/" in str(c.request.url)]
    out = capsys.readouterr().out
    assert code == 0, out
    assert "@BuzzTapOpsBot" in out and "skipped with --skip" in out
    assert len(pushes) == 1  # only Alive is ever pushed


def test_unset_optional_services_are_disabled_not_failed(full, capsys):
    with respx.mock(assert_all_called=False) as router:
        mock_services(router, full)
        assert run(full, Options()) == 0
    out = capsys.readouterr().out
    assert "disabled; to enable set IG_USER_ID, IG_ACCESS_TOKEN" in out
    assert "disabled; to enable set HOSTINGER_FTP_HOST" in out


def test_missing_credentials_fail(tmp_path, capsys):
    settings = make_settings(tmp_path, GROQ_API_KEY="")
    with respx.mock(assert_all_called=False) as router:
        mock_services(router, settings)
        assert run(settings) == 1
    assert "not set: GROQ_API_KEY" in capsys.readouterr().out


def test_rotated_model_fails_and_secrets_never_print(full, capsys):
    with respx.mock(assert_all_called=False) as router:
        mock_services(router, full)
        router.get(GROQ_MODELS).mock(return_value=models("something-else"))
        router.get(f"{OR_URL}/key").respond(401)
        router.get(f"https://api.telegram.org/bot{NEWS_TOKEN}/getMe").mock(
            side_effect=httpx.ConnectError(f"cannot connect to /bot{NEWS_TOKEN}/getMe")
        )
        assert run(full) == 1
    out = capsys.readouterr().out
    assert "not available: openai/gpt-oss-20b" in out
    for secret in (GROQ_KEY, OR_KEY, NEWS_TOKEN, OPS_TOKEN, "alive123"):
        assert secret not in out


@pytest.mark.parametrize("limit", [None, 5])
def test_openrouter_limit_warnings(full, limit):
    with respx.mock() as router:
        router.get(f"{OR_URL}/key").respond(200, json={"data": {"limit": limit}})
        router.get(f"{OR_URL}/models").mock(return_value=models(*full.or_models))
        assert check(full, "openrouter")["openrouter key"].status is Status.WARN


def test_same_token_and_test_send(tmp_path):
    settings = make_settings(tmp_path, TG_NEWS_BOT_TOKEN=OPS_TOKEN)
    with respx.mock() as router:
        bot = f"https://api.telegram.org/bot{OPS_TOKEN}"
        router.get(f"{bot}/getMe").respond(200, json={"result": {"username": "b"}})
        router.get(url__startswith=f"{bot}/getChat").respond(400)
        router.post(f"{bot}/sendMessage").respond(200, json={"ok": True})
        results = check(settings, "telegram", send_test=True)
    assert results["telegram bots"].status is Status.FAIL
    assert "/start" in results["telegram news bot"].detail
    assert results["telegram test send"].status is Status.OK


@pytest.mark.parametrize(
    ("response", "status", "text"),
    [
        (httpx.Response(200, json={"user_id": "7", "username": "bt"}), Status.OK, "@bt"),
        (httpx.Response(200, json={"id": 8}), Status.FAIL, "user id 8"),
        (httpx.Response(400, json={"error": {"code": 190}}), Status.FAIL, "error code 190"),
        (httpx.Response(500, text="oops"), Status.FAIL, "error code ?"),
    ],
)
def test_instagram(tmp_path, response, status, text):
    settings = make_settings(tmp_path, IG_USER_ID="7", IG_ACCESS_TOKEN="token-value")
    with respx.mock() as router:
        router.get(url__startswith=IG_ME).mock(return_value=response)
        result = check(settings, "ig")["instagram"]
    assert result.status is status and text in result.detail


class FakeProbe:
    def __init__(self, error=None):
        self.error = error

    def check(self, *, write=False):
        if self.error:
            raise self.error
        return "login ok"


@pytest.fixture
def ftp_settings(tmp_path):
    return make_settings(
        tmp_path,
        HOSTINGER_FTP_HOST="ftp.example.com",
        HOSTINGER_FTP_USER="u",
        HOSTINGER_FTP_PASS="secret-pass",
        MEDIA_BASE_URL="https://media.example.com/buzztap",
    )


@respx.mock
def test_ftp_ok(ftp_settings):
    respx.head("https://media.example.com/buzztap").respond(404)
    results = check(ftp_settings, "ftp", ftp_probe=lambda _: FakeProbe())
    assert results["hostinger ftp"].status is Status.OK
    assert "404" in results["media url"].detail


def test_ftp_failure_and_dry_run_write(ftp_settings):
    error = ftplib.error_perm("530 Login incorrect")
    results = check(ftp_settings, "ftp", ftp_probe=lambda _: FakeProbe(error))
    assert "530" in results["hostinger ftp"].detail
    results = check(ftp_settings, "ftp", ftp_probe=lambda _: FakeProbe(), ftp_write=True)
    assert "refused while DRY_RUN=true" in results["hostinger ftp"].detail


def test_bad_kuma_url(tmp_path):
    settings = make_settings(tmp_path, KUMA_PUSH_ALIVE=f"{KUMA}/dashboard")
    assert "not a push URL" in check(settings, "kuma")["kuma alive"].detail


def test_llm_ping_reports_each_model(tmp_path):
    settings = make_settings(tmp_path, OPENROUTER_API_KEY="")
    with respx.mock() as router:
        router.post("https://api.groq.com/openai/v1/chat/completions").respond(500)
        results = check(settings, "config", llm_ping=True)
    pings = [r for name, r in results.items() if name.startswith("ping ")]
    assert len(pings) == 3 and all(r.status is Status.FAIL for r in pings)
