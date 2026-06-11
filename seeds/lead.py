import uuid
import sys
import os

# Ensure the root directory is in the python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from config.connection import SessionLocal, init_db
from models.lead_session import Lead

def generate_uuid():
    return str(uuid.uuid4())

def seed_leads():
    """Populates agent.db with initial test leads using UUIDs."""
    init_db()
    db = SessionLocal()
    
    try:
        # Check if we already have data
        if db.query(Lead).count() > 0:
            print("⚠️ Database already contains leads. Skipping seed.")
            return

        fake_leads = [
            Lead(
                id=generate_uuid(),
                company="Nexus Tech",
                website="https://nexus.example.com",
                email="contact@nexus.example.com",
                raw_data="A high-growth B2B SaaS startup based in London. They recently scaled their sales team but are struggling with manual lead qualification. Their website lacks an automated chatbot.",
                score=0,
                status="new"
            ),
            Lead(
                id=generate_uuid(),
                company="Green Leaf Retail",
                website="https://greenleaf.example.com",
                email="info@greenleaf.example.com",
                raw_data="An ecommerce brand specialized in organic apparel. They use Shopify. Page speed is slow on mobile, and they have no abandoned cart email automation currently active.",
                score=0,
                status="new"
            ),
            Lead(
                id=generate_uuid(),
                company="Urban Logistics",
                website="https://urban.example.com",
                email="operations@urban.example.com",
                raw_data="UK-based logistics firm. Website is quite old and hard to navigate. Customer support is handled entirely via a manual ticketing system with 24-hour delay.",
                score=80, # Pre-scored for testing
                status="new"
            )
        ]

        db.add_all(fake_leads)
        db.commit()
        print(f"✅ Successfully seeded {len(fake_leads)} leads with UUIDs.")

    except Exception as e:
        print(f"❌ Seeding failed: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    seed_leads()
