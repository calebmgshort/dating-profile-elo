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
from sqlalchemy import create_engine, inspect, text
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


def test_reports_from_before_0003_count_as_emailed(tmp_path):
    """So the daily retry (app.email_retry) doesn't send them all again."""
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    with engine.begin() as connection:
        command.upgrade(_config(connection), "0002")
        connection.execute(
            text(
                "INSERT INTO report (id, target_type, target_id, target_user_id, text, created_at, status)"
                " VALUES ('r1', 'profile', 'p1', 'u1', 'spam', '2026-12-01 10:00:00', 'open')"
            )
        )
    with engine.begin() as connection:
        migrate(connection)
    with engine.connect() as connection:
        row = connection.execute(text("SELECT emailed_at, email_attempts FROM report")).one()
    assert tuple(row) == ("2026-12-01 10:00:00", 0)


def test_0005_clears_ips_of_logged_in_contact_messages(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    with engine.begin() as connection:
        command.upgrade(_config(connection), "0004")
        for row_id, user_id in (("logged-in", "'u1'"), ("logged-out", "NULL")):
            connection.execute(
                text(
                    "INSERT INTO contactmessage (id, user_id, message, ip, created_at, email_attempts)"
                    f" VALUES ('{row_id}', {user_id}, 'hello there', '203.0.113.7', '2026-12-01 10:00:00', 0)"
                )
            )
    with engine.begin() as connection:
        migrate(connection)
    with engine.connect() as connection:
        rows = dict(connection.execute(text("SELECT id, ip FROM contactmessage")).all())
    assert rows == {"logged-in": None, "logged-out": "203.0.113.7"}


def test_one_head():
    """Two migrations both following the same one (e.g. from two branches)
    must be put in order before deploying."""
    assert len(ScriptDirectory.from_config(_config()).get_heads()) == 1


def test_0006_adds_the_server_error_table(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    with engine.begin() as connection:
        command.upgrade(_config(connection), "0005")
        assert "servererror" not in inspect(connection).get_table_names()
    with engine.begin() as connection:
        migrate(connection)
    with engine.connect() as connection:
        assert "servererror" in inspect(connection).get_table_names()


def _user_insert(user_id: str) -> str:
    return (
        'INSERT INTO "user" (id, email, password_hash, username, username_key, email_notifications,'
        " is_public, gender, birth_date, karma, credits, created_at)"
        f" VALUES ('{user_id}', '{user_id}@example.com', 'x', '{user_id}', '{user_id}', 1,"
        " 1, 'female', '1995-06-15', 10, 0, '2026-12-01 10:00:00')"
    )


def test_0007_lets_gender_and_birth_date_wait_and_keeps_existing_ones(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    with engine.begin() as connection:
        command.upgrade(_config(connection), "0006")
        connection.execute(text(_user_insert("old")))
    with engine.begin() as connection:
        migrate(connection)
    with engine.connect() as connection:
        assert tuple(connection.execute(text('SELECT gender, birth_date FROM "user"')).one()) == ("female", "1995-06-15")
        columns = {c["name"]: c for c in inspect(connection).get_columns("user")}
    assert columns["gender"]["nullable"] and columns["birth_date"]["nullable"]


def test_0007_downgrade_refuses_accounts_that_never_said(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    with engine.begin() as connection:
        migrate(connection)
        connection.execute(text(_user_insert("new")))
        connection.execute(text('UPDATE "user" SET gender = NULL, birth_date = NULL'))
    with engine.begin() as connection:
        try:
            command.downgrade(_config(connection), "0006")
        except RuntimeError as error:
            assert "1 accounts have no gender or birth date" in str(error)
        else:
            raise AssertionError("downgrade should have refused")
