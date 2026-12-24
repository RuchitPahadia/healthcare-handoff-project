"""questions to the sender

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0004'
down_revision: Union[str, None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_ACTIONS = (
    'CREATE', 'UPDATE', 'DELETE', 'ACCEPT', 'ESCALATE', 'COMPLETE', 'REASSIGN',
    'SUBMIT', 'RETURN', 'RESOLVE', 'TASK_ACCEPT', 'TASK_DECLINE', 'TASK_QUERY', 'TASK_REPLY',
    'TASK_PROPOSE', 'TASK_REASSIGN', 'CHECK_START', 'CHECK_PASS', 'CHECK_FAIL', 'CHECK_VOID',
    'ACCEPT_OVERRIDE',
)
NEW_ACTIONS = ('QUESTION_ASK', 'QUESTION_ANSWER')


def upgrade() -> None:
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
        'handoff_questions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('handoff_id', sa.String(length=36), nullable=False),
        sa.Column('fact_id', sa.String(length=36), nullable=True),
        sa.Column('about', sa.Text(), nullable=True),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('content_version', sa.Integer(), nullable=False),
        sa.Column('asked_by', sa.String(length=36), nullable=False),
        sa.Column('asked_at', sa.DateTime(), nullable=False),
        sa.Column('answer', sa.Text(), nullable=True),
        sa.Column('answered_by', sa.String(length=36), nullable=True),
        sa.Column('answered_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['handoff_id'], ['handoffs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['asked_by'], ['users.id']),
        sa.ForeignKeyConstraint(['answered_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_handoff_questions_handoff_id', 'handoff_questions', ['handoff_id'])


def downgrade() -> None:
    """Questions are dropped. Their audit actions are renamed, keeping the name in the reason."""
    bind = op.get_bind()
    op.drop_table('handoff_questions')

    # the 0003 code cannot read the new names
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
