"""names of people

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('users') as batch:
        batch.add_column(sa.Column('display_name', sa.String(length=255), nullable=True))

    # everyone who is already there is called by the part of their address before the @
    if op.get_context().dialect.name == 'postgresql':
        op.execute("UPDATE users SET display_name = split_part(email, '@', 1)")
    else:
        op.execute("UPDATE users SET display_name = substr(email, 1, instr(email || '@', '@') - 1)")

    with op.batch_alter_table('users') as batch:
        batch.alter_column('display_name', existing_type=sa.String(length=255), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table('users') as batch:
        batch.drop_column('display_name')
