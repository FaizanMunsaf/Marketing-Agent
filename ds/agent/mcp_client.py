"""Connect the agent to the MCP tool server and call its tools safely.

Tools are discovered at startup (list_tools), never hard-coded: whatever the
server exposes becomes available to the graph by name.
"""
import asyncio
import json
import shlex
import sys
import uuid
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

from config.settings import Settings

SERVER_NAME = "marketing"
REPO_ROOT = Path(__file__).resolve().parents[2]


class ToolCallError(RuntimeError):
    """A tool still failed after all retries."""


def mcp_connections(settings: Settings) -> dict[str, dict]:
    """Streamable HTTP when MCP_SERVER_URL is set, otherwise spawn the server over stdio."""
    if settings.mcp_server_url:
        return {SERVER_NAME: {"transport": "streamable_http", "url": settings.mcp_server_url}}
    return {
        SERVER_NAME: {
            "transport": "stdio",
            "command": settings.mcp_server_command or sys.executable,
            "args": shlex.split(settings.mcp_server_args),
            "cwd": str(REPO_ROOT),
        }
    }


async def open_mcp_tools(settings: Settings, stack: AsyncExitStack) -> dict[str, BaseTool]:
    """Open one long-lived MCP session (closed with `stack`) and load its tools."""
    client = MultiServerMCPClient(mcp_connections(settings))
    session = await stack.enter_async_context(client.session(SERVER_NAME))
    tools = await load_mcp_tools(session)
    return {tool.name: tool for tool in tools}


def _parse_tool_message(msg: ToolMessage) -> Any:
    """Prefer the MCP structured result; fall back to JSON in the text content."""
    artifact = getattr(msg, "artifact", None)
    structured = artifact.get("structured_content") if isinstance(artifact, dict) else None
    if structured is not None:
        # FastMCP wraps non-object results (e.g. lists) as {"result": ...}
        if set(structured) == {"result"}:
            return structured["result"]
        return structured

    content = msg.content
    if isinstance(content, list):
        content = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    try:
        return json.loads(content)
    except (TypeError, json.JSONDecodeError):
        return content


class ToolRunner:
    """Calls MCP tools by name with a retry cap and exponential backoff."""

    def __init__(self, tools: dict[str, BaseTool], max_retries: int = 2, backoff: float = 0.5):
        self.tools = tools
        self.max_retries = max_retries
        self.backoff = backoff

    @property
    def names(self) -> list[str]:
        return sorted(self.tools)

    async def call(self, name: str, **args: Any) -> Any:
        tool = self.tools.get(name)
        if tool is None:
            raise ToolCallError(f"tool '{name}' is not offered by the MCP server (have: {self.names})")

        last_error = ""
        for attempt in range(self.max_retries + 1):
            try:
                msg = await tool.ainvoke(
                    {"type": "tool_call", "id": str(uuid.uuid4()), "name": name, "args": args}
                )
                if getattr(msg, "status", "success") == "error":
                    raise RuntimeError(str(msg.content))
                return _parse_tool_message(msg)
            except Exception as e:  # noqa: BLE001 - any failure is retried, then reported
                last_error = str(e)
                if attempt < self.max_retries:
                    await asyncio.sleep(self.backoff * (2 ** attempt))

        raise ToolCallError(f"{name} failed after {self.max_retries + 1} attempts: {last_error}")
