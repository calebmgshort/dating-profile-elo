"""How Alembic connects to the database and finds the models.

The database is the app's own (app.db.engine, from DATABASE_URL), unless the
caller hands over a connection in config.attributes["connection"], as
app.db.migrate and the tests do."""
from logging.config import fileConfig

from alembic import context
from sqlmodel import SQLModel

import app.models  # noqa: F401 - registers every table on SQLModel.metadata

config = context.config
target_metadata = SQLModel.metadata

# Configure logging only for command-line runs. Inside the app, fileConfig
# would switch off the loggers uvicorn and the app have already set up.
if config.config_file_name is not None and "connection" not in config.attributes:
    fileConfig(config.config_file_name)


def _next_revision_id(context, revision, directives):
    """Number migrations 0001, 0002, ... instead of random hex ids, so the
    versions folder lists them in order."""
    script = directives[0]
    existing = [s.revision for s in context.script.walk_revisions()]
    numbers = [int(r) for r in existing if r.isdigit()]
    script.rev_id = f"{max(numbers, default=0) + 1:04d}"


def _configure(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        # SQLite can't alter most column properties in place. Batch mode
        # rebuilds the table with the change and copies the rows across.
        render_as_batch=True,
        compare_type=True,
        process_revision_directives=_next_revision_id,
    )


def run_migrations() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _configure(connection)
        with context.begin_transaction():
            context.run_migrations()
        return

    from app.db import engine

    with engine.connect() as connection:
        _configure(connection)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline (--sql) mode isn't set up; run against a database.")
run_migrations()
