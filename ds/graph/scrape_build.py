from langgraph.graph import StateGraph, END
from schemas.scrape_agent_schema import AgentState
from ds.graph.services.reasoner import agent_reasoner
from ds.scrape.tools import tool_executor, should_continue


def build_agent():
    graph = StateGraph(AgentState)

    graph.add_node("agent", agent_reasoner)
    graph.add_node("tool", tool_executor)

    graph.set_entry_point("agent")

    # loop back
    graph.add_edge("tool", "agent")

    # decision routing
    graph.add_conditional_edges(
        "agent",
        should_continue,
        {
            "tool": "tool",
            "__end__": END
        }
    )

    return graph.compile()
