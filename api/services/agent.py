from ds.graph.build import build_graph

graph = build_graph()

def run_agent(lead_id: str):
    return graph.invoke(
        {"lead_id": lead_id},
        config={
            "configurable": {
                "thread_id": lead_id
            }
        }
    )
