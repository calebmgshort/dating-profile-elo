"""Drop the IP addresses of contact messages from logged-in senders

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-21 16:30:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # The IP only rate-limits logged-out senders, so it's no longer kept for
    # logged-in ones (app.routers.contact). Clear the ones kept before.
    op.execute("UPDATE contactmessage SET ip = NULL WHERE user_id IS NOT NULL")


def downgrade() -> None:
    """Downgrade schema."""
    # The cleared addresses are gone; nothing to restore.
