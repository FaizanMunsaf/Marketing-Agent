
from sqlalchemy import create_engine

from sqlalchemy.orm import sessionmaker
from models import Base
from config.settings import db_url

engine = create_engine(db_url)
SessionLocal = sessionmaker(bind=engine)

def init_db():
    Base.metadata.create_all(engine)



