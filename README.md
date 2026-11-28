# AI Inbox Triage

[![CI](https://github.com/jhon-avila135/ai-inbox-triage/actions/workflows/ci.yml/badge.svg)](https://github.com/jhon-avila135/ai-inbox-triage/actions/workflows/ci.yml)

An AI inbox for small businesses. Every customer message (email, web form, WhatsApp) is classified, prioritized and answered with a draft reply based on the business's own policies. A person reviews, edits and approves each reply in a dashboard, so nothing reaches a customer without a human check.

![Review dashboard](docs/screenshot.png)

## The problem it solves

A small online store gets dozens of messages a day: "where is my order", returns, product questions, wholesale quotes, complaints and spam, all mixed together. Someone has to read each one, decide who handles it and write the same answers again and again. This tool does the first pass:

- **Classifies** each message: order status, return or refund, product question, sales lead, complaint or other.
- **Prioritizes**: duplicate charges, damaged orders and legal threats go to the top as urgent.
- **Extracts** the order number, what the customer wants, their language and sentiment.
- **Routes** it to the right team (logistics, after-sales, sales, support).
- **Drafts a reply** in the customer's language that only uses the store's policies (shipping times, return window, wholesale terms).
- **Flags for a person** anything involving payments, legal threats or cases the policies do not cover.

The dashboard shows pending, urgent and sales-lead counts, filters by category, and exports everything to CSV (opens correctly in Excel).

## How it works

```
Web form / email forwarder / n8n / Make / Zapier
        │  POST /api/messages
        ▼
  ClaudeTriager ──► Claude API: one request, structured output (Pydantic model)
        │
        ▼
  apply_business_rules  (order number from the text, escalation, team routing)
        │
        ▼
  SQLite ──► Review dashboard: edit, approve, archive, export CSV
```

1. A message arrives at the webhook. It can come from a website form, an email forwarding rule or any automation tool.
2. `ClaudeTriager` sends one request with a cached system prompt (categories, urgency rules, policies) and asks for **structured output** validated against the `TriageResult` Pydantic model, so the answer is always well-formed.
3. `apply_business_rules` applies the rules that must never depend on the model: the order number is taken from the text itself (a guessed number is dropped), escalations are always urgent, and routing to a team comes from a fixed table.
4. If the AI fails or declines, the message is **still saved**, marked urgent and "needs a person". No customer message is ever lost.

Design decisions:

- **Human in the loop.** The tool drafts; people approve. Replies are never sent automatically.
- **Prompt-injection aware.** The customer text is wrapped as data and the model is told to ignore instructions inside it.
- **Refusal fallback.** With models that support it, a declined request is retried on a fallback model in the same call.
- **Free demo mode.** Without an API key, a keyword-based triager with the same output shape runs, so anyone can try the dashboard.

## Run it

Requirements: Python 3.11+ (or Docker).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # optional: add ANTHROPIC_API_KEY to use Claude
uvicorn app.main:app --reload --env-file .env
```

Open http://localhost:8000 and click **Cargar mensajes de ejemplo** to fill the inbox with ten realistic messages, or **Probar un mensaje** to write your own.

With Docker:

```bash
docker build -t ai-inbox-triage .
docker run -p 8000:8000 --env-file .env -v inbox-data:/app/storage ai-inbox-triage
```

Send a message from any tool:

```bash
curl -X POST http://localhost:8000/api/messages \
  -H "Content-Type: application/json" \
  -d '{"channel": "web_form", "sender_name": "Ana", "body": "Quiero devolver el pedido TV-10399"}'
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | empty | Enables Claude. Without it the demo triager runs. |
| `CLAUDE_MODEL` | `claude-opus-5-5` | Model id. `claude-haiku-5-5` is the low-cost option for high volume. |
| `CLAUDE_EFFORT` | `low` | `low`, `medium`, `high`, `xhigh` or `max`. |
| `DEMO_MODE` | `false` | Forces the demo triager even when a key is set. |
| `INGEST_TOKEN` | empty | When set, `POST /api/messages` requires the `X-Ingest-Token` header. |
| `DATABASE_PATH` | `inbox.db` | SQLite file. |

## Adapt it to another business

Everything specific to the store is in `data/business.json`: name, reply signature, policies and category descriptions. Change it and restart. The order number format is in `app/triage.py` (`ORDER_NUMBER`) and the team for each category in `app/business.py` (`TEAM_BY_CATEGORY`).

For production, put the dashboard behind your login or a reverse proxy with authentication; this demo leaves it open so it can be tried.

## API

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/messages` | Receive and triage a message (webhook). |
| `GET` | `/api/messages` | List messages, urgent first. Filters: `category`, `status`. Includes counters. |
| `PATCH` | `/api/messages/{id}` | Change `status` (`pending_review`, `approved`, `archived`) or `reply_draft`. |
| `GET` | `/api/export.csv` | Export every message. |
| `POST` | `/api/demo/load-samples` | Replace the inbox with the sample messages. |
| `GET` | `/health` | Health check. |

Interactive docs at `/api/docs`.

## Tests

```bash
pytest -q
ruff check . && ruff format --check .
```

The suite covers the business rules, the Claude request (with a fake client, so no key and no cost), refusals and API errors, the demo triager on the sample inbox, and the HTTP API including the webhook token and CSV export. CI runs lint, tests and a Docker build with a smoke test on every push.

## Project layout

```
app/
  main.py        HTTP API and webhook
  triage.py      Claude triager, demo triager and business rules
  storage.py     SQLite storage, stats and CSV export
  business.py    Business profile and team routing
  config.py      Settings from environment variables
  static/        Review dashboard (HTML, CSS, JavaScript)
data/            Business profile and sample messages
tests/           pytest suite
```

## License

MIT — see [LICENSE](LICENSE).
