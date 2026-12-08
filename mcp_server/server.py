"""Marketing-Agent MCP tool server.

Exposes the lead-generation tools (search, scrape, extract, score, draft,
save, send) over the Model Context Protocol, so any MCP client can use them:
the LangGraph agent in this repo, Claude Desktop, an IDE, and so on.

Run it:
    python -m mcp_server.server                          # stdio (default)
    python -m mcp_server.server --transport streamable-http --port 8001
"""
import argparse
from typing import Annotated, Literal

import anyio
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

from config.connection import init_db
from config.settings import settings
from ds.extractor.email import generate_email
from ds.extractor.lead import analyze_lead, lead_extractor
from ds.scrape.scrape_site import scrape_site
from ds.scrape.serp_api import get_urls
from repositories.lead import create_lead, get_all_leads, get_lead_by_id
from utils.extract_email import extract_emails, rank_emails
from utils.send_email import send_email as _send_email

mcp = FastMCP(
    "marketing-agent-tools",
    instructions=(
        "Tools for B2B lead generation: find company websites, read them, extract "
        "contact details, score fit, draft a cold email, save the lead and (only when "
        "enabled on the server) send the email. Sending is a dry run by default."
    ),
    host=settings.mcp_server_host,
    port=settings.mcp_server_port,
)

init_db()


# ---------------------------------------------------------------------------
# Output models: typed results give clients a JSON output schema as well.
# ---------------------------------------------------------------------------

class SearchResult(BaseModel):
    query: str
    urls: list[str]


class ScrapeResult(BaseModel):
    url: str
    success: bool
    title: str = ""
    text: str = Field("", description="Readable page text (scripts/styles removed, truncated).")
    emails: list[str] = Field(default_factory=list, description="Email addresses found in the raw HTML.")
    error: str | None = None


class LeadInfo(BaseModel):
    company: str
    website: str
    email: str
    description: str


class EmailsResult(BaseModel):
    emails: list[str] = Field(description="All addresses found, best first.")
    best: str | None = Field(description="The most likely contact address, if any.")


class LeadScore(BaseModel):
    score: int = Field(ge=0, le=100)
    pain_points: list[str]
    opportunities: list[str]


class EmailDraft(BaseModel):
    subject: str
    body: str
    followups: list[str]


class LeadRecord(BaseModel):
    id: str
    company: str | None
    website: str | None
    email: str | None
    score: int | None
    status: str | None


class SendResult(BaseModel):
    status: Literal["dry_run", "sent"]
    to: str
    subject: str
    provider_id: str | None = None


def _record(lead) -> LeadRecord:
    return LeadRecord(
        id=lead.id, company=lead.company, website=lead.website,
        email=lead.email, score=lead.score, status=lead.status,
    )


# ---------------------------------------------------------------------------
# Tools. Blocking work (HTTP, Playwright, Ollama, SQLite) runs in a worker
# thread so the server stays responsive.
# ---------------------------------------------------------------------------

@mcp.tool()
async def search_web(
    query: Annotated[str, Field(description="Search query, e.g. 'shopify skincare brands uk'.")],
    num_results: Annotated[int, Field(ge=1, le=20, description="How many URLs to return.")] = 10,
) -> SearchResult:
    """Search the web (SerpAPI) and return organic result URLs for finding company websites."""
    try:
        urls = await anyio.to_thread.run_sync(get_urls, query, num_results)
    except Exception as e:
        raise ToolError(f"search failed: {e}") from e
    return SearchResult(query=query, urls=urls)


@mcp.tool()
async def scrape_website(
    url: Annotated[str, Field(description="Full URL of the page to read, including https://")],
    max_chars: Annotated[int, Field(ge=500, le=50000, description="Max characters of page text to return.")] = 12000,
) -> ScrapeResult:
    """Load a web page and return its readable text plus any email addresses in the HTML."""
    page = await anyio.to_thread.run_sync(lambda: scrape_site(url, max_chars=max_chars))
    if not page["success"]:
        raise ToolError(f"could not load {url}: {page['error']}")
    return ScrapeResult(
        url=url, success=True, title=page["title"], text=page["text"],
        emails=rank_emails(extract_emails(page["html"]), url),
    )


@mcp.tool()
async def extract_lead(
    content: Annotated[str, Field(description="Page text (or HTML) of the company website.")],
    url: Annotated[str, Field(description="The website URL the content came from.")],
) -> LeadInfo:
    """Use the LLM to pull company name, contact email and a one-line description from website content."""
    try:
        result = await anyio.to_thread.run_sync(lead_extractor, content)
    except Exception as e:
        raise ToolError(f"lead extraction failed: {e}") from e
    data = result.model_dump()
    data["website"] = data.get("website") or url
    return LeadInfo(**data)


