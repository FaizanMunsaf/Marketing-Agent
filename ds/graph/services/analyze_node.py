from ds.extractor.lead import analyze_lead

def analyze(state):
    insights = analyze_lead(state["raw_data"])
    state["insights"] = insights
    
    if state.get("score") is None:
        state["score"] = insights.score
    return state
