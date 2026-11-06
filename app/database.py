import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
base = declarative_base() #it must be created for models.py

#for fastAPI dependency.
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

#NOT: ORM = Object-Relational Mapping; it is bridge with in classes.