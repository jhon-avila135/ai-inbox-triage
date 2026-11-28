"""HTTP API and review dashboard."""

import json
import logging
import secrets
from typing import Any, Literal

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.business import Business
from app.config import PROJECT_ROOT, Settings, load_settings
from app.storage import MessageNotFoundError, MessageRepository
from app.triage import ClaudeTriager, IncomingMessage, RuleTriager, TriageError

STATIC_DIR = PROJECT_ROOT / "app" / "static"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class MessageUpdate(BaseModel):
    status: Literal["pending_review", "approved", "archived"] | None = None
    reply_draft: str | None = Field(default=None, max_length=5000)


def create_app(settings: Settings | None = None, claude_client: Any | None = None) -> FastAPI:
    settings = settings or load_settings()
    business = Business.from_file(settings.data_dir / "business.json")
    repository = MessageRepository(settings.database_path)
    if settings.use_claude or claude_client is not None:
        triager = ClaudeTriager(business, settings.model, settings.effort, claude_client)
    else:
        triager = RuleTriager(business)

    app = FastAPI(title=f"{business.name} — AI inbox", docs_url="/api/docs")
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    def ingest(message: IncomingMessage) -> dict:
        try:
            result = triager.triage(message)
            return repository.add(message, result, triager.name)
        except TriageError as error:
            # Never lose a customer message: keep it, flagged for a person.
            return repository.add(message, None, triager.name, error=str(error))

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "mode": triager.name}

    @app.get("/api/business")
    def business_info() -> dict:
        return {"name": business.name, "categories": business.categories, "mode": triager.name}

    @app.post("/api/messages", status_code=201)
    def receive_message(message: IncomingMessage, x_ingest_token: str | None = Header(default=None)) -> dict:
        """Webhook for web forms, email forwarders or automation tools (n8n, Make, Zapier)."""
        if settings.ingest_token and not (
            x_ingest_token and secrets.compare_digest(x_ingest_token, settings.ingest_token)
        ):
            raise HTTPException(status_code=401, detail="Invalid ingest token.")
        return ingest(message)

    @app.post("/api/demo/load-samples")
    def load_samples() -> dict:
        """Replace the inbox with the sample messages so the dashboard can be tried right away."""
        samples = json.loads((settings.data_dir / "sample_messages.json").read_text(encoding="utf-8"))
        repository.clear()
        processed = [ingest(IncomingMessage(**sample)) for sample in samples]
        return {"loaded": len(processed)}

    @app.get("/api/messages")
    def list_messages(category: str | None = Query(default=None), status: str | None = Query(default=None)) -> dict:
        return {"messages": repository.list(category, status), "stats": repository.stats()}

    @app.patch("/api/messages/{message_id}")
    def update_message(message_id: int, update: MessageUpdate) -> dict:
        try:
            return repository.update(message_id, update.status, update.reply_draft)
        except MessageNotFoundError as error:
            raise HTTPException(status_code=404, detail="Message not found.") from error

    @app.get("/api/export.csv")
    def export_csv() -> Response:
        # UTF-8 BOM so Excel opens accents correctly.
        return Response(
            content="﻿" + repository.export_csv(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=inbox.csv"},
        )

    return app


app = create_app()
