"""FastAPI /runs endpoints: JSON run, approval resume, and SSE streaming."""
import json

import httpx

from ds.agent.runtime import AgentRuntime
from main import app
from tests.test_graph import build, mcp_tools


def sse_events(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


async def test_runs_api_stream_and_resume(fake_web, fake_llm):
    async with mcp_tools() as tools:
        app.state.runtime = AgentRuntime(graph=build(tools), tools=tools)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            listed = (await client.get("/runs/tools")).json()
            assert "send_email" in {t["name"] for t in listed}

            resp = await client.post("/runs/stream", json={"goal": "https://acme-skin.example"})
            assert resp.headers["content-type"].startswith("text/event-stream")
            events = sse_events(resp.text)
            nodes = [data["node"] for kind, data in events if kind == "update"]
            assert nodes[:4] == ["plan", "research", "supervisor", "scrape"]
            assert "__interrupt__" in nodes
            kind, report = events[-1]
            assert kind == "done" and report["status"] == "awaiting_approval"

            thread_id = report["thread_id"]
            resumed = (await client.post(f"/runs/{thread_id}/resume", json={"approved": True})).json()
            assert resumed["status"] == "completed"
            assert resumed["results"][0]["outcome"] == "email_drafted"

            again = await client.post(f"/runs/{thread_id}/resume", json={"approved": True})
            assert again.status_code == 409
            assert (await client.get("/runs/unknown-id")).status_code == 404
    app.state.runtime = None


async def test_runs_api_503_without_mcp_server():
    app.state.runtime = None
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post("/runs", json={"goal": "x"})).status_code == 503
        assert (await client.get("/health")).json() == {"status": "ok", "agent_ready": False}
