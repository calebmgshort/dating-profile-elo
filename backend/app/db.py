import os

from sqlmodel import Session, SQLModel, create_engine

# On the server, an absolute path on the persistent disk, e.g.
# sqlite:////var/lib/elo/elo.db (four slashes).
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./elo.db")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


def init_db() -> None:
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
