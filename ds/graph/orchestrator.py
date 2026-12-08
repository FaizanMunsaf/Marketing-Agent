"""Supervisor-style LangGraph for lead generation.

    plan -> research -> supervisor <-> {scrape, extract, score, draft, approval, send, save}
                             |
                           finish

* plan:       LLM turns the goal into search queries (or uses URLs given in the goal).
* research:   search_web tool fills a queue of URLs.
* supervisor: plain-Python router. Picks the next URL and, from the current
              lead's stage and score, decides which worker runs next.
* workers:    each calls one MCP tool through ToolRunner (retries + error capture)
              and hands control back to the supervisor.
* approval:   interrupt() pauses the run before any email is sent; resume with
              {"approved": true/false, "subject"?: ..., "body"?: ...}.

Tools come from the MCP server at runtime; nothing here imports them directly.
"""
import json
import re
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from config.settings import Settings
from ds.agent.mcp_client import ToolCallError, ToolRunner
from ds.graph.state import LeadResult, LeadWork, OrchestratorState
from ds.prompts.planner import SYSTEM_PROMPT as PLANNER_PROMPT

URL_RE = re.compile(r"https?://[^\s,;\"'<>]+")
WORKERS = ["scrape", "extract", "score", "draft", "approval", "send", "save"]


# ---------------------------------------------------------------------------
# Routing (pure functions, easy to unit test)
# ---------------------------------------------------------------------------

def next_step_for(lead: LeadWork, threshold: int) -> str:
    """Which worker should handle this lead next, based on its stage and score."""
    stage = lead.get("stage", "new")
    if stage == "new":
        return "scrape"
    if stage == "scraped":
        return "extract"
    if stage == "extracted":
        return "score"
    if stage == "scored":
        good = lead.get("score", 0) >= threshold
        return "draft" if good and lead.get("email") else "save"
    if stage == "drafted":
        return "approval"
    if stage == "approved":
        return "send"
    if stage in ("rejected", "sent"):
        return "save"
    raise ValueError(f"no route for stage {stage!r}")


def _result_of(lead: LeadWork) -> LeadResult:
    return LeadResult(
        url=lead.get("url", ""),
        company=lead.get("company"),
        email=lead.get("email"),
        score=lead.get("score"),
        outcome="failed" if lead.get("stage") == "failed" else lead.get("outcome", "unknown"),
        lead_id=lead.get("lead_id"),
        error=lead.get("error"),
    )


def _parse_queries(text: str, goal: str, limit: int) -> list[str]:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)  # qwen3 reasoning
    match = re.search(r"\{.*\}", text, flags=re.S)
    try:
        queries = json.loads(match.group(0)).get("queries", []) if match else []
    except json.JSONDecodeError:
        queries = []
    queries = [q.strip() for q in queries if isinstance(q, str) and q.strip()]
    return queries[:limit] or [goal]


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

