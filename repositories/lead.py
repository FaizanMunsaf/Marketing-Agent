import json

from config.connection import SessionLocal
from models.lead_session import Lead

def get_lead_by_id(lead_id):
    with SessionLocal() as db:
        return db.query(Lead).filter_by(id=lead_id).first()

def get_lead_by_state(state):
    return get_lead_by_id(state["lead_id"])

def get_all_leads(limit: int | None = None):
    with SessionLocal() as db:
        query = db.query(Lead)
        if limit:
            query = query.limit(limit)
        return query.all()

def create_lead(data: dict):
    db = SessionLocal()

    try:
        lead = Lead(
            company=data.get("company", "Unknown Company"),
            website=data.get("website"),
            email=data.get("email"),

            raw_data=json.dumps(data.get("raw_data", {}))
            if isinstance(data.get("raw_data"), dict)
            else data.get("raw_data"),

            score=data.get("score", 0),
            status=data.get("status", "new")
        )

        db.add(lead)
        db.commit()
        db.refresh(lead)

        return lead

    finally:
        db.close()
