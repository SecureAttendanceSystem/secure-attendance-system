"""add one-time check-in challenges for face check-in

Revision ID: 7c3e9a1d5b20
Revises: 2f133dd50462
Create Date: 2026-12-02 22:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '7c3e9a1d5b20'
down_revision: Union[str, Sequence[str], None] = '2f133dd50462'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('check_in_challenges',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('session_id', sa.Uuid(), nullable=False),
    sa.Column('student_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['session_id'], ['class_sessions.id'], name=op.f('fk_check_in_challenges_session_id_class_sessions'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['student_id'], ['users.id'], name=op.f('fk_check_in_challenges_student_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_check_in_challenges'))
    )
    op.create_index('ix_check_in_challenges_session_id', 'check_in_challenges', ['session_id'], unique=False)
    # Same as every other table: no policies, so only the backend can reach it.
    op.execute('ALTER TABLE public.check_in_challenges ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_index('ix_check_in_challenges_session_id', table_name='check_in_challenges')
    op.drop_table('check_in_challenges')
