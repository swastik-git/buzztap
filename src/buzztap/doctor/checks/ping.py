"""Optional: one tiny completion per configured model (uses a little quota)."""

from buzztap.clients.telegram import TelegramClient
from buzztap.common.redaction import Redactor
from buzztap.doctor.deps import DoctorDeps
from buzztap.doctor.results import CheckResult, fail, ok
from buzztap.llm.client import LLMClient
from buzztap.llm.errors import LLMError
from buzztap.llm.factory import build_llm_client
from buzztap.llm.models import Message, ModelRef
from buzztap.ops.alerts import AlertService
from buzztap.storage.alert_log import SqliteAlertLog
from buzztap.storage.llm_usage import SqliteUsageStore

_PING_MAX_TOKENS = 300
_PING_MESSAGES = (Message("system", "Return JSON only."), Message("user", 'Return {"ok": true}'))


async def check_llm_ping(deps: DoctorDeps) -> list[CheckResult]:
    """Report every model separately, whatever goes wrong with another."""
    llm = _build_llm(deps)
    refs = dict.fromkeys([*llm.chain("eval"), *llm.chain("draft")])
    try:
        return [await _ping(llm, ref) for ref in refs]
    finally:
        await llm.close()


def _build_llm(deps: DoctorDeps) -> LLMClient:
    settings = deps.settings
    deps.database.migrate()
    alerts = AlertService(
        SqliteAlertLog(deps.database),
        TelegramClient(deps.http, settings.TG_OPS_BOT_TOKEN.get_secret_value()),
        settings.TELEGRAM_ALLOWED_CHAT_ID,
        Redactor(settings.secret_values()),
    )
    return build_llm_client(settings, SqliteUsageStore(deps.database), alerts)


async def _ping(llm: LLMClient, ref: ModelRef) -> CheckResult:
    name = f"ping {ref.model}"
    try:
        await llm.ask_model(ref, "eval", _PING_MESSAGES, _PING_MAX_TOKENS)
    except LLMError as exc:
        return fail(name, str(exc))
    return ok(name, ref.provider)
