"""HTTP API for the orchestrated (MCP-backed) lead-generation agent."""
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ds.agent.runtime import (
    AgentRuntime, resume_input, run, run_report, start_input, stream_sse,
)

router = APIRouter(prefix="/runs", tags=["Orchestrated agent"])


class RunRequest(BaseModel):
    goal: str = Field(description="What leads to find, or URLs to process.",
                      examples=["Find UK Shopify skincare brands that could use AI customer support"])
    max_leads: int | None = Field(None, ge=1, le=50)
    thread_id: str | None = Field(None, description="Reuse to continue a conversation thread.")


class ResumeRequest(BaseModel):
    approved: bool
    subject: str | None = Field(None, description="Optional edited subject.")
    body: str | None = Field(None, description="Optional edited body.")


def _runtime(request: Request) -> AgentRuntime:
    runtime = getattr(request.app.state, "runtime", None)
    if runtime is None:
        raise HTTPException(503, "Agent not ready: MCP tool server unavailable (see API logs).")
    return runtime


async def _require_paused(runtime: AgentRuntime, thread_id: str) -> None:
    report = await run_report(runtime.graph, thread_id)
    if report["status"] == "not_found":
        raise HTTPException(404, f"unknown run {thread_id}")
    if report["status"] != "awaiting_approval":
        raise HTTPException(409, f"run {thread_id} is {report['status']}, nothing to resume")


def _sse_response(generator) -> StreamingResponse:
    return StreamingResponse(generator, media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@router.get("/tools")
def list_tools(request: Request):
    """Tools discovered from the MCP server at startup."""
    return [{"name": t.name, "description": t.description} for t in _runtime(request).tools.values()]


@router.post("")
async def start_run(req: RunRequest, request: Request):
    """Run until finished or until an email needs approval."""
    runtime = _runtime(request)
    thread_id = req.thread_id or str(uuid.uuid4())
    return await run(runtime.graph, start_input(req.goal, req.max_leads), thread_id)


@router.post("/stream")
async def start_run_stream(req: RunRequest, request: Request):
    """Same as POST /runs but streams each node's update as server-sent events."""
    runtime = _runtime(request)
    thread_id = req.thread_id or str(uuid.uuid4())
    return _sse_response(stream_sse(runtime.graph, start_input(req.goal, req.max_leads), thread_id))


@router.get("/{thread_id}")
async def get_run(thread_id: str, request: Request):
    report = await run_report(_runtime(request).graph, thread_id)
    if report["status"] == "not_found":
        raise HTTPException(404, f"unknown run {thread_id}")
    return report


@router.post("/{thread_id}/resume")
async def resume_run(thread_id: str, req: ResumeRequest, request: Request):
    """Approve or reject the pending email and continue the run."""
    runtime = _runtime(request)
    await _require_paused(runtime, thread_id)
    return await run(runtime.graph, resume_input(req.approved, req.subject, req.body), thread_id)


@router.post("/{thread_id}/resume/stream")
async def resume_run_stream(thread_id: str, req: ResumeRequest, request: Request):
    runtime = _runtime(request)
    await _require_paused(runtime, thread_id)
    return _sse_response(
        stream_sse(runtime.graph, resume_input(req.approved, req.subject, req.body), thread_id)
    )
