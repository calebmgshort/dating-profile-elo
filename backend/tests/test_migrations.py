"""The migrations in backend/alembic/versions must build exactly the schema
the models describe. If test_migrations_match_models fails after a model
change, write the migration:

    .venv/bin/alembic revision --autogenerate -m "what changed"

then read it, fix it if needed, and commit it with the model change."""
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect
from sqlmodel import SQLModel

from app.db import ALEMBIC_INI, migrate


def _config(connection=None) -> Config:
    config = Config(str(ALEMBIC_INI))
    if connection is not None:
        config.attributes["connection"] = connection
    return config


def test_migrations_match_models(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    with engine.begin() as connection:
        migrate(connection)
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        differences = compare_metadata(context, SQLModel.metadata)
    assert differences == [], "Models and migrations differ; write a migration (see this file's docstring)"


def test_downgrade_to_empty_and_back(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    with engine.begin() as connection:
        migrate(connection)
    with engine.begin() as connection:
        command.downgrade(_config(connection), "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    with engine.begin() as connection:
        migrate(connection)
    assert set(inspect(engine).get_table_names()) == set(SQLModel.metadata.tables) | {"alembic_version"}


def test_migrate_twice_is_a_no_op(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    for _ in range(2):
        with engine.begin() as connection:
            migrate(connection)


def test_one_head():
    """Two migrations both following the same one (e.g. from two branches)
    must be put in order before deploying."""
    assert len(ScriptDirectory.from_config(_config()).get_heads()) == 1
