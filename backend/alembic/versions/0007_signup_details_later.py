"""Ask for gender and birth date after signup

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-24 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401 - autogenerate writes sqlmodel.sql.sqltypes.AutoString


# revision identifiers, used by Alembic.
revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Accounts can exist before saying who they are
    # (docs/design/lighter-signup.md). Existing rows keep their values.
    with op.batch_alter_table('user', schema=None) as batch_op:
        batch_op.alter_column('gender', existing_type=sqlmodel.sql.sqltypes.AutoString(), nullable=True)
        batch_op.alter_column('birth_date', existing_type=sa.Date(), nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    # There's nothing honest to fill in for an account that never said, so
    # refuse rather than make something up.
    missing = op.get_bind().execute(
        sa.text('SELECT COUNT(*) FROM "user" WHERE gender IS NULL OR birth_date IS NULL')
    ).scalar()
    if missing:
        raise RuntimeError(
            f"{missing} accounts have no gender or birth date; they can't go back to the schema that requires them"
        )
    with op.batch_alter_table('user', schema=None) as batch_op:
        batch_op.alter_column('birth_date', existing_type=sa.Date(), nullable=False)
        batch_op.alter_column('gender', existing_type=sqlmodel.sql.sqltypes.AutoString(), nullable=False)
