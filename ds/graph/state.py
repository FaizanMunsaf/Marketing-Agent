"""Typed state for the orchestrated lead-generation graph."""
import operator
from typing import Annotated, Literal, TypedDict

Stage = Literal[
    "new",        # URL picked, nothing done yet
    "scraped",    # page text loaded
    "extracted",  # company / email / description known
    "scored",     # score + pain points known
    "drafted",    # cold email drafted
    "approved",   # human (or auto) approved sending
    "rejected",   # human rejected sending
    "sent",       # send_email tool called (dry run unless enabled on the server)
    "saved",      # stored in the leads table
    "failed",     # a tool failed after retries
]


class EmailDraft(TypedDict, total=False):
    subject: str
    body: str
    followups: list[str]


class LeadWork(TypedDict, total=False):
    """The lead currently moving through the pipeline."""
    url: str
    stage: Stage
    title: str
    content: str
    page_emails: list[str]
    company: str
    email: str | None
    description: str
    score: int
    pain_points: list[str]
    opportunities: list[str]
    draft: EmailDraft
    send_status: str  # dry_run | sent
    lead_id: str
    outcome: str  # final status written to the leads table
    error: str


class LeadResult(TypedDict, total=False):
    """Compact record kept for every processed URL."""
    url: str
    company: str | None
    email: str | None
    score: int | None
    outcome: str
    lead_id: str | None
    error: str | None


class OrchestratorState(TypedDict, total=False):
    goal: str
    max_leads: int
    queries: list[str]
    queue: list[str]                 # URLs still to process
    current: LeadWork | None         # lead being worked on
    next: str                        # supervisor's routing decision
    steps: int
    results: Annotated[list[LeadResult], operator.add]
    errors: Annotated[list[str], operator.add]
    summary: str
