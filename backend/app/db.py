from sqlalchemy import text
from sqlmodel import Session, SQLModel, create_engine

DATABASE_URL = "sqlite:///./elo.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


def _add_missing_columns() -> None:
    """create_all only creates brand-new tables, so a column added to an
    existing model (like Comparison.draw) needs a one-off ALTER TABLE for
    databases that already exist on disk. There's no migration framework
    here, so this is done by hand, guarded to be a no-op once applied."""
    with engine.connect() as conn:
        existing_columns = {
            row[1] for row in conn.execute(text("PRAGMA table_info(comparison)"))
        }
        if existing_columns and "draw" not in existing_columns:
            conn.execute(text("ALTER TABLE comparison ADD COLUMN draw BOOLEAN DEFAULT 0 NOT NULL"))
            conn.commit()


def init_db() -> None:
    SQLModel.metadata.create_all(engine)
    _add_missing_columns()


def get_session():
    with Session(engine) as session:
        yield session
