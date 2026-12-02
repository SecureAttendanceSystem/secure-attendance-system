from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.api.deps import get_db_session
from app.models.class_session import ClassSession
from app.models.course import Course, CourseInstructor, Enrollment
from app.models.enums import AttendanceStatus, SessionStatus
from app.models.user import User, UserRole

# Same token setup as test_courses.py: a throwaway signing key, with the
# Supabase JWKS lookup patched to return it.
SIGNING_KEY = ec.generate_private_key(ec.SECP256R1())

T0 = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)


class FakeSigningKey:
    def __init__(self, key):
        self.key = key


class FakeJWKClient:
    def get_signing_key_from_jwt(self, _token):
        return FakeSigningKey(SIGNING_KEY.public_key())


@pytest.fixture(autouse=True)
def fake_supabase_jwks(monkeypatch):
    monkeypatch.setattr(
        "app.security.supabase_auth._jwks_client", lambda _url: FakeJWKClient()
    )


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return list(self.rows)


class QueuedSession:
    """Stands in for a SQLAlchemy Session.

    session.get() looks up `objects`, keyed by (Model, primary key).
    Each scalars()/execute() call returns the next entry of `results`, so
    tests list the query results in the order the route runs its queries.
    """

    def __init__(self, user, objects=None, results=()):
        self.user = user
        self.objects = dict(objects or {})
        self.results = list(results)
        self.statements = []

    def get(self, model, pk):
        if model is User and pk == self.user.id:
            return self.user
        return self.objects.get((model, pk))

    def _next_result(self, statement):
        self.statements.append(statement)
        assert self.results, f"unexpected query: {statement}"
        return FakeResult(self.results.pop(0))

    def scalars(self, statement):
        return self._next_result(statement)

    def execute(self, statement):
        return self._next_result(statement)


def make_user(role=UserRole.STUDENT, **overrides):
    defaults = dict(
        id=uuid4(),
        email=f"{role.value}-{uuid4().hex[:6]}@unb.ca",
        full_name="Test User",
        role=role,
        is_active=True,
    )
    defaults.update(overrides)
    return User(**defaults)


def make_course(**overrides):
    defaults = dict(id=uuid4(), code="ENGG 4000", title="Capstone Design", term="2026FALL")
    defaults.update(overrides)
    return Course(**defaults)


def make_session(course, start, **overrides):
    defaults = dict(
        id=uuid4(),
        course_id=course.id,
        status=SessionStatus.ENDED,
        actual_start=start,
        actual_end=start + timedelta(minutes=50),
        scheduled_start=None,
        created_at=start - timedelta(days=1),
    )
    defaults.update(overrides)
    return ClassSession(**defaults)


def record(session_id, status, student_id=None, checked_in_at=None):
    """A row as returned by the routes' select(AttendanceRecord.<columns>) queries."""
    return SimpleNamespace(
        session_id=session_id,
        student_id=student_id,
        status=status,
        checked_in_at=checked_in_at,
    )


def use_session(app, session):
    app.dependency_overrides[get_db_session] = lambda: session
    return session


def auth_header(user):
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "aud": "authenticated",
            "role": "authenticated",
            "iat": now,
            "exp": now + timedelta(hours=1),
        },
        SIGNING_KEY,
        algorithm="ES256",
    )
    return {"Authorization": f"Bearer {token}"}


def teaching(professor, course, **extra):
    """session.get() objects for a course taught by `professor`."""
    return {
        (Course, course.id): course,
        (CourseInstructor, (course.id, professor.id)): CourseInstructor(
            course_id=course.id, professor_id=professor.id
        ),
        **extra,
    }


def counts(total=0, present=0, excused=0, absent=0, pending_review=0):
    return dict(
        total=total,
        present=present,
        excused=excused,
        absent=absent,
        pending_review=pending_review,
    )


# -- GET /me/attendance -------------------------------------------------------


def test_student_sees_totals_for_each_enrolled_course(app, client):
    student = make_user()
    fall = make_course(term="2026FALL")
    winter = make_course(code="ECE 3221", term="2027WINTER")
    s1 = make_session(fall, T0)
    s2 = make_session(fall, T0 + timedelta(days=7))
    s3 = make_session(fall, T0 + timedelta(days=14))
    s4 = make_session(winter, T0 + timedelta(days=60))
    session = use_session(
        app,
        QueuedSession(
            student,
            results=[
                [(winter, T0 - timedelta(days=1)), (fall, T0 - timedelta(days=1))],
                [s1, s2, s3, s4],
                [
                    record(s1.id, AttendanceStatus.PRESENT),
                    record(s2.id, AttendanceStatus.FLAGGED),
                    record(s4.id, AttendanceStatus.EXCUSED),
                ],
            ],
        ),
    )

    response = client.get("/me/attendance", headers=auth_header(student))

    assert response.status_code == 200
    body = response.json()
    assert [item["course"]["id"] for item in body] == [str(winter.id), str(fall.id)]
    assert body[0]["counts"] == counts(total=1, excused=1)
    assert body[1]["counts"] == counts(total=3, present=1, absent=1, pending_review=1)
    # The record query only asks for this student's records.
    assert student.id in session.statements[2].compile().params.values()


