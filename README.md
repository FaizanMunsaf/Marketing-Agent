# Marketing Agent

A LangGraph lead-generation agent whose tools live behind an MCP server: it finds company websites, reads them, scores the fit, drafts a cold email, waits for a human to approve it, and saves the lead. It runs on local models through Ollama.

**Project status:** personal project. It runs end to end on a laptop with Ollama, but it has not been used for real outreach campaigns. Email sending is a dry run unless you turn it on.

## What it does

- **MCP tool server** (`mcp_server/server.py`), built with the official `mcp` Python SDK (FastMCP). It exposes 10 typed tools with input and output JSON schemas, over **stdio** or **streamable HTTP**. Any MCP client can use it, including Claude Desktop.
- **LangGraph supervisor agent** (`ds/graph/orchestrator.py`). It does not hard-code any tools: at startup it finds them on the MCP server through `langchain-mcp-adapters`. A supervisor node decides which step runs next from each lead's stage and score.
- **Human approval**: the graph pauses with `interrupt()` before any email is sent. You approve, reject or edit the email through the API.
- **Resumable runs**: run state is saved after every step by a SQLite checkpointer (`AsyncSqliteSaver`). A run that is waiting for approval survives an API restart.
- **Retries and error handling** for every tool call: a capped number of retries with exponential backoff. If a lead keeps failing, it is marked `failed` and the run moves on to the next one.
- **Streaming**: an SSE endpoint sends one event each time a graph node finishes.

## Architecture

```mermaid
flowchart LR
    U[Client / curl] -->|REST + SSE| API[FastAPI<br/>main.py, api/runs.py]
    API --> G[LangGraph supervisor graph<br/>ds/graph/orchestrator.py]
    G -->|plan queries| LLM1[Ollama<br/>planner model]
    G --> C[MCP client<br/>langchain-mcp-adapters<br/>ds/agent/mcp_client.py]
    G <--> CP[(SQLite checkpointer<br/>checkpoints.sqlite)]
    C -->|stdio or streamable HTTP| S[MCP tool server<br/>mcp_server/server.py]
    S --> T1[SerpAPI search]
    S --> T2[Scraper<br/>Playwright / httpx]
    S --> T3[Ollama<br/>extract, score, draft]
    S --> T4[(SQLite leads<br/>agent.db)]
    S --> T5[Resend email<br/>dry run by default]
    CD[Claude Desktop or any MCP client] -.-> S
```

## Graph flow

```mermaid
flowchart TD
    START --> plan --> research --> supervisor
    supervisor -->|stage new| scrape
    supervisor -->|scraped| extract
    supervisor -->|extracted| score
    supervisor -->|score >= threshold and email found| draft
    supervisor -->|score below threshold or no email| save
    supervisor -->|drafted| approval
    approval -. "interrupt: wait for human" .-> approval
    supervisor -->|approved| send
    supervisor -->|rejected or sent| save
    supervisor -->|queue empty| finish --> END
    scrape & extract & score & draft & approval & send & save --> supervisor
```

| Node | What it does | MCP tool(s) |
|---|---|---|
| `plan` | Uses the URLs in the goal if there are any. Otherwise the LLM writes up to 3 search queries (falls back to the raw goal) | none (LLM) |
| `research` | Fills the URL queue, capped at `max_leads` | `search_web` |
| `supervisor` | Plain Python router: takes the next URL, routes by stage and score, records finished leads, stops at `MAX_GRAPH_STEPS` | none |
| `scrape` | Loads the page and returns its readable text and emails | `scrape_website` |
| `extract` | Gets the company, description and best contact email | `extract_lead`, `find_emails` |
| `score` | Scores 0-100, with pain points and opportunities | `score_lead` |
| `draft` | Writes the cold email | `draft_cold_email` |
| `approval` | `interrupt()` with the draft. The resume value is `{approved, subject?, body?}`. Skipped if `REQUIRE_APPROVAL=false` | none |
| `send` | Sends the email (a dry run unless enabled on the server) | `send_email` |
| `save` | Stores the lead with an outcome: `email_drafted`, `emailed`, `rejected`, `low_score` or `no_email` | `save_lead` |

