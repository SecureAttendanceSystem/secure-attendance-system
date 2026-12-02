from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.audit_log import AuditLog
from app.models.class_session import ClassSession
from app.models.course import CourseInstructor, Enrollment
from app.models.enums import AttendanceStatus, SessionStatus
from app.models.user import UserRole
from tests.test_courses import (
    FakeScalarResult,
    FakeSession,
    auth_header,
    fake_supabase_jwks,  # noqa: F401: autouse fixture
    make_user,
    use_session,
)


class FakeResult(FakeScalarResult):
    def first(self):
        return self.rows[0] if self.rows else None


class SessionFake(FakeSession):
    def scalars(self, statement):
        self.statements.append(statement)
        return FakeResult(self.listed)

    def get(self, model, pk, **_options):
        return super().get(model, pk)

    def add(self, obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid4()
        self.added.append(obj)


@pytest.fixture(autouse=True)
def published(monkeypatch):
    """Record broadcasts instead of calling Supabase."""
    events = []
    monkeypatch.setattr(
        "app.api.routes.sessions.publish_session_event",
        lambda _settings, class_session, event: events.append((event, class_session)),
    )
    return events


# Who is calling, and whether they belong to the course.
CALLERS = {
    "course professor": (UserRole.PROFESSOR, CourseInstructor),
    "other professor": (UserRole.PROFESSOR, None),
    "enrolled student": (UserRole.STUDENT, Enrollment),
    "unenrolled student": (UserRole.STUDENT, None),
    "admin": (UserRole.ADMIN, None),
}


def set_up(app, caller, listed=None):
    """Return the caller, a course ID and the fake database."""
    role, membership = CALLERS[caller]
    user = make_user(role)
    course_id = uuid4()
    objects = {(membership, (course_id, user.id)): object()} if membership else {}
    db = use_session(app, SessionFake(user, objects, listed=listed))
    return user, course_id, db


SESSION_FIELDS = {"id", "course_id", "status", "actual_start", "actual_end", "required_checks"}


def make_session(course_id=None, status=SessionStatus.ACTIVE):
    return ClassSession(
        id=uuid4(),
        course_id=course_id or uuid4(),
        status=status,
        actual_start=datetime.now(timezone.utc),
    )


# -- POST /courses/{course_id}/sessions ---------------------------------------


def test_professor_starts_a_session(app, client, settings, published):
    professor, course_id, db = set_up(app, "course professor")

    response = client.post(
        f"/courses/{course_id}/sessions", headers=auth_header(settings, professor)
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == SESSION_FIELDS
    assert body["course_id"] == str(course_id)
    assert body["status"] == "active"
    assert body["actual_start"] is not None
    assert db.committed
    assert body["required_checks"] == []
    assert db.added[0].started_by == professor.id
    assert published == [("session_started", db.added[0])]


@pytest.mark.parametrize(
    ("caller", "expected"),
    [
        ("other professor", 404),
        ("enrolled student", 403),
        ("unenrolled student", 403),
        ("admin", 403),
    ],
)
def test_others_cannot_start_a_session(app, client, settings, caller, expected):
    user, course_id, db = set_up(app, caller)

    response = client.post(
        f"/courses/{course_id}/sessions", headers=auth_header(settings, user)
    )

    assert response.status_code == expected
    assert db.added == []


def test_starting_a_session_saves_the_required_checks(app, client, settings):
    professor, course_id, db = set_up(app, "course professor")

    response = client.post(
        f"/courses/{course_id}/sessions",
        headers=auth_header(settings, professor),
        json={"required_checks": ["qr", "face"]},
    )

    assert response.status_code == 201
    assert response.json()["required_checks"] == ["face", "qr"]
    saved = db.added[0].required_checks
    assert sorted(check.check_kind.value for check in saved) == ["face", "qr"]


@pytest.mark.parametrize(
    "body",
    [
        {"required_checks": ["face", "face"]},
        {"required_checks": ["fingerprint"]},
        {"required_checks": ["face"], "extra": True},
    ],
)
def test_bad_required_checks_are_rejected(app, client, settings, published, body):
    professor, course_id, db = set_up(app, "course professor")

    response = client.post(
        f"/courses/{course_id}/sessions", headers=auth_header(settings, professor), json=body
    )

    assert response.status_code == 422
    assert db.added == []
    assert published == []


def test_starting_a_session_is_audited(app, client, settings):
    professor, course_id, db = set_up(app, "course professor")

    client.post(
        f"/courses/{course_id}/sessions",
        headers=auth_header(settings, professor),
        json={"required_checks": ["gps"]},
    )

    class_session, entry = db.added
    assert isinstance(entry, AuditLog)
    assert entry.action == "session.start"
    assert entry.actor_id == professor.id
    assert entry.entity_type == "class_session"
    assert entry.entity_id == str(class_session.id)
    assert entry.details == {"course_id": str(course_id), "required_checks": ["gps"]}
    assert db.committed  # saved together with the session


def test_starting_a_session_needs_a_token(app, client):
    _, course_id, db = set_up(app, "course professor")

    response = client.post(f"/courses/{course_id}/sessions")

    assert response.status_code == 401
    assert db.added == []


def test_starting_a_second_session_is_a_conflict(app, client, settings, published):
    professor, course_id, db = set_up(app, "course professor")
    db.commit_error = IntegrityError("", "", Exception())

    response = client.post(
        f"/courses/{course_id}/sessions", headers=auth_header(settings, professor)
    )

    assert response.status_code == 409
    assert db.rolled_back
    assert published == []


def test_only_one_active_session_is_allowed_per_course():
    index = next(i for i in ClassSession.__table__.indexes if i.unique)

    assert [column.name for column in index.columns] == ["course_id"]
    assert str(index.dialect_options["postgresql"]["where"]) == "status = 'active'"


# -- GET /courses/{course_id}/sessions/active ---------------------------------


@pytest.mark.parametrize("caller", ["course professor", "enrolled student"])
def test_members_see_the_active_session(app, client, settings, caller):
    open_session = make_session()
    user, course_id, db = set_up(app, caller, listed=[open_session])

    response = client.get(
        f"/courses/{course_id}/sessions/active", headers=auth_header(settings, user)
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) == SESSION_FIELDS
    assert body["id"] == str(open_session.id)
    # Only this course's active session is looked up.
    params = db.statements[0].compile().params
    assert params == {"course_id_1": course_id, "status_1": SessionStatus.ACTIVE}


def test_no_active_session_returns_null(app, client, settings):
    student, course_id, _ = set_up(app, "enrolled student")

    response = client.get(
        f"/courses/{course_id}/sessions/active", headers=auth_header(settings, student)
    )

    assert response.status_code == 200
    assert response.json() is None


@pytest.mark.parametrize(
    ("caller", "expected"),
    [("other professor", 404), ("unenrolled student", 404), ("admin", 403)],
)
def test_outsiders_cannot_see_the_active_session(app, client, settings, caller, expected):
    user, course_id, db = set_up(app, caller, listed=[make_session()])

    response = client.get(
        f"/courses/{course_id}/sessions/active", headers=auth_header(settings, user)
    )

    assert response.status_code == expected
    assert db.statements == []


def test_seeing_the_active_session_needs_a_token(app, client):
    _, course_id, _ = set_up(app, "enrolled student", listed=[make_session()])

    assert client.get(f"/courses/{course_id}/sessions/active").status_code == 401


# -- POST /courses/{course_id}/sessions/{session_id}/end ----------------------


def set_up_end(app, caller, status=SessionStatus.ACTIVE):
    user, course_id, db = set_up(app, caller)
    open_session = make_session(course_id, status)
    db.objects[(ClassSession, open_session.id)] = open_session
    return user, open_session, db


def end_url(class_session):
    return f"/courses/{class_session.course_id}/sessions/{class_session.id}/end"


def test_professor_ends_a_session(app, client, settings, published):
    professor, open_session, db = set_up_end(app, "course professor")

    response = client.post(end_url(open_session), headers=auth_header(settings, professor))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == SESSION_FIELDS
    assert body["status"] == "ended"
    assert body["actual_end"] is not None
    assert db.committed
    assert published == [("session_ended", open_session)]
    [entry] = [obj for obj in db.added if isinstance(obj, AuditLog)]
    assert (entry.action, entry.actor_id) == ("session.end", professor.id)
    assert entry.entity_id == str(open_session.id)


@pytest.mark.parametrize("ended", [SessionStatus.ENDED, SessionStatus.CANCELLED])
def test_ending_a_closed_session_is_a_conflict(app, client, settings, published, ended):
    professor, closed_session, db = set_up_end(app, "course professor", ended)

    response = client.post(end_url(closed_session), headers=auth_header(settings, professor))

    assert response.status_code == 409
    assert closed_session.status == ended
    assert closed_session.actual_end is None
    assert not db.committed
    assert db.added == []  # nothing audited
    assert published == []


def test_ending_twice_is_a_conflict(app, client, settings, published):
    professor, open_session, db = set_up_end(app, "course professor")
    headers = auth_header(settings, professor)

    first = client.post(end_url(open_session), headers=headers)
    ended_at = open_session.actual_end
    second = client.post(end_url(open_session), headers=headers)

    assert (first.status_code, second.status_code) == (200, 409)
    assert open_session.actual_end == ended_at
    assert len(published) == 1
    assert len([obj for obj in db.added if isinstance(obj, AuditLog)]) == 1


@pytest.mark.parametrize(
    ("caller", "expected"),
    [
        ("other professor", 404),
        ("enrolled student", 403),
        ("unenrolled student", 403),
        ("admin", 403),
    ],
)
def test_others_cannot_end_a_session(app, client, settings, published, caller, expected):
    user, open_session, db = set_up_end(app, caller)

    response = client.post(end_url(open_session), headers=auth_header(settings, user))

    assert response.status_code == expected
    assert open_session.status == SessionStatus.ACTIVE
    assert not db.committed
    assert published == []


def test_ending_a_session_needs_a_token(app, client):
    _, open_session, _ = set_up_end(app, "course professor")

    assert client.post(end_url(open_session)).status_code == 401
    assert open_session.status == SessionStatus.ACTIVE


def test_ending_another_courses_session_is_not_found(app, client, settings):
    professor, course_id, db = set_up(app, "course professor")
    elsewhere = make_session()  # a different course
    db.objects[(ClassSession, elsewhere.id)] = elsewhere

    response = client.post(
        f"/courses/{course_id}/sessions/{elsewhere.id}/end",
        headers=auth_header(settings, professor),
    )

    assert response.status_code == 404
    assert elsewhere.status == SessionStatus.ACTIVE


def test_ending_an_unknown_session_is_not_found(app, client, settings):
    professor, course_id, _ = set_up(app, "course professor")

    response = client.post(
        f"/courses/{course_id}/sessions/{uuid4()}/end",
        headers=auth_header(settings, professor),
    )

    assert response.status_code == 404


# -- GET /courses/{course_id}/sessions/{session_id}/attendance ----------------

ENTRY_FIELDS = {"student_id", "full_name", "checked_in_at", "reason"}


def attendance_url(class_session):
    return f"/courses/{class_session.course_id}/sessions/{class_session.id}/attendance"


def test_professor_sees_attendance_grouped_by_result(app, client, settings):
    professor, open_session, db = set_up_end(app, "course professor")
    now = datetime.now(timezone.utc)
    ana, ben, cy = uuid4(), uuid4(), uuid4()
    db.rows = [
        (ana, "Ana Present", AttendanceStatus.PRESENT, now, None),
        (ben, "Ben Flagged", AttendanceStatus.FLAGGED, now, "Location could not be confirmed"),
        (cy, "Cy Failed", AttendanceStatus.FAILED, now, "Face match failed"),
    ]

    response = client.get(attendance_url(open_session), headers=auth_header(settings, professor))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"session", "present", "flagged", "failed"}
    assert body["session"]["id"] == str(open_session.id)
    assert [e["student_id"] for e in body["present"]] == [str(ana)]
    assert body["present"][0]["checked_in_at"] is not None
    assert body["flagged"][0]["reason"] == "Location could not be confirmed"
    assert body["failed"][0]["reason"] == "Face match failed"
    for group in ("present", "flagged", "failed"):
        for entry in body[group]:
            assert set(entry) == ENTRY_FIELDS


def test_attendance_never_loads_face_data(app, client, settings):
    professor, open_session, db = set_up_end(app, "course professor")

    client.get(attendance_url(open_session), headers=auth_header(settings, professor))

    [statement] = db.statements
    sql = str(statement).lower()
    assert "embedding" not in sql
    assert "student_face" not in sql
    assert statement.compile().params == {"session_id_1": open_session.id}


def test_attendance_of_an_ended_session_is_still_listed(app, client, settings):
    professor, closed_session, _ = set_up_end(app, "course professor", SessionStatus.ENDED)

    response = client.get(attendance_url(closed_session), headers=auth_header(settings, professor))

    assert response.status_code == 200
    body = response.json()
    assert body["session"]["status"] == "ended"
    assert (body["present"], body["flagged"], body["failed"]) == ([], [], [])


@pytest.mark.parametrize(
    ("caller", "expected"),
    [
        ("other professor", 404),
        ("enrolled student", 403),
        ("unenrolled student", 403),
        ("admin", 403),
    ],
)
def test_others_cannot_list_attendance(app, client, settings, caller, expected):
    user, open_session, db = set_up_end(app, caller)

    response = client.get(attendance_url(open_session), headers=auth_header(settings, user))

    assert response.status_code == expected
    assert db.statements == []


def test_listing_attendance_needs_a_token(app, client):
    _, open_session, db = set_up_end(app, "course professor")

    assert client.get(attendance_url(open_session)).status_code == 401
    assert db.statements == []


def test_listing_another_courses_attendance_is_not_found(app, client, settings):
    professor, course_id, db = set_up(app, "course professor")
    elsewhere = make_session()
    db.objects[(ClassSession, elsewhere.id)] = elsewhere

    response = client.get(
        f"/courses/{course_id}/sessions/{elsewhere.id}/attendance",
        headers=auth_header(settings, professor),
    )

    assert response.status_code == 404
    assert db.statements == []
