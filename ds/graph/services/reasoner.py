import json
from typing import Literal, Optional

from pydantic import BaseModel

from ds.prompts.conditional_edge import AGENT_PROMPT
from ds.llm.factory import get_llm
from langchain_core.messages import HumanMessage


class ReasonerOutput(BaseModel):
    action: Literal["scrape", "extract_lead", "find_email", "finish"]
    input: Optional[dict | str] = None


def agent_reasoner(state):
    state["steps"] = state.get("steps", 0) + 1

    prompt = AGENT_PROMPT.format(
        goal=state.get("goal"),
        memory=state.get("memory", []),
        tool_result=state.get("tool_result"),
        error=state.get("error"),
    )

    structured_llm = get_llm().with_structured_output(ReasonerOutput)
    result: ReasonerOutput = structured_llm.invoke([
        HumanMessage(content=prompt)
    ])

    print("\n[ACTION]")
    print(result)

    state["current_task"] = result.model_dump()

    state.setdefault("memory", []).append({
        "step": state["steps"],
        "action": state["current_task"],
        "result": state.get("tool_result"),
        "error": state.get("error"),
    })

    return state
