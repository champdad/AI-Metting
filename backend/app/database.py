import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker


def create_database(url=None):
    engine = create_engine(url or os.getenv("DATABASE_URL", "sqlite:///./meetings.db"), pool_pre_ping=True)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def enforce_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
    return engine, sessionmaker(engine, expire_on_commit=False)
