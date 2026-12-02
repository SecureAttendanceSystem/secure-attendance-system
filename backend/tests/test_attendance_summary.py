from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.models.class_session import ClassSession
from app.models.enums import AttendanceStatus, SessionStatus
from app.services.attendance_summary import (
    AttendanceOutcome,
    OutcomeCounts,
    count_outcomes,
    counts_for_student,
    outcome_for,
    session_start,
    student_outcomes,
)

T0 = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)


def make_session(start=T0, **overrides):
    defaults = dict(
        id=uuid4(),
        course_id=uuid4(),
        status=SessionStatus.ENDED,
        actual_start=start,
        actual_end=start + timedelta(minutes=50),
        scheduled_start=None,
        created_at=start - timedelta(days=1),
    )
    defaults.update(overrides)
    return ClassSession(**defaults)


def test_each_record_status_maps_to_one_outcome():
    assert outcome_for(AttendanceStatus.PRESENT) == AttendanceOutcome.PRESENT
    assert outcome_for(AttendanceStatus.EXCUSED) == AttendanceOutcome.EXCUSED
    assert outcome_for(AttendanceStatus.FLAGGED) == AttendanceOutcome.PENDING_REVIEW
    assert outcome_for(AttendanceStatus.REJECTED) == AttendanceOutcome.ABSENT
    assert outcome_for(AttendanceStatus.ABSENT) == AttendanceOutcome.ABSENT


def test_no_record_means_absent():
    assert outcome_for(None) == AttendanceOutcome.ABSENT


def test_session_start_prefers_actual_then_scheduled_then_created():
    scheduled = T0 + timedelta(hours=1)
    created = T0 - timedelta(days=2)

    assert session_start(make_session(actual_start=T0, scheduled_start=scheduled)) == T0
    assert (
        session_start(make_session(actual_start=None, scheduled_start=scheduled))
        == scheduled
    )
    assert (
        session_start(
            make_session(actual_start=None, scheduled_start=None, created_at=created)
        )
        == created
    )


def test_sessions_before_enrollment_do_not_count():
    session = make_session(start=T0)

    assert counts_for_student(session, enrolled_at=T0 - timedelta(days=1))
    assert counts_for_student(session, enrolled_at=T0)
    assert not counts_for_student(session, enrolled_at=T0 + timedelta(minutes=1))


def test_student_outcomes_skip_early_sessions_and_fill_missing_records():
    before = make_session(start=T0)
    attended = make_session(start=T0 + timedelta(days=7))
    missed = make_session(start=T0 + timedelta(days=14))
    enrolled_at = T0 + timedelta(days=1)

    outcomes = student_outcomes(
        [before, attended, missed],
        {before.id: AttendanceStatus.PRESENT, attended.id: AttendanceStatus.PRESENT},
        enrolled_at,
    )

    assert outcomes == [AttendanceOutcome.PRESENT, AttendanceOutcome.ABSENT]


def test_count_outcomes_totals_each_outcome():
    counts = count_outcomes(
        [
            AttendanceOutcome.PRESENT,
            AttendanceOutcome.PRESENT,
            AttendanceOutcome.EXCUSED,
            AttendanceOutcome.ABSENT,
            AttendanceOutcome.PENDING_REVIEW,
        ]
    )

    assert counts == OutcomeCounts(
        total=5, present=2, excused=1, absent=1, pending_review=1
    )


def test_count_outcomes_of_nothing_is_all_zero():
    assert count_outcomes([]) == OutcomeCounts(
        total=0, present=0, excused=0, absent=0, pending_review=0
    )
