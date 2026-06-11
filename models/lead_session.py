from sqlalchemy import  Column, String, Integer, Text
from sqlalchemy.orm import declarative_base

from utils.generate_uuid import generate_uuid

Base = declarative_base()


class Lead(Base):
    __tablename__ = "leads"

    id = Column(String, primary_key=True, default=generate_uuid)
    company = Column(String)
    website = Column(String)
    email = Column(String, nullable=True)
    raw_data = Column(Text)
    score = Column(Integer, default=0)
    status = Column(String, default="new")
