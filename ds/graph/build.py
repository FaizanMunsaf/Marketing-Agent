from typing import TypedDict

from langgraph.graph import StateGraph

from schemas.email_schema import EmailOutput
from schemas.lead_schema import LeadInsights
from ds.graph.services.lead import load_lead, filter_lead
from ds.graph.services.email_node import email_node, send_node
from ds.graph.services.analyze_node import analyze

class State(TypedDict, total=False):
    lead_id: str
    company: str
    website: str
    email_to: str | None
    raw_data: str
    score: int | None
    status: str
    insights: LeadInsights
    email: EmailOutput

# def debug_load(state):
    # print("STATE ENTERING LOAD =", state)
    # return analyze(state)

def build_graph():
    graph = StateGraph(State)

    graph.add_node("load", load_lead)
    graph.add_node("analyze", analyze)
    graph.add_node("filter", filter_lead)
    graph.add_node("email", email_node)
    graph.add_node("send", send_node)

    graph.set_entry_point("load")

    graph.add_edge("load", "analyze")
    graph.add_edge("analyze", "filter")
    graph.add_conditional_edges(
        "filter",
        lambda s: "email" if s["status"] == "ok" else "__end__"
    )
    graph.add_edge("email", "send")

    return graph.compile()