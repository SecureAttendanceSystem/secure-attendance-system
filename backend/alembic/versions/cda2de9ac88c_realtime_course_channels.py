"""let course members listen on their course's Realtime channel

Revision ID: cda2de9ac88c
Revises: 449d74e54dee
Create Date: 2026-12-02 00:00:00

The backend broadcasts session changes on the private channel
``course:{course_id}`` (app/services/realtime.py). Supabase Realtime checks
SELECT on realtime.messages before letting a browser join a private channel,
so this policy admits only active students enrolled in that course and its
instructors. There is no INSERT policy, so browsers can't send on these
channels; only the backend's service role key can.

On plain PostgreSQL (no realtime schema) this migration does nothing.
"""

from typing import Sequence, Union

from alembic import op


revision: str = "cda2de9ac88c"
down_revision: Union[str, Sequence[str], None] = "449d74e54dee"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

POLICY = "course members receive course broadcasts"


def _has_realtime() -> bool:
    bind = op.get_bind()
    return bool(
        bind.exec_driver_sql(
            "SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'realtime')"
        ).scalar()
    )


def upgrade() -> None:
    if not _has_realtime():
        return

    # A schema the Data API doesn't expose, so the function can't be called as an RPC.
    op.execute("CREATE SCHEMA IF NOT EXISTS private")
    op.execute("REVOKE ALL ON SCHEMA private FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA private TO authenticated")

    # SECURITY DEFINER because enrollments and course_instructors have RLS
    # with no policies: the listening user can't read them directly.
    op.execute(
        r"""
        CREATE OR REPLACE FUNCTION private.can_join_course_channel(topic text)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = ''
        AS $$
            SELECT CASE
                WHEN topic !~ '^course:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
                    THEN false
                ELSE EXISTS (
                    SELECT 1
                    FROM public.users u
                    WHERE u.id = (SELECT auth.uid())
                      AND u.is_active
                      AND (
                        EXISTS (
                            SELECT 1 FROM public.enrollments e
                            WHERE e.student_id = u.id
                              AND e.course_id = substr(topic, 8)::uuid
                        )
                        OR EXISTS (
                            SELECT 1 FROM public.course_instructors ci
                            WHERE ci.professor_id = u.id
                              AND ci.course_id = substr(topic, 8)::uuid
                        )
                      )
                )
            END
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION private.can_join_course_channel(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION private.can_join_course_channel(text) TO authenticated")

    op.execute(
        f"""
        CREATE POLICY "{POLICY}"
        ON realtime.messages
        FOR SELECT
        TO authenticated
        USING (
            realtime.messages.extension = 'broadcast'
            AND private.can_join_course_channel((SELECT realtime.topic()))
        )
        """
    )


def downgrade() -> None:
    if not _has_realtime():
        return
    op.execute(f'DROP POLICY IF EXISTS "{POLICY}" ON realtime.messages')
    op.execute("DROP FUNCTION IF EXISTS private.can_join_course_channel(text)")
    op.execute("DROP SCHEMA IF EXISTS private")
