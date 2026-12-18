from functools import cache

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, declarative_base
from config import DATABASE_URL

database_url = make_url(DATABASE_URL)
if database_url.drivername == "postgresql":
    database_url = database_url.set(drivername="postgresql+psycopg2")

engine = create_engine(database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


@cache
def init_db():
    from database import models  # noqa: F401
    with engine.begin() as connection:
        Base.metadata.create_all(bind=connection)
        if connection.dialect.name == "postgresql":
            columns = inspect(connection).get_columns("learned_impact_runs")
            if any(column["name"] == "model_id" and not column["nullable"] for column in columns):
                connection.execute(text("ALTER TABLE learned_impact_runs ALTER COLUMN model_id DROP NOT NULL"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
