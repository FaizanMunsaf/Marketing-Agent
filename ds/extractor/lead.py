from langchain_core.messages import HumanMessage

from ds.llm.factory import get_llm
from schemas.lead_schema import LeadInsights, LeadExtraction
from ds.prompts.lead_analyze import SYSTEM_PROMPT as INSTRUCTION
from ds.prompts.lead_extractor import SYSTEM_PROMPT as EXTRACTOR_INSTRUCTION


def analyze_lead(raw_data: str) -> LeadInsights:
    prompt = INSTRUCTION.format(raw_data=raw_data)
    structured = get_llm().with_structured_output(LeadInsights)
    return structured.invoke([HumanMessage(content=prompt)])


def lead_extractor(html: str) -> LeadExtraction:
    prompt = EXTRACTOR_INSTRUCTION.format(html=html)
    structured = get_llm().with_structured_output(LeadExtraction)
    return structured.invoke([HumanMessage(content=prompt)])
