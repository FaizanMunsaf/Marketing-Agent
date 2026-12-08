"""Wires MCP tools + LLM + SQLite checkpointer into the orchestrator graph and
offers helpers to run, stream and resume it."""
import json
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any, AsyncIterator

from langchain_core.tools import BaseTool
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from config.settings import Settings
from ds.agent.mcp_client import ToolRunner, open_mcp_tools
from ds.graph.orchestrator import build_orchestrator
from ds.llm.factory import get_llm


@dataclass
class AgentRuntime:
    graph: Any
    tools: dict[str, BaseTool]

    @classmethod
    async def start(cls, settings: Settings, stack: AsyncExitStack) -> "AgentRuntime":
        tools = await open_mcp_tools(settings, stack)
        checkpointer = await stack.enter_async_context(
            AsyncSqliteSaver.from_conn_string(settings.checkpoint_db)
        )
        runner = ToolRunner(tools, settings.max_tool_retries, settings.tool_retry_backoff)
        graph = build_orchestrator(runner, get_llm(), settings, checkpointer=checkpointer)
        return cls(graph=graph, tools=tools)


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


async def run_report(graph, thread_id: str) -> dict:
    """Current status of a run, read from the checkpointer."""
    snapshot = await graph.aget_state(_config(thread_id))
    values = snapshot.values or {}
    pending = [i.value for task in snapshot.tasks for i in task.interrupts]
    if not values:
        status = "not_found"
    elif pending:
        status = "awaiting_approval"
    elif snapshot.next:
        status = "paused"  # e.g. stopped by an error; can be resumed
    else:
        status = "completed"
    return {
        "thread_id": thread_id,
        "status": status,
        "pending_approval": pending[0] if pending else None,
        "summary": values.get("summary"),
        "queue": values.get("queue", []),
        "results": values.get("results", []),
        "errors": values.get("errors", []),
    }


def start_input(goal: str, max_leads: int | None) -> dict:
    state: dict = {"goal": goal}
    if max_leads:
        state["max_leads"] = max_leads
    return state


def resume_input(approved: bool, subject: str | None = None, body: str | None = None) -> Command:
    return Command(resume={"approved": approved, "subject": subject, "body": body})


async def run(graph, graph_input, thread_id: str) -> dict:
    await graph.ainvoke(graph_input, _config(thread_id))
    return await run_report(graph, thread_id)


def _slim(update: Any) -> Any:
    """Drop bulky page text from streamed updates."""
    if isinstance(update, dict):
        return {k: _slim(v) for k, v in update.items() if k != "content"}
    if isinstance(update, (list, tuple)):
        return [_slim(v) for v in update]
    if hasattr(update, "value") and type(update).__name__ == "Interrupt":
        return {"interrupt": _slim(update.value)}
    return update


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


async def stream_sse(graph, graph_input, thread_id: str) -> AsyncIterator[str]:
    """Server-sent events: one `update` per finished node, then `done` with the report."""
    yield _sse("start", {"thread_id": thread_id})
    try:
        async for chunk in graph.astream(graph_input, _config(thread_id), stream_mode="updates"):
            for node, update in chunk.items():
                yield _sse("update", {"node": node, "data": _slim(update)})
    except Exception as e:  # report instead of cutting the stream silently
        yield _sse("error", {"error": str(e)})
    yield _sse("done", await run_report(graph, thread_id))
