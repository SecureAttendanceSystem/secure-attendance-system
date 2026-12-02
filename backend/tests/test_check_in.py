from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from app.models.attendance import AttendanceRecord
from app.models.audit_log import AuditLog
from app.models.class_session import ClassSession, SessionRequiredCheck
from app.models.course import CourseInstructor, Enrollment
from app.models.enums import AttendanceStatus, CheckKind, SessionStatus
from app.models.user import UserRole
from app.services import attendance_checks
from app.services.attendance_checks import CheckEvidence, CheckResult, ChecksUnavailable, run_checks
from tests.test_courses import (
    auth_header,
    fake_supabase_jwks,  # noqa: F401: autouse fixture
    make_user,
    use_session,
)
from tests.test_sessions import SessionFake

RESULT_FIELDS = {"session_id", "status", "reason", "checked_in_at"}


@pytest.fixture(autouse=True)
def verifiers(monkeypatch):
    """Start every test with no verifiers registered; tests add the ones they need."""
    registry = {}
    monkeypatch.setattr(attendance_checks, "VERIFIERS", registry)
    return registry


def passing(_db, _student, _session, _evidence):
    return CheckResult(AttendanceStatus.PRESENT)


def flagging(reason):
    return lambda _db, _student, _session, _evidence: CheckResult(AttendanceStatus.FLAGGED, reason)


def failing(reason):
    return lambda _db, _student, _session, _evidence: CheckResult(AttendanceStatus.FAILED, reason)


def make_open_session(checks=(), status=SessionStatus.ACTIVE):
    return ClassSession(
        id=uuid4(),
        course_id=uuid4(),
        status=status,
        actual_start=datetime.now(timezone.utc),
        required_checks=[SessionRequiredCheck(check_kind=kind) for kind in checks],
    )


def set_up(app, *, role=UserRole.STUDENT, enrolled=True, checks=(), status=SessionStatus.ACTIVE,
           existing=None):
    """Return the caller, the session and the fake database."""
    user = make_user(role)
    class_session = make_open_session(checks, status)
    objects = {(ClassSession, class_session.id): class_session}
    if enrolled:
        membership = Enrollment if role == UserRole.STUDENT else CourseInstructor
        objects[(membership, (class_session.course_id, user.id))] = object()
    listed = [existing] if existing is not None else []
    db = use_session(app, SessionFake(user, objects, listed=listed))
    return user, class_session, db


def url(class_session):
    return f"/courses/{class_session.course_id}/sessions/{class_session.id}/check-in"


