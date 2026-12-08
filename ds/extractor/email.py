from langchain_core.messages import HumanMessage

from ds.llm.factory import get_llm
from schemas.email_schema import EmailOutput
from ds.prompts.cold_email_generate import SYSTEM_PROMPT as INSTRUCTION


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
    structured = get_llm("email").with_structured_output(EmailOutput)
    return structured.invoke([HumanMessage(content=prompt)])
