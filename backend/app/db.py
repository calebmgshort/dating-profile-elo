import os
from pathlib import Path

from sqlalchemy.engine import Connection
from sqlmodel import Session, create_engine

# On the server, an absolute path on the persistent disk, e.g.
# sqlite:////var/lib/profilelab/profilelab.db (four slashes).
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./elo.db")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def migrate(connection: Connection) -> None:
    """Bring the database on this connection up to the latest migration
    (backend/alembic/versions). Does nothing if it's already there."""
    from alembic import command
    from alembic.config import Config

    config = Config(str(ALEMBIC_INI))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


def init_db() -> None:
    """Run at startup. Tables are only ever created or changed by migrations,
    never by SQLModel.metadata.create_all (except in tests' throwaway
    databases)."""
    with engine.begin() as connection:
        migrate(connection)


def get_session():
    with Session(engine) as session:
        yield session
