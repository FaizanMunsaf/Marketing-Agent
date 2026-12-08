from repositories.lead import get_lead_by_state

def load_lead(state):
    print("Invoking load_lead with state:", state)
    lead_id = state.get("lead_id")
    print(f"Loading lead with ID: {lead_id}")
    if not lead_id:
        raise ValueError("No 'lead_id' found in the graph state. Check your initial invoke call.")

    lead = get_lead_by_state(state)

    if not lead:
        raise ValueError(f"Lead not found: {lead_id}")
    
    state.update({
        "company": lead.company,
        "website": lead.website,
        "raw_data": lead.raw_data,
        "score": lead.score,
        "email_to": lead.email,
    })
    return state

def filter_lead(state):
    state["status"] = "skip" if state["score"] < 70 else "ok"
    return state
