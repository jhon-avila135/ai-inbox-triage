from types import SimpleNamespace

import pytest

from app.business import Business
from app.config import PROJECT_ROOT, Settings
from app.storage import MessageRepository
from app.triage import TriageResult


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        data_dir=PROJECT_ROOT / "data",
        database_path=tmp_path / "inbox.db",
        model="claude-opus-5-5",
        effort="low",
        ingest_token=None,
        use_claude=False,
    )


@pytest.fixture
def business(settings) -> Business:
    return Business.from_file(settings.data_dir / "business.json")


@pytest.fixture
def repository(settings) -> MessageRepository:
    return MessageRepository(settings.database_path)


def triage_result(**overrides) -> TriageResult:
    values = {
        "category": "order_status",
        "urgency": "medium",
        "sentiment": "neutral",
        "language": "es",
        "summary": "Cliente pregunta por su pedido.",
        "order_number": "",
        "requested_action": "Saber cuándo llega el pedido",
        "needs_human": False,
        "reply_draft": "Hola, revisamos tu pedido y te escribimos hoy.",
    }
    return TriageResult(**{**values, **overrides})


class FakeClaudeClient:
    """Stands in for anthropic.Anthropic().beta.messages.parse and records the requests."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.requests: list[dict] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **params):
        self.requests.append(params)
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def parsed(result: TriageResult | None, stop_reason: str = "end_turn"):
    return SimpleNamespace(stop_reason=stop_reason, parsed_output=result)