def existing_record(student, class_session, status):
    return AttendanceRecord(
        id=uuid4(), session_id=class_session.id, student_id=student.id, status=status,
        reason="Face match failed", checked_in_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def records(db):
    return [obj for obj in db.added if isinstance(obj, AttendanceRecord)]


def audits(db):
    return [obj for obj in db.added if isinstance(obj, AuditLog)]


# -- Recording attendance -----------------------------------------------------


def test_student_checks_in_to_a_session_with_no_extra_checks(app, client, settings):
    student, class_session, db = set_up(app)

    response = client.post(url(class_session), headers=auth_header(settings, student))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == RESULT_FIELDS
    assert body["session_id"] == str(class_session.id)
    assert body["status"] == "present"
    assert body["reason"] is None
    assert db.committed
    [record] = records(db)
    assert (record.session_id, record.student_id) == (class_session.id, student.id)
    assert record.status == AttendanceStatus.PRESENT


def test_passing_every_required_check_records_present(app, client, settings, verifiers):
    verifiers[CheckKind.GPS] = passing
    verifiers[CheckKind.QR] = passing
    student, class_session, db = set_up(app, checks=[CheckKind.GPS, CheckKind.QR])

    response = client.post(url(class_session), headers=auth_header(settings, student))

    assert response.status_code == 200
    assert response.json()["status"] == "present"
    assert records(db)[0].status == AttendanceStatus.PRESENT


def test_only_the_required_checks_run(app, client, settings, verifiers):
    ran = []
    verifiers[CheckKind.QR] = lambda *_: ran.append("qr") or CheckResult(AttendanceStatus.PRESENT)
    verifiers[CheckKind.GPS] = lambda *_: ran.append("gps") or CheckResult(AttendanceStatus.PRESENT)
    student, class_session, _db = set_up(app, checks=[CheckKind.GPS])

    client.post(url(class_session), headers=auth_header(settings, student))

    assert ran == ["gps"]


def test_a_failed_check_is_recorded_as_failed(app, client, settings, verifiers):
    verifiers[CheckKind.GPS] = passing
    verifiers[CheckKind.QR] = failing("QR code expired")
    student, class_session, db = set_up(app, checks=[CheckKind.GPS, CheckKind.QR])

    response = client.post(url(class_session), headers=auth_header(settings, student))

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert response.json()["reason"] == "QR code expired"
    [record] = records(db)
    assert (record.status, record.reason) == (AttendanceStatus.FAILED, "QR code expired")


def test_a_flagged_check_is_recorded_for_review(app, client, settings, verifiers):
    verifiers[CheckKind.GPS] = flagging("Face match below threshold")
    student, class_session, db = set_up(app, checks=[CheckKind.GPS])

    response = client.post(url(class_session), headers=auth_header(settings, student))

    assert response.json()["status"] == "flagged"
    assert records(db)[0].status == AttendanceStatus.FLAGGED


def test_check_ins_are_audited(app, client, settings):
    student, class_session, db = set_up(app)

    client.post(url(class_session), headers=auth_header(settings, student))

    [entry] = audits(db)
    assert (entry.action, entry.actor_id) == ("attendance.check_in", student.id)
    assert entry.entity_type == "attendance_record"
    assert entry.entity_id == str(records(db)[0].id)
    assert entry.details == {
        "course_id": str(class_session.course_id),
        "session_id": str(class_session.id),
        "status": "present",
        "retry": False,
    }


# -- Missing verifiers fail closed ----------------------------------------------


def test_a_required_check_without_a_verifier_refuses_the_check_in(app, client, settings, verifiers):
    verifiers[CheckKind.QR] = passing
    student, class_session, db = set_up(app, checks=[CheckKind.GPS, CheckKind.QR])

    response = client.post(url(class_session), headers=auth_header(settings, student))

    assert response.status_code == 501
    assert "gps" in response.json()["detail"]
    assert not db.committed
    assert db.added == []


def test_no_check_runs_when_one_is_unavailable(verifiers):
    ran = []
    verifiers[CheckKind.QR] = lambda *_: ran.append("qr") or CheckResult(AttendanceStatus.PRESENT)
    class_session = make_open_session([CheckKind.FACE, CheckKind.QR])

    with pytest.raises(ChecksUnavailable) as raised:
        run_checks(None, make_user(), class_session, CheckEvidence())

    assert raised.value.kinds == [CheckKind.FACE]
    assert ran == []


# -- Duplicates and retries -----------------------------------------------------


def test_checking_in_again_after_present_is_a_conflict(app, client, settings):
    user = make_user()
    class_session = make_open_session()
    present = existing_record(user, class_session, AttendanceStatus.PRESENT)
    db = use_session(app, SessionFake(user, {
        (ClassSession, class_session.id): class_session,
        (Enrollment, (class_session.course_id, user.id)): object(),
    }, listed=[present]))

    response = client.post(url(class_session), headers=auth_header(settings, user))

    assert response.status_code == 409
    assert present.status == AttendanceStatus.PRESENT
    assert not db.committed
    assert db.added == []


@pytest.mark.parametrize("earlier", [AttendanceStatus.FAILED, AttendanceStatus.FLAGGED])
def test_a_retry_updates_the_same_record(app, client, settings, earlier):
    user = make_user()
    class_session = make_open_session()
    record = existing_record(user, class_session, earlier)
    first_attempt_at = record.checked_in_at
    db = use_session(app, SessionFake(user, {
        (ClassSession, class_session.id): class_session,
        (Enrollment, (class_session.course_id, user.id)): object(),
    }, listed=[record]))

    response = client.post(url(class_session), headers=auth_header(settings, user))

    assert response.status_code == 200
    assert response.json()["status"] == "present"
    assert records(db) == []  # no second row
    assert record.status == AttendanceStatus.PRESENT
    assert record.reason is None
    assert record.checked_in_at > first_attempt_at
    [entry] = audits(db)
    assert entry.details["retry"] is True
    assert entry.entity_id == str(record.id)


def test_two_first_check_ins_at_once_is_a_conflict(app, client, settings):
    student, class_session, db = set_up(app)
    db.commit_error = IntegrityError("", "", Exception())

    response = client.post(url(class_session), headers=auth_header(settings, student))

    assert response.status_code == 409
    assert db.rolled_back


def test_the_record_lookup_locks_the_row(app, client, settings):
    student, class_session, db = set_up(app)

    client.post(url(class_session), headers=auth_header(settings, student))

    # A quick unlocked look first, then the locked read the write depends on.
    *_, lookup = db.statements
    sql = str(lookup.compile(dialect=postgresql.dialect()))
    assert "FROM attendance_records" in sql
    assert "FOR UPDATE" in sql


def test_one_record_per_student_per_session():
    constraints = {c.name for c in AttendanceRecord.__table__.constraints}
    assert "uq_attendance_records_session_student" in constraints


# -- Session state --------------------------------------------------------------


@pytest.mark.parametrize(
    "closed", [SessionStatus.ENDED, SessionStatus.CANCELLED, SessionStatus.SCHEDULED]
)
def test_checking_in_to_a_session_that_is_not_open_is_a_conflict(app, client, settings, closed):
    student, class_session, db = set_up(app, status=closed)

    response = client.post(url(class_session), headers=auth_header(settings, student))

    assert response.status_code == 409
    assert not db.committed
    assert db.added == []


def test_checking_in_to_another_courses_session_is_not_found(app, client, settings):
    student, class_session, db = set_up(app)
    other_course = uuid4()
    db.objects[(Enrollment, (other_course, student.id))] = object()

    response = client.post(
        f"/courses/{other_course}/sessions/{class_session.id}/check-in",
        headers=auth_header(settings, student),
    )

    assert response.status_code == 404
    assert db.added == []


def test_checking_in_to_an_unknown_session_is_not_found(app, client, settings):
    student, class_session, db = set_up(app)

    response = client.post(
        f"/courses/{class_session.course_id}/sessions/{uuid4()}/check-in",
        headers=auth_header(settings, student),
    )

    assert response.status_code == 404
    assert db.added == []


# -- Who can check in -----------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "enrolled", "expected"),
    [
        (UserRole.STUDENT, False, 404),
        (UserRole.PROFESSOR, True, 403),
        (UserRole.ADMIN, False, 403),
    ],
)
def test_others_cannot_check_in(app, client, settings, role, enrolled, expected):
    user, class_session, db = set_up(app, role=role, enrolled=enrolled)

    response = client.post(url(class_session), headers=auth_header(settings, user))

    assert response.status_code == expected
    assert db.added == []