The typed state is in `ds/graph/state.py`: `OrchestratorState` holds the queue, the current `LeadWork`, and the `results` and `errors` lists (both append-only).

## MCP tools

| Tool | Inputs | Returns | Uses |
|---|---|---|---|
| `search_web` | `query`, `num_results` (1-20) | `{query, urls[]}` | SerpAPI |
| `scrape_website` | `url`, `max_chars` | `{url, success, title, text, emails[]}` | Playwright, falling back to httpx |
| `extract_lead` | `content`, `url` | `{company, website, email, description}` | Ollama |
| `find_emails` | `content`, `website?` | `{emails[], best}` | regex, no LLM |
| `score_lead` | `company`, `content` | `{score, pain_points[], opportunities[]}` | Ollama |
| `draft_cold_email` | `company`, `pain_points[]`, `opportunities[]` | `{subject, body, followups[]}` | Ollama |
| `save_lead` | `company`, `website`, `email?`, `score`, `status`, `notes?` | lead record with `id` | SQLite |
| `get_lead` | `lead_id` | lead record | SQLite |
| `list_leads` | `limit` | lead records | SQLite |
| `send_email` | `to`, `subject`, `body` | `{status: dry_run or sent, to, subject, provider_id}` | Resend |

`send_email` only sends when the **server** has `SEND_EMAILS_ENABLED=true` and a `RESEND_API_KEY`. If `EMAIL_REDIRECT_TO` is set, every real send goes to that address instead.

## Run locally

