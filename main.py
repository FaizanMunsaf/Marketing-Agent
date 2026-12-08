import asyncio
import logging
import warnings
from contextlib import AsyncExitStack, asynccontextmanager

try:
    from langchain_core._api.deprecation import LangChainPendingDeprecationWarning

    warnings.filterwarnings("ignore", category=LangChainPendingDeprecationWarning)
except Exception:
    pass

from fastapi import FastAPI

from api.agent import router as agent_router
from api.lead import router as lead_router
from api.runs import router as runs_router
from config.connection import init_db
from config.settings import settings
from ds.agent.runtime import AgentRuntime

log = logging.getLogger("marketing-agent")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Connect to the MCP tool server once and keep the session for the app's lifetime."""
    async with AsyncExitStack() as stack:
        app.state.runtime = None
        for attempt in range(1, settings.mcp_connect_attempts + 1):
            try:
                app.state.runtime = await AgentRuntime.start(settings, stack)
                log.warning("MCP tools loaded: %s", ", ".join(sorted(app.state.runtime.tools)))
                break
            except Exception as e:  # legacy endpoints keep working without the MCP server
                log.error("MCP tool server not reachable (attempt %d): %s", attempt, e)
                if attempt < settings.mcp_connect_attempts:
                    await asyncio.sleep(settings.mcp_connect_delay)
        yield


init_db()
app = FastAPI(title="Marketing Agent", lifespan=lifespan)
app.include_router(runs_router)
app.include_router(agent_router)
app.include_router(lead_router)


@app.get("/health")
def health():
    return {"status": "ok", "agent_ready": getattr(app.state, "runtime", None) is not None}
