from langchain_core.messages import HumanMessage

from config.settings import qwen_llm_client as llm_client
from schemas.lead_schema import LeadInsights, LeadExtraction
from ds.prompts.lead_analyze import SYSTEM_PROMPT as INSTRUCTION
from ds.prompts.lead_extractor import SYSTEM_PROMPT as EXTRACTOR_INSTRUCTION

_structured = llm_client.with_structured_output(LeadInsights)

_structured_extractor = llm_client.with_structured_output(LeadExtraction)

def analyze_lead(raw_data: str) -> LeadInsights:
    prompt = INSTRUCTION.format(raw_data=raw_data)
    return _structured.invoke([HumanMessage(content=prompt)])


def lead_extractor(html: str) -> LeadExtraction:
    prompt = EXTRACTOR_INSTRUCTION.format(html=html)
    return _structured_extractor.invoke([HumanMessage(content=prompt)])