def test_student_with_no_courses_gets_an_empty_list(app, client):
    student = make_user()
    session = use_session(app, QueuedSession(student, results=[[]]))

    response = client.get("/me/attendance", headers=auth_header(student))

    assert response.status_code == 200
    assert response.json() == []
    assert len(session.statements) == 1


def test_course_with_no_ended_sessions_has_zero_totals(app, client):
    student = make_user()
    course = make_course()
    use_session(app, QueuedSession(student, results=[[(course, T0)], []]))

    response = client.get("/me/attendance", headers=auth_header(student))

    assert response.status_code == 200
    assert response.json()[0]["counts"] == counts()


def test_sessions_before_a_student_enrolled_are_not_counted(app, client):
    student = make_user()
    course = make_course()
    early = make_session(course, T0)
    later = make_session(course, T0 + timedelta(days=7))
    use_session(
        app,
        QueuedSession(
            student,
            results=[[(course, T0 + timedelta(days=1))], [early, later], []],
        ),
    )

    response = client.get("/me/attendance", headers=auth_header(student))

    assert response.json()[0]["counts"] == counts(total=1, absent=1)


@pytest.mark.parametrize("role", [UserRole.PROFESSOR, UserRole.ADMIN])
def test_staff_have_no_personal_attendance(app, client, role):
    user = make_user(role)
    use_session(app, QueuedSession(user))

    response = client.get("/me/attendance", headers=auth_header(user))

    assert response.status_code == 403


def test_attendance_requires_sign_in(app, client):
    use_session(app, QueuedSession(make_user()))

    response = client.get("/me/attendance")

    assert response.status_code == 401


# -- GET /me/attendance/courses/{course_id} ----------------------------------


def test_student_sees_each_session_outcome_for_a_course(app, client):
    student = make_user()
    course = make_course()
    newer = make_session(course, T0 + timedelta(days=7))
    older = make_session(course, T0)
    checked_in = T0 + timedelta(minutes=3)
    enrollment = Enrollment(course_id=course.id, student_id=student.id, enrolled_at=T0)
    use_session(
        app,
        QueuedSession(
            student,
            objects={(Enrollment, (course.id, student.id)): enrollment},
            results=[
                [newer, older],
                [record(older.id, AttendanceStatus.PRESENT, checked_in_at=checked_in)],
            ],
        ),
    )

    response = client.get(
        f"/me/attendance/courses/{course.id}", headers=auth_header(student)
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["session_id"] for item in body] == [str(newer.id), str(older.id)]
    assert body[0]["outcome"] == "absent"
    assert body[0]["checked_in_at"] is None
    assert body[1]["outcome"] == "present"
    assert datetime.fromisoformat(body[1]["checked_in_at"]) == checked_in
    assert datetime.fromisoformat(body[1]["ended_at"]) == older.actual_end


def test_course_history_is_paginated(app, client):
    student = make_user()
    course = make_course()
    enrollment = Enrollment(course_id=course.id, student_id=student.id, enrolled_at=T0)
    session = use_session(
        app,
        QueuedSession(
            student,
            objects={(Enrollment, (course.id, student.id)): enrollment},
            results=[[]],
        ),
    )

    response = client.get(
        f"/me/attendance/courses/{course.id}?limit=10&offset=20",
        headers=auth_header(student),
    )

    assert response.status_code == 200
    assert response.json() == []
    sql = str(session.statements[0])
    assert "LIMIT" in sql and "OFFSET" in sql
    assert {10, 20} <= set(session.statements[0].compile().params.values())


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_course_history_rejects_bad_pagination(app, client, query):
    student = make_user()
    use_session(app, QueuedSession(student))

    response = client.get(
        f"/me/attendance/courses/{uuid4()}?{query}", headers=auth_header(student)
    )

    assert response.status_code == 422


def test_course_history_is_not_found_when_not_enrolled(app, client):
    student = make_user()
    use_session(app, QueuedSession(student))

    response = client.get(
        f"/me/attendance/courses/{uuid4()}", headers=auth_header(student)
    )

    assert response.status_code == 404


# -- GET /courses/{course_id}/attendance/students ----------------------------