def build_orchestrator(
    runner: ToolRunner,
    llm: BaseChatModel,
    settings: Settings,
    checkpointer=None,
):
    threshold = settings.lead_score_threshold

    def fail(lead: LeadWork, error: Exception) -> dict:
        lead = {**lead, "stage": "failed", "error": str(error)}
        return {"current": lead, "errors": [f"{lead.get('url')}: {error}"]}

    # -- planning ------------------------------------------------------------

    async def plan(state: OrchestratorState) -> dict:
        goal = state["goal"]
        urls = URL_RE.findall(goal)
        if urls:  # the user already told us which sites to look at
            return {"queries": [], "queue": list(dict.fromkeys(urls)), "steps": 0}
        try:
            reply = await llm.ainvoke(
                [HumanMessage(content=PLANNER_PROMPT.format(goal=goal, max_queries=3))]
            )
            queries = _parse_queries(reply.content, goal, 3)
        except Exception as e:  # planner is optional: fall back to the raw goal
            return {"queries": [goal], "errors": [f"planner: {e}"], "steps": 0}
        return {"queries": queries, "steps": 0}

    async def research(state: OrchestratorState) -> dict:
        queue = list(state.get("queue") or [])
        errors = []
        max_leads = state.get("max_leads") or settings.max_leads_per_run
        for query in state.get("queries", []):
            if len(queue) >= max_leads:
                break
            try:
                found = await runner.call("search_web", query=query, num_results=max_leads)
                queue.extend(u for u in found["urls"] if u not in queue)
            except ToolCallError as e:
                errors.append(f"search '{query}': {e}")
        return {"queue": queue[:max_leads], "errors": errors}

    # -- supervisor ------------------------------------------------------------

    def supervisor(state: OrchestratorState) -> dict:
        update: dict[str, Any] = {"steps": state.get("steps", 0) + 1}
        if update["steps"] > settings.max_graph_steps:
            return {**update, "next": "finish", "errors": ["stopped: max_graph_steps reached"]}

        lead = state.get("current")
        if lead and lead.get("stage") in ("saved", "failed"):
            update["results"] = [_result_of(lead)]
            lead = None
            update["current"] = None

        if lead is None:
            queue = list(state.get("queue") or [])
            if not queue:
                return {**update, "next": "finish"}
            lead = LeadWork(url=queue.pop(0), stage="new")
            update.update(queue=queue, current=lead)

        update["next"] = next_step_for(lead, threshold)
        return update

    # -- workers (one MCP tool each) -----------------------------------------

    async def scrape(state: OrchestratorState) -> dict:
        lead = state["current"]
        try:
            page = await runner.call("scrape_website", url=lead["url"], max_chars=settings.scrape_max_chars)
        except ToolCallError as e:
            return fail(lead, e)
        return {"current": {**lead, "stage": "scraped", "title": page.get("title", ""),
                            "content": page.get("text", ""), "page_emails": page.get("emails", [])}}

    async def extract(state: OrchestratorState) -> dict:
        lead = state["current"]
        try:
            info = await runner.call("extract_lead", content=lead.get("content", ""), url=lead["url"])
            emails = await runner.call(
                "find_emails", content=" ".join([info.get("email") or "", *lead.get("page_emails", [])]),
                website=lead["url"],
            )
        except ToolCallError as e:
            return fail(lead, e)
        return {"current": {**lead, "stage": "extracted",
                            "company": info.get("company") or lead.get("title") or lead["url"],
                            "description": info.get("description", ""),
                            "email": emails.get("best")}}

    async def score(state: OrchestratorState) -> dict:
        lead = state["current"]
        content = f"{lead.get('description', '')}\n\n{lead.get('content', '')}"
        try:
            result = await runner.call("score_lead", company=lead["company"], content=content)
        except ToolCallError as e:
            return fail(lead, e)
        return {"current": {**lead, "stage": "scored", "score": result["score"],
                            "pain_points": result["pain_points"],
                            "opportunities": result["opportunities"]}}

    async def draft(state: OrchestratorState) -> dict:
        lead = state["current"]
        try:
            email = await runner.call("draft_cold_email", company=lead["company"],
                                      pain_points=lead.get("pain_points", []),
                                      opportunities=lead.get("opportunities", []))
        except ToolCallError as e:
            return fail(lead, e)
        return {"current": {**lead, "stage": "drafted", "draft": email}}

    def approval(state: OrchestratorState) -> dict:
        lead = state["current"]
        draft_ = dict(lead.get("draft") or {})
        if not settings.require_approval:
            return {"current": {**lead, "stage": "approved"}}

        # Pauses the run. The checkpointer stores state; POST /runs/{id}/resume continues it.
        decision = interrupt({
            "type": "approve_email",
            "url": lead["url"], "company": lead.get("company"), "to": lead.get("email"),
            "score": lead.get("score"), "subject": draft_.get("subject"), "body": draft_.get("body"),
        })
        if not isinstance(decision, dict):
            decision = {"approved": bool(decision)}
        if not decision.get("approved"):
            return {"current": {**lead, "stage": "rejected"}}
        for key in ("subject", "body"):  # allow light edits at approval time
            if decision.get(key):
                draft_[key] = decision[key]
        return {"current": {**lead, "stage": "approved", "draft": draft_}}

    async def send(state: OrchestratorState) -> dict:
        lead = state["current"]
        draft_ = lead["draft"]
        try:
            result = await runner.call("send_email", to=lead["email"],
                                       subject=draft_["subject"], body=draft_["body"])
        except ToolCallError as e:
            return fail(lead, e)
        return {"current": {**lead, "stage": "sent", "send_status": result["status"]}}

    async def save(state: OrchestratorState) -> dict:
        lead = state["current"]
        if lead.get("stage") == "sent":
            outcome = "emailed" if lead.get("send_status") == "sent" else "email_drafted"
        elif lead.get("stage") == "rejected":
            outcome = "rejected"
        elif lead.get("score", 0) < threshold:
            outcome = "low_score"
        else:
            outcome = "no_email"
        draft_ = lead.get("draft") or {}
        notes = "\n".join([
            f"Description: {lead.get('description', '')}",
            f"Pain points: {'; '.join(lead.get('pain_points') or [])}",
            f"Opportunities: {'; '.join(lead.get('opportunities') or [])}",
            f"Email subject: {draft_.get('subject', '')}",
            f"Email body: {draft_.get('body', '')}",
        ])
        try:
            record = await runner.call("save_lead", company=lead.get("company") or lead["url"],
                                       website=lead["url"], email=lead.get("email"),
                                       score=lead.get("score", 0), status=outcome,
                                       notes=notes)
        except ToolCallError as e:
            return fail({**lead, "outcome": outcome}, e)
        return {"current": {**lead, "stage": "saved", "outcome": outcome, "lead_id": record["id"]}}

    def finish(state: OrchestratorState) -> dict:
        results = state.get("results", [])
        counts: dict[str, int] = {}
        for r in results:
            counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
        parts = ", ".join(f"{v} {k}" for k, v in sorted(counts.items())) or "nothing processed"
        return {"summary": f"{len(results)} URL(s): {parts}", "current": None}

    graph = StateGraph(OrchestratorState)
    graph.add_node("plan", plan)
    graph.add_node("research", research)
    graph.add_node("supervisor", supervisor)
    for name, fn in zip(WORKERS, [scrape, extract, score, draft, approval, send, save]):
        graph.add_node(name, fn)
        graph.add_edge(name, "supervisor")
    graph.add_node("finish", finish)

    graph.add_edge(START, "plan")
    graph.add_edge("plan", "research")
    graph.add_edge("research", "supervisor")
    graph.add_conditional_edges(
        "supervisor", lambda s: s["next"], {name: name for name in [*WORKERS, "finish"]}
    )
    graph.add_edge("finish", END)

    return graph.compile(checkpointer=checkpointer)
