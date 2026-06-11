from pydantic import BaseModel


class LeadInsights(BaseModel):
    pain_points: list[str]
    opportunities: list[str]
    score: int

class LeadExtraction(BaseModel):
    company: str
    website: str
    email: str
    description: str
