from typing import Optional, TypedDict, Any

from pydantic import BaseModel

# schemas/scrape_agent_schema.py

class AgentState(TypedDict, total=False):
    goal: str
    current_task: dict[str, Any]
    tool_result: Any
    error: Optional[str]
    memory: list
    steps: int
    lead_data: dict[str, Any]

class AgentRequest(BaseModel):
    goal: str

class AgentResponse(BaseModel):
    status: str
    saved: bool
    lead: Optional[dict[str, Any]] = None
    memory: list
    error: Optional[str] = None

