"""receiver check and task custody

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_ACTIONS = ('CREATE', 'UPDATE', 'DELETE', 'ACCEPT', 'ESCALATE', 'COMPLETE', 'REASSIGN')
NEW_ACTIONS = (
    'SUBMIT', 'RETURN', 'RESOLVE', 'TASK_ACCEPT', 'TASK_DECLINE', 'TASK_QUERY', 'TASK_REPLY',
    'TASK_PROPOSE', 'TASK_REASSIGN', 'CHECK_START', 'CHECK_PASS', 'CHECK_FAIL', 'CHECK_VOID',
    'ACCEPT_OVERRIDE',
)


# of a row a of audit_logs: somebody accepted. The app of 0001 wrote an UPDATE of the status;
# an ACCEPT is there only if a newer version wrote it before a downgrade
IS_ACCEPT = ("(CAST(a.action AS VARCHAR(20)) IN ('ACCEPT', 'ACCEPT_OVERRIDE') "
             "OR CAST(a.new_values AS TEXT) LIKE '%\"status\": \"ACCEPTED\"%')")
# of a row of handoffs: its present receiver took it over
WAS_ACCEPTED = ("(accepted_at IS NOT NULL OR (status != 'DRAFT' AND EXISTS (SELECT 1 "
                "FROM audit_logs a WHERE a.entity_type = 'HANDOFF' AND a.entity_id = handoffs.id "
                f"AND {IS_ACCEPT} AND a.user_id = handoffs.assigned_to)))")
# whoever the last entry of the audit trail that says so makes responsible: it names them, or they
# accepted. The app of 0001 wrote no name, and there only the receiver could accept, so the
# author of such an entry is the one. A database that was never above 0001 has no names
NAMES = "CAST(a.new_values AS TEXT) LIKE '%\"responsible_id\": \"%'"
LAST_HOLDER = ("(SELECT u.id FROM users u WHERE (SELECT CASE WHEN " + NAMES + " THEN "
               "CAST(a.new_values AS TEXT) ELSE '\"responsible_id\": \"' || a.user_id || '\"' END "
               "FROM audit_logs a WHERE a.entity_type = 'HANDOFF' AND a.entity_id = handoffs.id "
               f"AND ({NAMES} OR {IS_ACCEPT}) ORDER BY a.created_at DESC LIMIT 1) "
               "LIKE '%\"responsible_id\": \"' || u.id || '\"%')")


def _enums():
    return (
        sa.Enum('STABLE', 'WATCHER', 'UNSTABLE', name='illnessseverityenum'),
        sa.Enum('UNKNOWN', 'NONE_KNOWN', 'HAS_ALLERGIES', name='allergystatusenum'),
        sa.Enum('NONE', 'PROPOSED', 'ACCEPTED', 'DECLINED', 'QUERIED', name='transferstateenum'),
        sa.Enum('ACCEPT', 'DECLINE', 'QUERY', name='decisionenum'),
        sa.Enum('MEDICATION', 'ALLERGY', 'CONTINGENCY', name='factkindenum'),
        sa.Enum('OPEN', 'PASSED', 'FAILED', 'VOID', 'CONSUMED', name='checkstatusenum'),
    )


def upgrade() -> None:
    bind = op.get_bind()
    severity, allergy, transfer, decision, fact_kind, check_status = _enums()
    # PostgreSQL needs the types before a column can use them
    for enum in (severity, allergy, transfer, decision):
        enum.create(bind, checkfirst=True)

    if bind.dialect.name == 'postgresql':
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

    with op.batch_alter_table('handoffs') as batch:
        batch.add_column(sa.Column('illness_severity', severity, nullable=True))
        batch.add_column(sa.Column('allergy_status', allergy, server_default='UNKNOWN', nullable=False))
        batch.add_column(sa.Column('responsible_id', sa.String(length=36), nullable=True))
        batch.add_column(sa.Column('content_version', sa.Integer(), server_default='1', nullable=False))
        batch.add_column(sa.Column('acknowledged_warnings', sa.JSON(), server_default=sa.text("'[]'"), nullable=False))
        batch.add_column(sa.Column('override', sa.JSON(), nullable=True))

    # Not the status: an ESCALATED handoff may or may not have been accepted. Nor accepted_at
    # alone: resolving an escalation cleared it, and the audit record of the accept stays.
    op.execute(
        "UPDATE handoffs SET responsible_id = "
        f"COALESCE({LAST_HOLDER}, CASE WHEN {WAS_ACCEPTED} THEN assigned_to ELSE created_by END)"
    )

    with op.batch_alter_table('handoffs') as batch:
        batch.alter_column('responsible_id', existing_type=sa.String(length=36), nullable=False)
        batch.create_foreign_key('fk_handoffs_responsible_id_users', 'users', ['responsible_id'], ['id'])
        batch.create_index('ix_handoffs_responsible_id', ['responsible_id'])

    with op.batch_alter_table('handoff_items') as batch:
        batch.drop_index('ix_handoff_items_assigned_to')
        batch.alter_column('assigned_to', new_column_name='owner_id', existing_type=sa.String(length=36),
                           existing_nullable=False)
        batch.add_column(sa.Column('proposed_to', sa.String(length=36), nullable=True))
        batch.add_column(sa.Column('transfer_state', transfer, server_default='NONE', nullable=False))
        batch.add_column(sa.Column('pending_decision', decision, nullable=True))
        batch.add_column(sa.Column('transfer_note', sa.Text(), nullable=True))
        batch.add_column(sa.Column('reply_note', sa.Text(), nullable=True))

    with op.batch_alter_table('handoff_items') as batch:
        batch.create_foreign_key('fk_handoff_items_proposed_to_users', 'users', ['proposed_to'], ['id'])
        batch.create_index('ix_handoff_items_owner_id', ['owner_id'])
        batch.create_index('ix_handoff_items_proposed_to', ['proposed_to'])

    parent = "(SELECT {} FROM handoffs h WHERE h.id = handoff_items.handoff_id)"
    # or accepted, resolved and returned: the receiver of a draft is responsible for it
    accepted = (f"handoff_id IN (SELECT id FROM handoffs WHERE {WAS_ACCEPTED} "
                "OR (responsible_id = assigned_to AND assigned_to != created_by))")
    op.execute(f"UPDATE handoff_items SET transfer_state = 'ACCEPTED' WHERE {accepted}")
    # nobody accepted: the sender (or whoever an admin put there) keeps the task, and it is
    # offered to the receiver
    op.execute(
        "UPDATE handoff_items SET transfer_state = 'PROPOSED', "
        f"owner_id = {parent.format('h.responsible_id')}, proposed_to = {parent.format('h.assigned_to')} "
        f"WHERE NOT {accepted}"
    )

    op.create_table(
        'handoff_facts',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('handoff_id', sa.String(length=36), nullable=False),
        sa.Column('kind', fact_kind, nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['handoff_id'], ['handoffs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_handoff_facts_handoff_id', 'handoff_facts', ['handoff_id'])

    op.create_table(
        'receiver_checks',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('handoff_id', sa.String(length=36), nullable=False),
        sa.Column('receiver_id', sa.String(length=36), nullable=False),
        sa.Column('content_version', sa.Integer(), nullable=False),
        sa.Column('status', check_status, nullable=False),
        sa.Column('budget', sa.Integer(), nullable=False),
        sa.Column('first_correct', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['handoff_id'], ['handoffs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['receiver_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_receiver_checks_handoff_id', 'receiver_checks', ['handoff_id'])
    op.create_index('ix_receiver_checks_receiver_id', 'receiver_checks', ['receiver_id'])
    op.create_index(
        'uq_receiver_checks_one_open', 'receiver_checks', ['handoff_id'], unique=True,
        sqlite_where=sa.text("status = 'OPEN'"), postgresql_where=sa.text("status = 'OPEN'"),
    )

    op.create_table(
        'receiver_check_questions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('check_id', sa.String(length=36), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('fact_ref', sa.String(length=80), nullable=False),
        sa.Column('kind', sa.String(length=40), nullable=False),
        sa.Column('field', sa.String(length=40), nullable=False),
        sa.Column('prompt', sa.Text(), nullable=False),
        sa.Column('options', sa.JSON(), nullable=False),
        sa.Column('correct_option_id', sa.String(length=36), nullable=False),
        sa.Column('is_follow_up', sa.Boolean(), nullable=False),
        sa.Column('selected_option_id', sa.String(length=36), nullable=True),
        sa.Column('is_correct', sa.Boolean(), nullable=True),
        sa.Column('source_line', sa.Text(), nullable=False),
        sa.Column('asked_at', sa.DateTime(), nullable=True),
        sa.Column('answered_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['check_id'], ['receiver_checks.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_receiver_check_questions_check_id', 'receiver_check_questions', ['check_id'])


def downgrade() -> None:
    """Facts and checks are dropped. New audit actions are renamed, keeping the name in the reason."""
    bind = op.get_bind()
    op.drop_table('receiver_check_questions')
    op.drop_table('receiver_checks')
    op.drop_table('handoff_facts')

    # After acceptance a proposal is only an offer: the owner has not changed. accepted_at
    # alone does not tell, because escalating and resolving clears it; the audit record stays.
    op.execute("UPDATE handoff_items SET owner_id = proposed_to "
               "WHERE transfer_state = 'PROPOSED' AND proposed_to IS NOT NULL "
               "AND handoff_id IN (SELECT h.id FROM handoffs h WHERE h.accepted_at IS NULL "
               "AND NOT EXISTS (SELECT 1 FROM audit_logs a WHERE a.entity_type = 'HANDOFF' "
               f"AND a.entity_id = h.id AND {IS_ACCEPT}))")

    with op.batch_alter_table('handoff_items') as batch:
        batch.drop_index('ix_handoff_items_proposed_to')
        batch.drop_index('ix_handoff_items_owner_id')
        batch.drop_constraint('fk_handoff_items_proposed_to_users', type_='foreignkey')
        for column in ('proposed_to', 'transfer_state', 'pending_decision', 'transfer_note', 'reply_note'):
            batch.drop_column(column)
        batch.alter_column('owner_id', new_column_name='assigned_to', existing_type=sa.String(length=36),
                           existing_nullable=False)

    with op.batch_alter_table('handoff_items') as batch:
        batch.create_index('ix_handoff_items_assigned_to', ['assigned_to'])

    with op.batch_alter_table('handoffs') as batch:
        batch.drop_index('ix_handoffs_responsible_id')
        batch.drop_constraint('fk_handoffs_responsible_id_users', type_='foreignkey')
        for column in ('illness_severity', 'allergy_status', 'responsible_id', 'content_version',
                       'acknowledged_warnings', 'override'):
            batch.drop_column(column)

    # the 0001 code cannot read the new names
    names = ", ".join(f"'{a}'" for a in NEW_ACTIONS)
    op.execute(
        "UPDATE audit_logs SET "
        "reason = '[' || CAST(action AS VARCHAR(20)) || '] ' || COALESCE(reason, ''), "
        "action = CASE CAST(action AS VARCHAR(20)) WHEN 'TASK_REASSIGN' THEN 'REASSIGN' "
        "WHEN 'ACCEPT_OVERRIDE' THEN 'ACCEPT' ELSE 'UPDATE' END "
        + ("::auditactionenum " if bind.dialect.name == 'postgresql' else "") +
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

    for enum in _enums():
        enum.drop(bind, checkfirst=True)
