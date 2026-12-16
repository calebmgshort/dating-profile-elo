"""Add languages to profiles

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-16 15:07:57.281395

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401 - autogenerate writes sqlmodel.sql.sqltypes.AutoString


# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Existing profiles start with no languages. The default is only for
    # them: the model always writes the column itself, so it's dropped again.
    with op.batch_alter_table('profile', schema=None) as batch_op:
        batch_op.add_column(sa.Column('languages', sa.JSON(), nullable=False, server_default='[]'))
    with op.batch_alter_table('profile', schema=None) as batch_op:
        batch_op.alter_column('languages', server_default=None)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('profile', schema=None) as batch_op:
        batch_op.drop_column('languages')
