import re

from ds.scrape.scrape_site import scrape_site
from ds.extractor.lead import lead_extractor


# -------------------------
# TOOLS
# -------------------------

def tool_scrape(url: str):
    return {
        "url": url,
        "html": scrape_site(url)
    }


def tool_extract_lead(payload: dict):
    html = payload.get("html", "")
    return lead_extractor(str(html))


def tool_find_email(payload):
    if isinstance(payload, str):
        html = payload
    elif isinstance(payload, dict):
        html = payload.get("html", "")
    else:
        html = ""

    emails = re.findall(
        r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+",
        html
    )

    return emails[0] if emails else None


TOOLS = {
    "scrape": tool_scrape,
    "extract_lead": tool_extract_lead,
    "find_email": tool_find_email,
}


# -------------------------
# EXECUTOR
# -------------------------

def tool_executor(state):
    action = state.get("current_task")

    if not action:
        state["error"] = "No current_task"
        return state

    tool_name = action.get("action")
    tool_input = action.get("input")

    print(f"\n[TOOL] {tool_name}")
    print(f"[INPUT] {tool_input}")

    # initialize lead_data
    state.setdefault("lead_data", {})

    # unknown tool
    if tool_name not in TOOLS:
        state["error"] = f"Unknown tool: {tool_name}"
        state["tool_result"] = None
        return state

    try:
        result = TOOLS[tool_name](tool_input)

        state["tool_result"] = result
        state["error"] = None

        # -------------------------
        # accumulate data
        # -------------------------

        # scrape
        if tool_name == "scrape":
            state["lead_data"]["website"] = result.get("url")
            state["lead_data"]["html"] = result.get("html")

        # extractor
        elif tool_name == "extract_lead":
            if hasattr(result, "model_dump"):
                state["lead_data"].update(result.model_dump())
            elif isinstance(result, dict):
                state["lead_data"].update(result)

        # email
        elif tool_name == "find_email":
            if result:
                state["lead_data"]["email"] = result

        print(f"[RESULT] {result}")
        print(f"[LEAD DATA] {state['lead_data']}")

        return state

    except Exception as e:
        state["tool_result"] = None
        state["error"] = str(e)

        print(f"[ERROR] {e}")

        return state


# -------------------------
# ROUTER
# -------------------------

MAX_STEPS = 8


def should_continue(state):
    if state.get("steps", 0) >= MAX_STEPS:
        print("[AGENT] Max steps reached")
        return "__end__"

    action = state.get("current_task", {}).get("action")

    if action == "finish":
        print("[AGENT] Finished")
        return "__end__"

    return "tool"