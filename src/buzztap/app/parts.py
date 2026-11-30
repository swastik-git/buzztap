"""The shared objects every part of the app is built from."""

from dataclasses import dataclass

import httpx

from buzztap.config import Settings
from buzztap.llm.client import LLMClient
from buzztap.ops.ports import Alerter
from buzztap.sources.holder import SourcesHolder
from buzztap.storage.database import Database


@dataclass(frozen=True)
class Parts:
    """Built once by the composition root."""

    settings: Settings
    database: Database
    sources: SourcesHolder
    http: httpx.AsyncClient
    llm: LLMClient
    alerts: Alerter