def test_checking_in_needs_a_token(app, client):
    _student, class_session, db = set_up(app)

    response = client.post(url(class_session))

    assert response.status_code == 401
    assert db.added == []


# -- Combining results ----------------------------------------------------------


def test_a_failed_check_outweighs_a_flagged_one(verifiers):
    verifiers[CheckKind.FACE] = flagging("Face match below threshold")
    verifiers[CheckKind.GPS] = failing("Outside the classroom")
    class_session = make_open_session([CheckKind.GPS, CheckKind.FACE])

    result = run_checks(None, make_user(), class_session, CheckEvidence())

    assert result.status == AttendanceStatus.FAILED
    assert result.reason == "Face match below threshold; Outside the classroom"


def test_long_reasons_fit_the_column(verifiers):
    verifiers[CheckKind.FACE] = failing("x" * 150)
    verifiers[CheckKind.QR] = failing("y" * 150)
    class_session = make_open_session([CheckKind.FACE, CheckKind.QR])

    result = run_checks(None, make_user(), class_session, CheckEvidence())

    assert len(result.reason) == 200


# -- GET .../check-in (the student's own result) --------------------------------


def test_student_sees_their_own_result(app, client, settings):
    user = make_user()
    class_session = make_open_session()
    record = existing_record(user, class_session, AttendanceStatus.FLAGGED)
    use_session(app, SessionFake(user, {
        (ClassSession, class_session.id): class_session,
        (Enrollment, (class_session.course_id, user.id)): object(),
    }, listed=[record]))

    response = client.get(url(class_session), headers=auth_header(settings, user))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == RESULT_FIELDS
    assert (body["status"], body["reason"]) == ("flagged", "Face match failed")


def test_own_result_is_null_before_checking_in(app, client, settings):
    student, class_session, db = set_up(app)

    response = client.get(url(class_session), headers=auth_header(settings, student))

    assert response.status_code == 200
    assert response.json() is None
    [lookup] = db.statements
    sql = str(lookup.compile(dialect=postgresql.dialect()))
    assert "attendance_records.student_id" in sql  # only their own row
    assert "FOR UPDATE" not in sql


def test_own_result_is_still_shown_after_the_session_ends(app, client, settings):
    student, class_session, _db = set_up(app, status=SessionStatus.ENDED)

    response = client.get(url(class_session), headers=auth_header(settings, student))

    assert response.status_code == 200


@pytest.mark.parametrize(
    ("role", "enrolled", "expected"),
    [
        (UserRole.STUDENT, False, 404),
        (UserRole.PROFESSOR, True, 403),
        (UserRole.ADMIN, False, 403),
    ],
)
def test_others_cannot_read_a_check_in(app, client, settings, role, enrolled, expected):
    user, class_session, _db = set_up(app, role=role, enrolled=enrolled)

    response = client.get(url(class_session), headers=auth_header(settings, user))

    assert response.status_code == expected


def test_reading_another_courses_session_is_not_found(app, client, settings):
    student, class_session, db = set_up(app)
    other_course = uuid4()
    db.objects[(Enrollment, (other_course, student.id))] = object()

    response = client.get(
        f"/courses/{other_course}/sessions/{class_session.id}/check-in",
        headers=auth_header(settings, student),
    )

    assert response.status_code == 404