You need Python 3.12 and [Ollama](https://ollama.com) with the models pulled (`ollama pull qwen3:4b`, `ollama pull llama3.2:latest`). Any other Ollama model can be set with `OLLAMA_MODEL_NAME` / `OLLAMA_EMAIL_MODEL_NAME`.

```bash
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -r requirements.txt
playwright install chromium         # optional; without it, scraping uses plain HTTP
cp .env.example .env                # add SERP_API_KEY for keyword search

# Option A: one process. The API starts the MCP server itself over stdio.
uvicorn main:app --port 8000

# Option B: two processes over streamable HTTP
python -m mcp_server.server --transport streamable-http --port 8001
MCP_SERVER_URL=http://127.0.0.1:8001/mcp uvicorn main:app --port 8000
```

Check the tool server on its own with the official MCP client:

```bash
python scripts/list_mcp_tools.py                               # stdio
python scripts/list_mcp_tools.py --url http://127.0.0.1:8001/mcp
```

Run the tests (they need no network and no Ollama; the LLM and the web are faked):

```bash
pytest -q
```

## Run with Docker

```bash
docker compose up --build
docker compose exec ollama ollama pull qwen3:4b
docker compose exec ollama ollama pull llama3.2:latest
curl localhost:8000/health
```

Compose runs three services: `ollama`, `mcp-server` (streamable HTTP on port 8001) and `api` (port 8000, connects to `http://mcp-server:8001/mcp`). Leads and checkpoints are kept in the `data` volume. To get Playwright's Chromium in the image, build with `--build-arg INSTALL_PLAYWRIGHT=true`.

## API

| Method and path | Purpose |
|---|---|
| `POST /runs` | Start a run. Returns when it finishes or pauses for approval |
| `POST /runs/stream` | Same, as server-sent events (`start`, then `update` per node, then `done`) |
| `GET /runs/{thread_id}` | Run status from the checkpointer |
| `POST /runs/{thread_id}/resume` | Approve or reject the pending email (with optional edits) and continue |
| `POST /runs/{thread_id}/resume/stream` | Same, streamed |
| `GET /runs/tools` | The tools found on the MCP server |
| `GET /health` | Liveness, and whether the MCP tools loaded |
| `POST /agents/run`, `POST /agents/run-lead-agent`, `GET /leads/`, `POST /leads/generate-leads` | Earlier endpoints, kept as they were (they call the tools in-process, not through MCP) |

### Example

This is a real run against a local test page, with `qwen3.5:4b` on Ollama:

```bash
curl -X POST localhost:8000/runs -H 'content-type: application/json' \
  -d '{"goal": "Check http://127.0.0.1:8099/", "thread_id": "demo-1"}'
```

```json
{
  "thread_id": "demo-1",
  "status": "awaiting_approval",
  "pending_approval": {
    "type": "approve_email",
    "url": "http://127.0.0.1:8099/",
    "company": "Glow Botanics",
    "to": "hello@glowbotanics.test",
    "score": 95,
    "subject": "Order tracking speed at Glow Botanics",
    "body": "Hi [Name],\n\nI know how frustrating it is when customers wait 2-3 days ..."
  },
  "results": [],
  "errors": []
}
```

```bash
curl -X POST localhost:8000/runs/demo-1/resume -H 'content-type: application/json' \
  -d '{"approved": true, "body": "Hi Glow Botanics team, ..."}'
```

```json
{
  "thread_id": "demo-1",
  "status": "completed",
  "summary": "1 URL(s): 1 email_drafted",
  "results": [{"url": "http://127.0.0.1:8099/", "company": "Glow Botanics",
               "email": "hello@glowbotanics.test", "score": 95,
               "outcome": "email_drafted", "lead_id": "9efd6ba2-...", "error": null}],
  "errors": []
}
```

The outcome is `email_drafted` because sending was a dry run. Streaming the same run (`POST /runs/stream`) gives events like:

```
event: update
data: {"node": "supervisor", "data": {"steps": 4, "next": "draft"}}
```

## Use the tool server from other MCP clients

Claude Desktop (`claude_desktop_config.json`), over stdio:

```json
{
  "mcpServers": {
    "marketing-agent": {
      "command": "/path/to/Marketing-Agent/.venv/bin/python",
      "args": ["-m", "mcp_server.server"],
      "cwd": "/path/to/Marketing-Agent",
      "env": { "SEND_EMAILS_ENABLED": "false" }
    }
  }
}
```

Some clients ignore `cwd`. If yours does, use `"command": "/bin/sh", "args": ["-c", "cd /path/to/Marketing-Agent && .venv/bin/python -m mcp_server.server"]`.

Clients that support streamable HTTP can connect to `http://localhost:8001/mcp`.

## Configuration

Every setting is in `.env.example`. It is read by `config/settings.py` (pydantic-settings). The main ones:

- `MCP_SERVER_URL`: empty means stdio (the API starts the server); set it to use HTTP.
- `LEAD_SCORE_THRESHOLD` (70): leads that score lower are saved without an email.
- `REQUIRE_APPROVAL` (true), `MAX_TOOL_RETRIES` (2), `MAX_LEADS_PER_RUN` (5).
- `SEND_EMAILS_ENABLED` (false), `EMAIL_REDIRECT_TO`.

## Project layout

```
mcp_server/server.py      MCP tool server (FastMCP), stdio + streamable HTTP
ds/agent/mcp_client.py    MCP connection, tool discovery, ToolRunner (retries)
ds/agent/runtime.py       wires tools + LLM + checkpointer; run / stream / resume helpers
ds/graph/orchestrator.py  supervisor graph
ds/graph/state.py         typed graph state
ds/graph/build.py, scrape_build.py   earlier graphs (lead_id pipeline, ReAct-style loop)
ds/extractor, ds/prompts  LLM calls and prompts used by the tools
ds/scrape                 SerpAPI search and the page scraper
api/                      FastAPI routers
tests/                    pytest: MCP tools, graph runs, API
scripts/                  list_mcp_tools.py, check_ollama.py
```

## Limitations

- Ollama is the only LLM provider wired in. Small local models can return invalid structured output; the tool call is then retried, and if it keeps failing the lead is marked `failed`.
- Keyword search needs a SerpAPI key. Without one, put URLs directly in the goal.
- The HTTP MCP server has no authentication. Keep it on localhost or on a private Docker network.
- One lead is processed at a time (no parallel fan-out).
