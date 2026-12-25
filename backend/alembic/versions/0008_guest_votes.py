"""Hold votes cast before an account can vote (docs/design/guest-voting.md)

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-24 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401 - autogenerate writes sqlmodel.sql.sqltypes.AutoString


# revision identifiers, used by Alembic.
revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('guestvoter',
    sa.Column('id', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('token_hash', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('user_id', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('last_vote_at', sa.DateTime(), nullable=False),
    sa.Column('review_since', sa.DateTime(), nullable=True),
    sa.Column('review_reasons', sa.JSON(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_guestvoter_user_id_user')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_guestvoter'))
    )
    with op.batch_alter_table('guestvoter', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_guestvoter_last_vote_at'), ['last_vote_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_guestvoter_review_since'), ['review_since'], unique=False)
        batch_op.create_index(batch_op.f('ix_guestvoter_token_hash'), ['token_hash'], unique=True)
        batch_op.create_index(batch_op.f('ix_guestvoter_user_id'), ['user_id'], unique=False)

    op.create_table('heldvote',
    sa.Column('id', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('guest_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('winner_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('loser_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('draw', sa.Boolean(), nullable=False),
    sa.Column('subject_id', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    sa.Column('shown_first_id', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    sa.Column('response_ms', sa.Integer(), nullable=True),
    sa.Column('cast_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['guest_id'], ['guestvoter.id'], name=op.f('fk_heldvote_guest_id_guestvoter')),
    sa.ForeignKeyConstraint(['loser_id'], ['profile.id'], name=op.f('fk_heldvote_loser_id_profile')),
    sa.ForeignKeyConstraint(['shown_first_id'], ['profile.id'], name=op.f('fk_heldvote_shown_first_id_profile')),
    sa.ForeignKeyConstraint(['subject_id'], ['profile.id'], name=op.f('fk_heldvote_subject_id_profile')),
    sa.ForeignKeyConstraint(['winner_id'], ['profile.id'], name=op.f('fk_heldvote_winner_id_profile')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_heldvote'))
    )
    with op.batch_alter_table('heldvote', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_heldvote_guest_id'), ['guest_id'], unique=False)

    with op.batch_alter_table('comparison', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cast_at', sa.DateTime(), nullable=True))

def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('comparison', schema=None) as batch_op:
        batch_op.drop_column('cast_at')

    with op.batch_alter_table('heldvote', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_heldvote_guest_id'))

    op.drop_table('heldvote')
    with op.batch_alter_table('guestvoter', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_guestvoter_user_id'))
        batch_op.drop_index(batch_op.f('ix_guestvoter_token_hash'))
        batch_op.drop_index(batch_op.f('ix_guestvoter_review_since'))
        batch_op.drop_index(batch_op.f('ix_guestvoter_last_vote_at'))

    op.drop_table('guestvoter')
