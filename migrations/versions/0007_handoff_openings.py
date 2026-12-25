"""which content of a handoff its receiver has opened

Revision ID: 0007
Revises: 0006
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0007'
down_revision: Union[str, None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Nothing says who opened what before. Whoever accepted a handoff was sent its content,
    so those count as opened; a receiver who has not accepted yet opens it once more."""
    op.create_table(
        'handoff_openings',
        sa.Column('handoff_id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('content_version', sa.Integer(), autoincrement=False, nullable=False),
        sa.Column('opened_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['handoff_id'], ['handoffs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('handoff_id', 'user_id', 'content_version'),
    )
    op.create_index('ix_handoff_openings_user_id', 'handoff_openings', ['user_id'])
    op.execute(
        "INSERT INTO handoff_openings (handoff_id, user_id, content_version, opened_at) "
        "SELECT id, assigned_to, content_version, accepted_at FROM handoffs "
        "WHERE accepted_at IS NOT NULL")


def downgrade() -> None:
    """Lost: who has opened what."""
    op.drop_index('ix_handoff_openings_user_id', table_name='handoff_openings')
    op.drop_table('handoff_openings')
