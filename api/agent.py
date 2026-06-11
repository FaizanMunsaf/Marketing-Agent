from fastapi import APIRouter
from api.services.agent import run_agent
from schemas.scrape_agent_schema import AgentRequest, AgentResponse
from api.services.lead import run_agent_api

router = APIRouter(prefix="/agents", tags=["Agents"])

@router.post("/run")
def run(lead_id: str):
    result = run_agent(lead_id)
    return result

@router.post("/run-lead-agent",  response_model=AgentResponse)
def run_lead_agent(req: AgentRequest):
    result = run_agent_api(req.goal)
    return result
