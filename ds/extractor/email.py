from langchain_core.messages import HumanMessage

from config.settings import llama_llm_client as llm_client
from schemas.email_schema import EmailOutput
from ds.prompts.cold_email_generate import SYSTEM_PROMPT as INSTRUCTION

_structured = llm_client.with_structured_output(EmailOutput)


def _join_lines(items: list[str] | str) -> str:
    if isinstance(items, str):
        return items
    return ", ".join(items)


def generate_email(company, pain_points, opportunities) -> EmailOutput:
    prompt = INSTRUCTION.format(
        company_name=company,
        pain_points=_join_lines(pain_points),
        opportunities=_join_lines(opportunities),
    )
    return _structured.invoke([HumanMessage(content=prompt)])
