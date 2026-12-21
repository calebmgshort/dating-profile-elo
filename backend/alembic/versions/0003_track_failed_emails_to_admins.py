"""Track failed emails to the admins

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-18 16:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # The defaults are only for existing rows: the models always write these
    # columns themselves, so they're dropped again.
    with op.batch_alter_table('contactmessage', schema=None) as batch_op:
        batch_op.add_column(sa.Column('email_attempts', sa.Integer(), nullable=False, server_default='0'))
    with op.batch_alter_table('contactmessage', schema=None) as batch_op:
        batch_op.alter_column('email_attempts', server_default=None)

    with op.batch_alter_table('report', schema=None) as batch_op:
        batch_op.add_column(sa.Column('emailed_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('email_attempts', sa.Integer(), nullable=False, server_default='0'))
    with op.batch_alter_table('report', schema=None) as batch_op:
        batch_op.alter_column('email_attempts', server_default=None)
    # Reports from before this was tracked count as emailed, so the daily
    # retry doesn't send them all again.
    op.execute("UPDATE report SET emailed_at = created_at")


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('report', schema=None) as batch_op:
        batch_op.drop_column('email_attempts')
        batch_op.drop_column('emailed_at')
    with op.batch_alter_table('contactmessage', schema=None) as batch_op:
        batch_op.drop_column('email_attempts')
