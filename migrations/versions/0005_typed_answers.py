"""typed answers in the receiver check

Revision ID: 0005
Revises: 0004
"""
import json
import uuid
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: Union[str, None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# stands where an old row needs the id of an option, and a typed question has no options
RIGHT, WRONG = 'typed-right', 'typed-wrong'


def upgrade() -> None:
    """Rows that exist are choice questions in UTC: open and passed checks go on as they are."""
    op.add_column('receiver_checks', sa.Column(
        'timezone', sa.String(length=64), server_default='UTC', nullable=False))
    with op.batch_alter_table('receiver_check_questions') as batch:
        batch.add_column(sa.Column(
            'answer_type', sa.String(length=10), server_default='CHOICE', nullable=False))
        batch.add_column(sa.Column('expected', sa.JSON(), nullable=True))
        batch.add_column(sa.Column('given', sa.JSON(), nullable=True))
        batch.alter_column('correct_option_id', existing_type=sa.String(length=36), nullable=True)


def downgrade() -> None:
    """Lost: the right answers of typed questions, everything that was entered and the zone
    of every check.

    The 0004 code cannot ask a typed question, so an open check that has one becomes VOID,
    with an audit row and no user: it is not the receiver's own reopen. Typed rows that stay
    get no options and a placeholder id; an answered one keeps whether it was right.
    """
    _void_open_typed_checks()
    op.execute(
        "UPDATE receiver_check_questions SET options = '[]', "
        f"correct_option_id = '{RIGHT}', selected_option_id = CASE "
        "WHEN answered_at IS NULL THEN NULL "
        f"WHEN is_correct THEN '{RIGHT}' ELSE '{WRONG}' END "
        "WHERE answer_type <> 'CHOICE'")

    with op.batch_alter_table('receiver_check_questions') as batch:
        batch.alter_column('correct_option_id', existing_type=sa.String(length=36), nullable=False)
        for column in ('answer_type', 'expected', 'given'):
            batch.drop_column(column)
    op.drop_column('receiver_checks', 'timezone')


def _void_open_typed_checks() -> None:
    bind = op.get_bind()
    cast = "::auditactionenum" if bind.dialect.name == 'postgresql' else ""
    found = bind.execute(sa.text(
        "SELECT id, handoff_id, content_version FROM receiver_checks c WHERE status = 'OPEN' "
        "AND EXISTS (SELECT 1 FROM receiver_check_questions q "
        "WHERE q.check_id = c.id AND q.answer_type <> 'CHOICE')")).fetchall()
    now = datetime.utcnow()
    for check_id, handoff_id, content_version in found:
        bind.execute(sa.text(
            "UPDATE receiver_checks SET status = 'VOID', finished_at = :at WHERE id = :id"),
            {"at": now, "id": check_id})
        bind.execute(sa.text(
            "INSERT INTO audit_logs (id, entity_type, entity_id, action, old_values, "
            "new_values, reason, created_at) VALUES (:id, 'RECEIVER_CHECK', :check, "
            f"'CHECK_VOID'{cast}, :old, :new, :reason, :at)"),
            {"id": str(uuid.uuid4()), "check": check_id, "at": now,
             "old": json.dumps({"status": "OPEN"}),
             "new": json.dumps({"status": "VOID", "handoff_id": handoff_id,
                                "content_version": content_version}),
             "reason": "The app went back to a version without typed answers"})
