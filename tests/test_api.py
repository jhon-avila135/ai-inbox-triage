import csv
import io

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import FakeClaudeClient, parsed, triage_result

NEW_MESSAGE = {"channel": "email", "sender_name": "Ana", "body": "Quiero devolver el pedido TV-10399"}


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


def test_health_and_dashboard_are_served(client):
    assert client.get("/health").json() == {"status": "ok", "mode": "demo"}
    assert "Bandeja inteligente" in client.get("/").text


def test_receiving_a_message_triages_and_stores_it(client):
    response = client.post("/api/messages", json=NEW_MESSAGE)

    assert response.status_code == 201
    stored = response.json()
    assert stored["category"] == "return_refund"
    assert stored["team"] == "postventa"
    assert stored["order_number"] == "TV-10399"
    assert stored["status"] == "pending_review"
    assert stored["triaged_by"] == "demo"


@pytest.mark.parametrize(
    "payload",
    [{"sender_name": "Ana", "body": ""}, {"sender_name": "", "body": "hola"}, {**NEW_MESSAGE, "channel": "fax"}],
)
def test_invalid_messages_are_rejected(client, payload):
    assert client.post("/api/messages", json=payload).status_code == 422


def test_loading_samples_lists_urgent_messages_first(client):
    assert client.post("/api/demo/load-samples").json() == {"loaded": 10}

    data = client.get("/api/messages").json()
    urgencies = [message["urgency"] for message in data["messages"]]
    assert urgencies == sorted(urgencies, key=["high", "medium", "low"].index)
    assert data["stats"]["total"] == 10
    assert data["stats"]["sales_leads"] == 2


def test_filter_by_category(client):
    client.post("/api/demo/load-samples")
    leads = client.get("/api/messages", params={"category": "sales_lead"}).json()["messages"]
    assert {message["category"] for message in leads} == {"sales_lead"}


def test_approving_saves_the_edited_reply(client):
    message_id = client.post("/api/messages", json=NEW_MESSAGE).json()["id"]

    updated = client.patch(
        f"/api/messages/{message_id}", json={"status": "approved", "reply_draft": "Hola Ana, listo."}
    )

    assert updated.json()["status"] == "approved"
    assert updated.json()["reply_draft"] == "Hola Ana, listo."
    assert client.get("/api/messages").json()["stats"]["pending"] == 0


def test_updating_rejects_unknown_status_and_missing_messages(client):
    message_id = client.post("/api/messages", json=NEW_MESSAGE).json()["id"]
    assert client.patch(f"/api/messages/{message_id}", json={"status": "sent"}).status_code == 422
    assert client.patch("/api/messages/999", json={"status": "archived"}).status_code == 404


def test_csv_export_includes_every_message(client):
    client.post("/api/messages", json=NEW_MESSAGE)
    response = client.get("/api/export.csv")
    assert response.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(response.text.lstrip("﻿"))))
    assert len(rows) == 1
    assert rows[0]["order_number"] == "TV-10399"
    assert rows[0]["reply_draft"].endswith("TiendaVerde")  # multi-line replies survive the export


def test_ingest_token_protects_the_webhook(settings):
    protected = settings.__class__(**{**settings.__dict__, "ingest_token": "secret-token"})
    client = TestClient(create_app(protected))

    assert client.post("/api/messages", json=NEW_MESSAGE).status_code == 401
    assert client.post("/api/messages", json=NEW_MESSAGE, headers={"X-Ingest-Token": "wrong"}).status_code == 401
    assert client.post("/api/messages", json=NEW_MESSAGE, headers={"X-Ingest-Token": "secret-token"}).status_code == 201


def test_a_failed_triage_keeps_the_message_for_a_person(settings):
    fake = FakeClaudeClient([parsed(None, stop_reason="refusal")])
    client = TestClient(create_app(settings, claude_client=fake))

    stored = client.post("/api/messages", json=NEW_MESSAGE).json()

    assert stored["category"] is None
    assert stored["urgency"] == "high"
    assert stored["needs_human"] is True
    assert stored["error"]


def test_claude_results_are_stored_with_business_rules_applied(settings):
    fake = FakeClaudeClient([parsed(triage_result(category="return_refund", order_number="invented"))])
    client = TestClient(create_app(settings, claude_client=fake))

    stored = client.post("/api/messages", json=NEW_MESSAGE).json()

    assert stored["triaged_by"] == "claude"
    assert stored["team"] == "postventa"
    assert stored["order_number"] == "TV-10399"
