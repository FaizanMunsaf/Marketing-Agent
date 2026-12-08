"""End-to-end graph runs: LangGraph -> langchain-mcp-adapters -> MCP server (in memory),
with a fake planner LLM, fake web and a fake LLM behind the tools."""
from contextlib import asynccontextmanager

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_mcp_adapters.tools import load_mcp_tools
from langgraph.checkpoint.memory import InMemorySaver
from mcp.shared.memory import create_connected_server_and_client_session

import mcp_server.server as server
from config.settings import Settings
from ds.agent.mcp_client import ToolCallError, ToolRunner
from ds.agent.runtime import resume_input, run, start_input
from ds.graph.orchestrator import build_orchestrator, next_step_for

PLANNER_REPLY = '<think>hmm</think>{"queries": ["organic skincare shops"]}'


@asynccontextmanager
async def mcp_tools():
    """Real MCP tools over an in-memory client session.

    Used inside each test (not as a fixture) because anyio cancel scopes
    must be entered and exited in the same task.
    """
    async with create_connected_server_and_client_session(server.mcp) as session:
        tools = await load_mcp_tools(session)  # discovery, exactly as the app does it
        yield {t.name: t for t in tools}


def build(tools, **overrides):
    settings = Settings(max_tool_retries=1, tool_retry_backoff=0, max_leads_per_run=5, **overrides)
    runner = ToolRunner(tools, settings.max_tool_retries, settings.tool_retry_backoff)
    planner_llm = FakeListChatModel(responses=[PLANNER_REPLY])
    return build_orchestrator(runner, planner_llm, settings, checkpointer=InMemorySaver())


async def test_full_run_pauses_for_approval_then_finishes(fake_web, fake_llm, resend_calls):
    async with mcp_tools() as tools:
        graph = build(tools)

        first = await run(graph, start_input("Find organic skincare shops", None), "t1")
        assert fake_web["search"] == ["organic skincare shops"]  # planner output was used
        assert first["status"] == "awaiting_approval"
        pending = first["pending_approval"]
        assert (pending["company"], pending["to"], pending["score"]) == (
            "Acme Skin", "hello@acme-skin.example", 85)

        final = await run(graph, resume_input(True, subject="Edited subject"), "t1")

    assert final["status"] == "completed"
    outcomes = {r["url"]: r["outcome"] for r in final["results"]}
    assert outcomes == {
        "https://acme-skin.example": "email_drafted",  # approved, sent as a dry run
        "https://tiny-blog.example": "low_score",      # score 20 < 70: no email drafted
    }
    assert all(r["lead_id"] for r in final["results"])
    assert final["errors"] == []
    assert resend_calls == []  # nothing really sent
    assert sum(p.startswith("You are a top-performing") for p in fake_llm.prompts) == 1


async def test_rejected_email_is_not_sent(fake_web, fake_llm):
    async with mcp_tools() as tools:
        graph = build(tools)
        await run(graph, start_input("Check https://acme-skin.example", None), "t2")
        assert fake_web["search"] == []  # URL in the goal: no search needed
        final = await run(graph, resume_input(False), "t2")
    assert [r["outcome"] for r in final["results"]] == ["rejected"]


async def test_auto_approve_and_failed_scrape(fake_web, fake_llm):
    async with mcp_tools() as tools:
        graph = build(tools, require_approval=False)
        final = await run(
            graph, start_input("https://missing.example https://acme-skin.example", None), "t3")
    assert final["status"] == "completed"
    assert [(r["url"], r["outcome"]) for r in final["results"]] == [
        ("https://missing.example", "failed"),        # tool error after retries, run continues
        ("https://acme-skin.example", "email_drafted"),
    ]
    assert "missing.example" in final["errors"][0]


async def test_tool_runner_retries_then_succeeds(monkeypatch):
    attempts = []

    def flaky(query, num_results=10):
        attempts.append(query)
        if len(attempts) == 1:
            raise RuntimeError("temporary outage")
        return ["https://a.example"]

    monkeypatch.setattr(server, "get_urls", flaky)
    async with mcp_tools() as tools:
        runner = ToolRunner(tools, max_retries=2, backoff=0)
        result = await runner.call("search_web", query="q")
    assert result["urls"] == ["https://a.example"]
    assert len(attempts) == 2


async def test_tool_runner_gives_up_after_cap(monkeypatch):
    def broken(query, num_results=10):
        raise RuntimeError("down")

    monkeypatch.setattr(server, "get_urls", broken)
    async with mcp_tools() as tools:
        runner = ToolRunner(tools, max_retries=1, backoff=0)
        with pytest.raises(ToolCallError, match="2 attempts"):
            await runner.call("search_web", query="q")
        with pytest.raises(ToolCallError, match="not offered"):
            await runner.call("no_such_tool")


@pytest.mark.parametrize("lead,expected", [
    ({"stage": "new"}, "scrape"),
    ({"stage": "scraped"}, "extract"),
    ({"stage": "extracted"}, "score"),
    ({"stage": "scored", "score": 90, "email": "a@b.c"}, "draft"),
    ({"stage": "scored", "score": 90, "email": None}, "save"),
    ({"stage": "scored", "score": 10, "email": "a@b.c"}, "save"),
    ({"stage": "drafted"}, "approval"),
    ({"stage": "approved"}, "send"),
    ({"stage": "rejected"}, "save"),
    ({"stage": "sent"}, "save"),
])
def test_routing(lead, expected):
    assert next_step_for(lead, threshold=70) == expected
