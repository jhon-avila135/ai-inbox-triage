"""SQLite storage for messages and their triage results."""

import csv
import io
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

from app.business import TEAM_BY_CATEGORY
from app.triage import IncomingMessage, TriageResult

STATUSES = ("pending_review", "approved", "archived")

COLUMNS = (
    "id, received_at, channel, sender_name, sender_contact, subject, body, category, urgency, sentiment, "
    "language, summary, order_number, requested_action, needs_human, team, reply_draft, status, triaged_by, error"
)


class MessageNotFoundError(LookupError):
    pass


class MessageRepository:
    def __init__(self, database_path: Path):
        self._database_path = database_path
        self._lock = threading.Lock()
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    received_at TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    sender_name TEXT NOT NULL,
                    sender_contact TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    category TEXT,
                    urgency TEXT,
                    sentiment TEXT,
                    language TEXT,
                    summary TEXT,
                    order_number TEXT,
                    requested_action TEXT,
                    needs_human INTEGER NOT NULL DEFAULT 1,
                    team TEXT,
                    reply_draft TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending_review',
                    triaged_by TEXT,
                    error TEXT
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def add(self, message: IncomingMessage, result: TriageResult | None, triaged_by: str, error: str = "") -> dict:
        """Store a message. Without a result it is kept for a person to triage by hand."""
        received_at = datetime.now(UTC).isoformat(timespec="seconds")
        triage_values = (
            (
                result.category,
                result.urgency,
                result.sentiment,
                result.language,
                result.summary,
                result.order_number,
                result.requested_action,
                int(result.needs_human),
                TEAM_BY_CATEGORY[result.category],
                result.reply_draft,
            )
            if result
            else (None, "high", None, None, "No se pudo clasificar automáticamente.", "", "", 1, None, "")
        )
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                f"INSERT INTO messages ({COLUMNS.split(', ', 1)[1]}) "
                f"VALUES ({', '.join('?' * 16)}, 'pending_review', ?, ?)",
                (
                    received_at,
                    message.channel,
                    message.sender_name,
                    message.sender_contact,
                    message.subject,
                    message.body,
                    *triage_values,
                    triaged_by,
                    error,
                ),
            )
            return self.get(cursor.lastrowid, connection)

    def get(self, message_id: int, connection: sqlite3.Connection | None = None) -> dict:
        connection = connection or self._connect()
        row = connection.execute(f"SELECT {COLUMNS} FROM messages WHERE id = ?", (message_id,)).fetchone()
        if row is None:
            raise MessageNotFoundError(message_id)
        return _to_dict(row)

    def list(self, category: str | None = None, status: str | None = None) -> list[dict]:
        conditions, params = [], []
        if category:
            conditions.append("category = ?")
            params.append(category)
        if status:
            conditions.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        # Most urgent first, then newest.
        order = "CASE urgency WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, id DESC"
        with self._connect() as connection:
            rows = connection.execute(f"SELECT {COLUMNS} FROM messages {where} ORDER BY {order}", params).fetchall()
        return [_to_dict(row) for row in rows]

    def update(self, message_id: int, status: str | None = None, reply_draft: str | None = None) -> dict:
        if status is not None and status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        with self._lock, self._connect() as connection:
            current = self.get(message_id, connection)
            connection.execute(
                "UPDATE messages SET status = ?, reply_draft = ? WHERE id = ?",
                (
                    status or current["status"],
                    current["reply_draft"] if reply_draft is None else reply_draft,
                    message_id,
                ),
            )
            return self.get(message_id, connection)

    def stats(self) -> dict:
        with self._connect() as connection:
            total = connection.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            pending = connection.execute("SELECT COUNT(*) FROM messages WHERE status = 'pending_review'").fetchone()[0]
            urgent = connection.execute(
                "SELECT COUNT(*) FROM messages WHERE urgency = 'high' AND status = 'pending_review'"
            ).fetchone()[0]
            leads = connection.execute("SELECT COUNT(*) FROM messages WHERE category = 'sales_lead'").fetchone()[0]
            by_category = dict(
                connection.execute("SELECT COALESCE(category, 'unclassified'), COUNT(*) FROM messages GROUP BY 1")
            )
        return {"total": total, "pending": pending, "urgent": urgent, "sales_leads": leads, "by_category": by_category}

    def export_csv(self) -> str:
        rows = self.list()
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=[name.strip() for name in COLUMNS.split(",")])
        writer.writeheader()
        writer.writerows(rows)
        return buffer.getvalue()

    def clear(self) -> None:
        with self._lock, self._connect() as connection:
            connection.execute("DELETE FROM messages")


def _to_dict(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["needs_human"] = bool(data["needs_human"])
    return data
