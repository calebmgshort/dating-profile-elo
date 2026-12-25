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


def begin_write(session: Session) -> None:
    """Take SQLite's write lock now, and hold it until the session commits or
    rolls back. Call it before reading anything that the new value is worked
    out from (a rating, a balance): otherwise two requests can read the same
    old value, and the second to save wipes out the first one's change.
    Anyone else writing waits for their turn; reading isn't held up.

    Discards uncommitted changes, so call it first. Objects the session has
    already loaded are read again when next used, as they are under the lock."""
    session.rollback()
    session.connection().exec_driver_sql("BEGIN IMMEDIATE")


def get_session():
    with Session(engine) as session:
        yield session
