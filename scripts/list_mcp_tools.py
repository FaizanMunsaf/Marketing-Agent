"""Connect to the MCP tool server with the official `mcp` client and list its tools.

    python scripts/list_mcp_tools.py                            # spawns the server over stdio
    python scripts/list_mcp_tools.py --url http://localhost:8001/mcp
"""
import argparse
import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamablehttp_client

ROOT = Path(__file__).resolve().parents[1]


async def list_tools(session: ClientSession) -> None:
    await session.initialize()
    tools = (await session.list_tools()).tools
    print(f"{len(tools)} tools:")
    for tool in tools:
        params = ", ".join(tool.inputSchema.get("properties", {}))
        print(f"  {tool.name}({params}) - {tool.description.splitlines()[0]}")
    result = await session.call_tool("find_emails", {"content": "Write to hello@example.com"})
    print("find_emails ->", result.structuredContent)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="streamable-HTTP endpoint; default is stdio")
    args = parser.parse_args()

    if args.url:
        async with streamablehttp_client(args.url) as (read, write, _):
            async with ClientSession(read, write) as session:
                await list_tools(session)
    else:
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "mcp_server.server"], cwd=str(ROOT))
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await list_tools(session)


if __name__ == "__main__":
    asyncio.run(main())
