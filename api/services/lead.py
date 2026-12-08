from repositories.lead import create_lead
from schemas.scrape_agent_schema import AgentRequest
from utils.extract_email import extract_emails, get_best_email
from ds.scrape.scrape_site import scrape_site
from ds.extractor.lead import lead_extractor
from ds.graph.scrape_build import build_agent

def process_url(url: str):
    page = scrape_site(url)
    html = page.get("html") or ""

    llm_data = lead_extractor(page.get("text") or html)
    emails = extract_emails(html)

    email = get_best_email(
        llm_data.email,
        emails
    )

    lead = {
        "company": llm_data.company,
        "website": url,
        "email": email,
        "raw_data": html,
        "score": 80
    }

    return create_lead(lead)


agent = build_agent()

def run_agent_api(goal: str):
    initial_state = {
        "goal": goal,
        "memory": [],
        "steps": 0,
        "tool_result": None,
        "error": None,
        "current_task": None,
        "lead_data": {},
    }

    result = agent.invoke(initial_state)

    lead = None
    if result.get("lead_data"):
        lead = create_lead(result["lead_data"])

    return {
        "status": "completed",
        "saved": bool(lead),
        "lead": result.get("lead_data"),
        "memory": result.get("memory", []),
        "error": result.get("error"),
    }
