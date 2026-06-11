
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel
from repositories.lead import get_all_leads
from ds.scrape.serp_api import get_urls
from api.services.lead import process_url


router = APIRouter(prefix="/leads", tags=["Leads"])

class LeadResponse(BaseModel):
    id: str
    company: str
    website: str
    email: Optional[str]
    raw_data: Optional[str]
    score: Optional[int]
    status: Optional[str]

    class Config:
        from_attributes = True

@router.get("/", response_model=list[LeadResponse])
def get_every_leads():
    return get_all_leads()

@router.post("/generate-leads")
def create_lead(keywords: str):
    urls = get_urls(keywords)
    created = []
    for url in urls:
        created.append(process_url(url))
    return created

