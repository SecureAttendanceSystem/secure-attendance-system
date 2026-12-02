"""create class sessions

Revision ID: 449d74e54dee
Revises: 3fbe8d41a96d
Create Date: 2026-11-30 00:00:19.402987
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '449d74e54dee'
down_revision: Union[str, Sequence[str], None] = '3fbe8d41a96d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('class_sessions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('course_id', sa.Uuid(), nullable=False),
    sa.Column('started_by', sa.Uuid(), nullable=True),
    sa.Column('scheduled_start', sa.DateTime(timezone=True), nullable=True),
    sa.Column('scheduled_end', sa.DateTime(timezone=True), nullable=True),
    sa.Column('actual_start', sa.DateTime(timezone=True), nullable=True),
    sa.Column('actual_end', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status', sa.Enum('scheduled', 'active', 'ended', 'cancelled', name='session_status', native_enum=False, create_constraint=True), server_default='scheduled', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('scheduled_end > scheduled_start', name=op.f('ck_class_sessions_time_order')),
    sa.ForeignKeyConstraint(['course_id'], ['courses.id'], name=op.f('fk_class_sessions_course_id_courses')),
    sa.ForeignKeyConstraint(['started_by'], ['users.id'], name=op.f('fk_class_sessions_started_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_class_sessions'))
    )
    op.create_index('ix_class_sessions_course_id_scheduled_start', 'class_sessions', ['course_id', 'scheduled_start'], unique=False)
    # At most one active session per course.
    op.create_index('uq_class_session_active_course', 'class_sessions', ['course_id'], unique=True, postgresql_where=sa.text("status = 'active'"))
    # Access goes through the FastAPI backend only; keep this table closed
    # to Supabase's public Data API, matching the other tables.
    op.execute('ALTER TABLE public.class_sessions ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_table('class_sessions')