def test_professor_sees_totals_for_each_student(app, client):
    professor = make_user(UserRole.PROFESSOR)
    course = make_course()
    alice = make_user(full_name="Alice")
    bob = make_user(full_name="Bob")
    s1 = make_session(course, T0)
    s2 = make_session(course, T0 + timedelta(days=7))
    use_session(
        app,
        QueuedSession(
            professor,
            objects=teaching(professor, course),
            results=[
                [(alice, T0 - timedelta(days=1)), (bob, T0 + timedelta(days=1))],
                [s1, s2],
                [
                    record(s1.id, AttendanceStatus.PRESENT, student_id=alice.id),
                    record(s2.id, AttendanceStatus.REJECTED, student_id=alice.id),
                    record(s2.id, AttendanceStatus.PRESENT, student_id=bob.id),
                ],
            ],
        ),
    )

    response = client.get(
        f"/courses/{course.id}/attendance/students", headers=auth_header(professor)
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["full_name"] for item in body] == ["Alice", "Bob"]
    assert body[0]["counts"] == counts(total=2, present=1, absent=1)
    # Bob enrolled after the first session, so only the second one counts.
    assert body[1]["counts"] == counts(total=1, present=1)


def test_admin_sees_student_totals_for_any_course(app, client):
    admin = make_user(UserRole.ADMIN)
    course = make_course()
    use_session(
        app,
        QueuedSession(admin, objects={(Course, course.id): course}, results=[[]]),
    )

    response = client.get(
        f"/courses/{course.id}/attendance/students", headers=auth_header(admin)
    )

    assert response.status_code == 200
    assert response.json() == []


def test_professor_cannot_see_totals_for_a_course_they_do_not_teach(app, client):
    professor = make_user(UserRole.PROFESSOR)
    course = make_course()
    use_session(app, QueuedSession(professor, objects={(Course, course.id): course}))

    response = client.get(
        f"/courses/{course.id}/attendance/students", headers=auth_header(professor)
    )

    assert response.status_code == 404


def test_enrolled_student_cannot_see_classmates_totals(app, client):
    student = make_user()
    course = make_course()
    use_session(
        app,
        QueuedSession(
            student,
            objects={
                (Course, course.id): course,
                (Enrollment, (course.id, student.id)): Enrollment(
                    course_id=course.id, student_id=student.id, enrolled_at=T0
                ),
            },
        ),
    )

    response = client.get(
        f"/courses/{course.id}/attendance/students", headers=auth_header(student)
    )

    assert response.status_code == 403


# -- GET /courses/{course_id}/attendance/sessions ----------------------------


def test_professor_sees_totals_for_each_session(app, client):
    professor = make_user(UserRole.PROFESSOR)
    course = make_course()
    alice, bob, carol, gone = uuid4(), uuid4(), uuid4(), uuid4()
    newer = make_session(course, T0 + timedelta(days=7))
    older = make_session(course, T0)
    use_session(
        app,
        QueuedSession(
            professor,
            objects=teaching(professor, course),
            results=[
                [newer, older],
                [
                    SimpleNamespace(student_id=alice, enrolled_at=T0 - timedelta(days=1)),
                    SimpleNamespace(student_id=bob, enrolled_at=T0 - timedelta(days=1)),
                    # Carol enrolled between the two sessions.
                    SimpleNamespace(student_id=carol, enrolled_at=T0 + timedelta(days=1)),
                ],
                [
                    record(older.id, AttendanceStatus.PRESENT, student_id=alice),
                    record(older.id, AttendanceStatus.FLAGGED, student_id=bob),
                    record(newer.id, AttendanceStatus.PRESENT, student_id=alice),
                    record(newer.id, AttendanceStatus.EXCUSED, student_id=carol),
                    # A student who has since been unenrolled is ignored.
                    record(newer.id, AttendanceStatus.PRESENT, student_id=gone),
                ],
            ],
        ),
    )

    response = client.get(
        f"/courses/{course.id}/attendance/sessions", headers=auth_header(professor)
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["session_id"] for item in body] == [str(newer.id), str(older.id)]
    assert body[0]["counts"] == counts(total=3, present=1, excused=1, absent=1)
    assert body[1]["counts"] == counts(total=2, present=1, pending_review=1)


def test_course_with_no_ended_sessions_has_no_session_totals(app, client):
    professor = make_user(UserRole.PROFESSOR)
    course = make_course()
    session = use_session(
        app,
        QueuedSession(professor, objects=teaching(professor, course), results=[[]]),
    )

    response = client.get(
        f"/courses/{course.id}/attendance/sessions", headers=auth_header(professor)
    )

    assert response.status_code == 200
    assert response.json() == []
    assert len(session.statements) == 1


def test_session_totals_only_include_ended_sessions(app, client):
    professor = make_user(UserRole.PROFESSOR)
    course = make_course()
    session = use_session(
        app,
        QueuedSession(professor, objects=teaching(professor, course), results=[[]]),
    )

    client.get(
        f"/courses/{course.id}/attendance/sessions", headers=auth_header(professor)
    )

    # IN (...) parameters compile to a list, so flatten before checking.
    params = []
    for value in session.statements[0].compile().params.values():
        params.extend(value if isinstance(value, (list, tuple)) else [value])
    assert course.id in params
    assert SessionStatus.ENDED in params
