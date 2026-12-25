"""wards and shift handover

Revision ID: 0006
Revises: 0005
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0006'
down_revision: Union[str, None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_ACTIONS = (
    'CREATE', 'UPDATE', 'DELETE', 'ACCEPT', 'ESCALATE', 'COMPLETE', 'REASSIGN',
    'SUBMIT', 'RETURN', 'RESOLVE', 'TASK_ACCEPT', 'TASK_DECLINE', 'TASK_QUERY', 'TASK_REPLY',
    'TASK_PROPOSE', 'TASK_REASSIGN', 'CHECK_START', 'CHECK_PASS', 'CHECK_FAIL', 'CHECK_VOID',
    'ACCEPT_OVERRIDE', 'QUESTION_ASK', 'QUESTION_ANSWER',
)
NEW_ACTIONS = ('SESSION_START', 'SESSION_ADD', 'SESSION_TAKE_OUT', 'SESSION_END')

# table, column, the table it names
LINKS = (('users', 'ward_id', 'wards'), ('patients', 'ward_id', 'wards'),
         ('handoffs', 'session_id', 'shift_sessions'))


def upgrade() -> None:
    """Nobody has a ward yet, and no handoff is part of a shift handover."""
    if op.get_bind().dialect.name == 'postgresql':
        with op.get_context().autocommit_block():
            for action in NEW_ACTIONS:
                op.execute(f"ALTER TYPE auditactionenum ADD VALUE IF NOT EXISTS '{action}'")
    else:
        with op.batch_alter_table('audit_logs') as batch:
            batch.alter_column(
                'action', existing_nullable=False,
                existing_type=sa.Enum(*OLD_ACTIONS, name='auditactionenum'),
                type_=sa.Enum(*OLD_ACTIONS, *NEW_ACTIONS, name='auditactionenum'),
            )

    op.create_table(
        'wards',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('name_key', sa.String(length=300), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_wards_name_key', 'wards', ['name_key'], unique=True)

    op.create_table(
        'shift_sessions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('ward_id', sa.String(length=36), nullable=False),
        sa.Column('sender_id', sa.String(length=36), nullable=False),
        sa.Column('receiver_id', sa.String(length=36), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=False),
        sa.Column('ended_at', sa.DateTime(), nullable=True),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['ward_id'], ['wards.id']),
        sa.ForeignKeyConstraint(['sender_id'], ['users.id']),
        sa.ForeignKeyConstraint(['receiver_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    for column in ('ward_id', 'sender_id', 'receiver_id'):
        op.create_index(f'ix_shift_sessions_{column}', 'shift_sessions', [column])

    # A plain ADD COLUMN, so that no table is rebuilt under the rows that hang from it.
    # Written out, because Alembic adds no foreign key to a table SQLite already has.
    for table, column, target in LINKS:
        op.execute(f'ALTER TABLE {table} ADD COLUMN {column} VARCHAR(36) REFERENCES {target} (id)')
        op.create_index(f'ix_{table}_{column}', table, [column])


def downgrade() -> None:
    """Lost: the wards, who and what was in them, and which handoffs were written together.
    The handoffs stay. The audit actions are renamed, keeping the name in the reason."""
    bind = op.get_bind()
    for table, column, _ in reversed(LINKS):
        op.drop_index(f'ix_{table}_{column}', table_name=table)
        op.drop_column(table, column)
    op.drop_table('shift_sessions')
    op.drop_table('wards')

    # the 0005 code cannot read the new names
    names = ", ".join(f"'{a}'" for a in NEW_ACTIONS)
    op.execute(
        "UPDATE audit_logs SET "
        "reason = '[' || CAST(action AS VARCHAR(20)) || '] ' || COALESCE(reason, ''), "
        "action = 'UPDATE'"
        + ("::auditactionenum " if bind.dialect.name == 'postgresql' else " ") +
        f"WHERE CAST(action AS VARCHAR(20)) IN ({names})"
    )
    # PostgreSQL cannot remove enum values, so its type keeps them
    if bind.dialect.name != 'postgresql':
        with op.batch_alter_table('audit_logs') as batch:
            batch.alter_column(
                'action', existing_nullable=False,
                existing_type=sa.Enum(*OLD_ACTIONS, *NEW_ACTIONS, name='auditactionenum'),
                type_=sa.Enum(*OLD_ACTIONS, name='auditactionenum'),
            )