@mcp.tool()
async def find_emails(
    content: Annotated[str, Field(description="Raw HTML or text to search for email addresses.")],
    website: Annotated[str | None, Field(description="Company website; same-domain emails rank first.")] = None,
) -> EmailsResult:
    """Find email addresses in text with a regex (no LLM) and rank the likely contact address first."""
    ranked = rank_emails(extract_emails(content), website)
    return EmailsResult(emails=ranked, best=ranked[0] if ranked else None)


@mcp.tool()
async def score_lead(
    company: Annotated[str, Field(description="Company name.")],
    content: Annotated[str, Field(description="What we know about the company (website text, description).")],
) -> LeadScore:
    """Use the LLM to rate how good a fit the company is for AI automation services (0-100), with pain points and opportunities."""
    try:
        insights = await anyio.to_thread.run_sync(analyze_lead, f"Company: {company}\n\n{content}")
    except Exception as e:
        raise ToolError(f"lead scoring failed: {e}") from e
    return LeadScore(
        score=max(0, min(100, int(insights.score))),
        pain_points=insights.pain_points,
        opportunities=insights.opportunities,
    )


@mcp.tool()
async def draft_cold_email(
    company: Annotated[str, Field(description="Company name to address.")],
    pain_points: Annotated[list[str], Field(description="Problems the company likely has.")],
    opportunities: Annotated[list[str], Field(description="What we could help with.")],
) -> EmailDraft:
    """Use the LLM to write a short, personalised cold email (subject, body, follow-up ideas). Does not send anything."""
    try:
        email = await anyio.to_thread.run_sync(generate_email, company, pain_points, opportunities)
    except Exception as e:
        raise ToolError(f"email drafting failed: {e}") from e
    return EmailDraft(**email.model_dump())


@mcp.tool()
async def save_lead(
    company: Annotated[str, Field(description="Company name.")],
    website: Annotated[str, Field(description="Company website URL.")],
    email: Annotated[str | None, Field(description="Contact email, if known.")] = None,
    score: Annotated[int, Field(ge=0, le=100, description="Lead score.")] = 0,
    status: Annotated[str, Field(description="Pipeline status, e.g. new, low_score, email_drafted, emailed.")] = "new",
    notes: Annotated[str | None, Field(description="Free text kept with the lead (description, pain points).")] = None,
) -> LeadRecord:
    """Save a lead to the SQLite leads table and return the stored record with its id."""
    data = {"company": company, "website": website, "email": email,
            "score": score, "status": status, "raw_data": notes}
    lead = await anyio.to_thread.run_sync(create_lead, data)
    return _record(lead)


@mcp.tool()
async def get_lead(
    lead_id: Annotated[str, Field(description="Lead id returned by save_lead or list_leads.")],
) -> LeadRecord:
    """Fetch one saved lead by id."""
    lead = await anyio.to_thread.run_sync(get_lead_by_id, lead_id)
    if lead is None:
        raise ToolError(f"lead not found: {lead_id}")
    return _record(lead)


@mcp.tool()
async def list_leads(
    limit: Annotated[int, Field(ge=1, le=500, description="Max leads to return.")] = 50,
) -> list[LeadRecord]:
    """List saved leads."""
    leads = await anyio.to_thread.run_sync(get_all_leads, limit)
    return [_record(lead) for lead in leads]


@mcp.tool()
async def send_email(
    to: Annotated[str, Field(description="Recipient email address.")],
    subject: Annotated[str, Field(description="Email subject line.")],
    body: Annotated[str, Field(description="Email body (HTML or plain text).")],
) -> SendResult:
    """Send an email via Resend. DRY RUN by default: nothing is sent unless the server has SEND_EMAILS_ENABLED=true."""
    try:
        result = await anyio.to_thread.run_sync(_send_email, to, subject, body)
    except Exception as e:
        raise ToolError(f"send failed: {e}") from e
    return SendResult(**result)


def main() -> None:
    parser = argparse.ArgumentParser(description="Marketing-Agent MCP tool server")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default=None, help="HTTP host (streamable-http only)")
    parser.add_argument("--port", type=int, default=None, help="HTTP port (streamable-http only)")
    args = parser.parse_args()

    if args.host:
        mcp.settings.host = args.host
        if args.host not in ("127.0.0.1", "localhost", "::1"):
            # Host-header (DNS rebinding) checks only allow localhost by default;
            # inside Docker the agent calls us as http://mcp-server:8001.
            mcp.settings.transport_security = None
    if args.port:
        mcp.settings.port = args.port
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
