from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models.attendance import AttendanceRecord
from app.models.check_in_challenge import CheckInChallenge
from app.models.class_session import ClassSession, SessionRequiredCheck
from app.models.course import Enrollment
from app.models.enums import AttendanceStatus, CheckKind, SessionStatus
from app.models.student_face_embedding import StudentFaceEmbedding
from app.models.user import UserRole
from app.services.attendance_checks import cosine_distance
from app.services.face_embedding import MODEL
from tests.test_courses import (
    auth_header,
    fake_supabase_jwks,  # noqa: F401: autouse fixture
    make_user,
    use_session,
)
from tests.test_sessions import SessionFake


def unit(index, size=512):
    vector = [0.0] * size
    vector[index] = 1.0
    return vector


ENROLLED = unit(0)
SAME_FACE = unit(0)
OTHER_FACE = unit(1)  # cosine distance 1.0 from ENROLLED

PHOTO = {"photo": ("selfie.jpg", b"jpeg bytes", "image/jpeg")}


@pytest.fixture
def photo_embedding(monkeypatch):
    """Stand in for DeepFace: the next photo produces this embedding (or raises)."""
    state = {"embedding": SAME_FACE, "error": None, "calls": 0}

    def fake_extract(_photo):
        state["calls"] += 1
        if state["error"] is not None:
            raise state["error"]
        return state["embedding"]

    monkeypatch.setattr("app.api.routes.sessions.extract_face_embedding", fake_extract)
    return state


def set_up(app, *, enrolled_face=ENROLLED, model=MODEL, status=SessionStatus.ACTIVE,
           role=UserRole.STUDENT, existing=None):
    """A student enrolled in a course whose open session requires face."""
    student = make_user(role)
    class_session = ClassSession(
        id=uuid4(), course_id=uuid4(), status=status,
        actual_start=datetime.now(timezone.utc),
        required_checks=[SessionRequiredCheck(check_kind=CheckKind.FACE)],
    )
    objects = {
        (ClassSession, class_session.id): class_session,
        (Enrollment, (class_session.course_id, student.id)): object(),
    }
    if enrolled_face is not None:
        objects[(StudentFaceEmbedding, student.id)] = StudentFaceEmbedding(
            student_id=student.id, embedding=enrolled_face, model_name=model
        )
    db = use_session(app, SessionFake(student, objects, listed=[existing] if existing else []))
    return student, class_session, db


def add_challenge(db, student, class_session, *, expires_in=60, used=False):
    now = datetime.now(timezone.utc)
    challenge = CheckInChallenge(
        id=uuid4(), session_id=class_session.id, student_id=student.id,
        expires_at=now + timedelta(seconds=expires_in), used_at=now if used else None,
    )
    db.objects[(CheckInChallenge, challenge.id)] = challenge
    return challenge


def check_in_url(class_session):
    return f"/courses/{class_session.course_id}/sessions/{class_session.id}/check-in"


def challenge_url(class_session):
    return check_in_url(class_session) + "/challenge"


def check_in(client, settings, student, class_session, challenge, files=PHOTO):
    return client.post(
        check_in_url(class_session),
        headers=auth_header(settings, student),
        data={"challenge": str(challenge.id)} if challenge else {},
        files=files,
    )


def records(db):
    return [obj for obj in db.added if isinstance(obj, AttendanceRecord)]


# -- Issuing a challenge --------------------------------------------------------


def test_student_gets_a_one_time_challenge(app, client, settings):
    student, class_session, db = set_up(app)

    response = client.post(challenge_url(class_session), headers=auth_header(settings, student))

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"challenge_id", "expires_at"}
    [challenge] = [obj for obj in db.added if isinstance(obj, CheckInChallenge)]
    assert str(challenge.id) == body["challenge_id"]
    assert (challenge.student_id, challenge.session_id) == (student.id, class_session.id)
    assert challenge.used_at is None
    lifetime = challenge.expires_at - datetime.now(timezone.utc)
    assert timedelta(seconds=50) < lifetime <= timedelta(seconds=60)
    assert db.committed


@pytest.mark.parametrize("closed", [SessionStatus.ENDED, SessionStatus.SCHEDULED])
def test_no_challenge_for_a_session_that_is_not_open(app, client, settings, closed):
    student, class_session, db = set_up(app, status=closed)

    response = client.post(challenge_url(class_session), headers=auth_header(settings, student))

    assert response.status_code == 409
    assert db.added == []


def test_no_challenge_once_present(app, client, settings):
    student = make_user()
    present = AttendanceRecord(id=uuid4(), session_id=uuid4(), student_id=student.id,
                               status=AttendanceStatus.PRESENT)
    _, class_session, db = set_up(app, existing=present)

    response = client.post(challenge_url(class_session), headers=auth_header(settings, db.user))

    assert response.status_code == 409
    assert db.added == []


def test_no_challenge_for_a_professor(app, client, settings):
    professor, class_session, db = set_up(app, role=UserRole.PROFESSOR)

    response = client.post(challenge_url(class_session), headers=auth_header(settings, professor))

    assert response.status_code == 403
    assert db.added == []


def test_no_challenge_for_an_unenrolled_student(app, client, settings):
    _, class_session, db = set_up(app)
    outsider = make_user()
    db.user = outsider

    response = client.post(challenge_url(class_session), headers=auth_header(settings, outsider))

    assert response.status_code == 404


# -- Matching the face ----------------------------------------------------------


def test_a_matching_face_records_present(app, client, settings, photo_embedding):
    student, class_session, db = set_up(app)
    challenge = add_challenge(db, student, class_session)

    response = check_in(client, settings, student, class_session, challenge)

    assert response.status_code == 200
    assert response.json()["status"] == "present"
    assert records(db)[0].status == AttendanceStatus.PRESENT
    assert photo_embedding["calls"] == 1


def test_another_persons_face_is_flagged_for_review(app, client, settings, photo_embedding):
    photo_embedding["embedding"] = OTHER_FACE
    student, class_session, db = set_up(app)
    challenge = add_challenge(db, student, class_session)

    response = check_in(client, settings, student, class_session, challenge)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "flagged"
    assert body["reason"] == "Face did not match the enrolled profile"
    assert records(db)[0].status == AttendanceStatus.FLAGGED


def test_it_compares_with_the_students_own_profile_only(app, client, settings, photo_embedding):
    # Bob's photo matches Alice's enrolled face, not his own: that is not a match for Bob.
    photo_embedding["embedding"] = OTHER_FACE
    student, class_session, db = set_up(app)
    alice = make_user()
    db.objects[(StudentFaceEmbedding, alice.id)] = StudentFaceEmbedding(
        student_id=alice.id, embedding=OTHER_FACE, model_name=MODEL
    )
    challenge = add_challenge(db, student, class_session)

    response = check_in(client, settings, student, class_session, challenge)

    assert response.json()["status"] == "flagged"


def test_the_match_threshold_is_configurable(app, client, settings, photo_embedding):
    settings.face_match_threshold = 0.55
    # cos(60°) = 0.5, so the distance is 0.5: a match at 0.55, not at the default 0.30.
    photo_embedding["embedding"] = [0.5, 3 ** 0.5 / 2] + [0.0] * 510
    student, class_session, db = set_up(app)
    challenge = add_challenge(db, student, class_session)

    response = check_in(client, settings, student, class_session, challenge)

    assert response.json()["status"] == "present"


def test_no_enrolled_face_fails_the_check_in(app, client, settings, photo_embedding):
    student, class_session, db = set_up(app, enrolled_face=None)
    challenge = add_challenge(db, student, class_session)

    response = check_in(client, settings, student, class_session, challenge)

    assert response.json()["status"] == "failed"
    assert response.json()["reason"] == "No enrolled face profile"


def test_a_profile_from_another_model_fails_the_check_in(app, client, settings, photo_embedding):
    student, class_session, db = set_up(app, model="ArcFace")
    challenge = add_challenge(db, student, class_session)

    response = check_in(client, settings, student, class_session, challenge)

    assert response.json()["status"] == "failed"
    assert "enrolled again" in response.json()["reason"]


def test_a_flagged_student_can_retry_and_pass(app, client, settings, photo_embedding):
    student = make_user()
    flagged = AttendanceRecord(id=uuid4(), session_id=uuid4(), student_id=student.id,
                               status=AttendanceStatus.FLAGGED, reason="Face did not match")
    _, class_session, db = set_up(app, existing=flagged)
    challenge = add_challenge(db, db.user, class_session)

    response = check_in(client, settings, db.user, class_session, challenge)

    assert response.json()["status"] == "present"
    assert flagged.status == AttendanceStatus.PRESENT
    assert records(db) == []  # the same row was updated


# -- Rejected requests (nothing recorded) ---------------------------------------


@pytest.mark.parametrize("missing", ["photo", "challenge"])
def test_a_face_session_needs_a_photo_and_a_challenge(app, client, settings, photo_embedding, missing):
    student, class_session, db = set_up(app)
    challenge = add_challenge(db, student, class_session)

    response = check_in(
        client, settings, student, class_session,
        None if missing == "challenge" else challenge,
        files=None if missing == "photo" else PHOTO,
    )

    assert response.status_code == 422
    assert records(db) == []
    assert challenge.used_at is None
    assert photo_embedding["calls"] == 0


@pytest.mark.parametrize(
    "error",
    [
        HTTPException(422, "The photo must contain exactly one face."),
        HTTPException(422, "Could not process the face. Try a clearer photo."),
        HTTPException(413, "Photo must be smaller than 5 MB."),
    ],
)
def test_a_photo_without_a_usable_face_is_rejected(app, client, settings, photo_embedding, error):
    photo_embedding["error"] = error
    student, class_session, db = set_up(app)
    challenge = add_challenge(db, student, class_session)

    response = check_in(client, settings, student, class_session, challenge)

    assert response.status_code == error.status_code
    assert records(db) == []
    assert challenge.used_at is not None  # spent anyway: the next attempt needs a new one


def test_a_used_challenge_is_rejected(app, client, settings, photo_embedding):
    student, class_session, db = set_up(app)
    challenge = add_challenge(db, student, class_session, used=True)

    response = check_in(client, settings, student, class_session, challenge)

    assert response.status_code == 400
    assert records(db) == []
    assert photo_embedding["calls"] == 0


def test_replaying_a_request_is_rejected(app, client, settings, photo_embedding):
    photo_embedding["embedding"] = OTHER_FACE  # first attempt is flagged, so a retry is allowed
    student, class_session, db = set_up(app)
    challenge = add_challenge(db, student, class_session)

    first = check_in(client, settings, student, class_session, challenge)
    replay = check_in(client, settings, student, class_session, challenge)

    assert (first.status_code, replay.status_code) == (200, 400)
    assert photo_embedding["calls"] == 1


def test_an_expired_challenge_is_rejected(app, client, settings, photo_embedding):
    student, class_session, db = set_up(app)
    challenge = add_challenge(db, student, class_session, expires_in=-1)

    response = check_in(client, settings, student, class_session, challenge)

    assert response.status_code == 400
    assert records(db) == []


def test_another_students_challenge_is_rejected(app, client, settings, photo_embedding):
    student, class_session, db = set_up(app)
    challenge = add_challenge(db, make_user(), class_session)

    response = check_in(client, settings, student, class_session, challenge)

    assert response.status_code == 400
    assert challenge.used_at is None


def test_a_challenge_for_another_session_is_rejected(app, client, settings, photo_embedding):
    student, class_session, db = set_up(app)
    other = ClassSession(id=uuid4(), course_id=class_session.course_id, status=SessionStatus.ACTIVE)
    challenge = add_challenge(db, student, other)

    response = check_in(client, settings, student, class_session, challenge)

    assert response.status_code == 400


def test_an_unknown_challenge_is_rejected(app, client, settings, photo_embedding):
    student, class_session, _db = set_up(app)
    fake = CheckInChallenge(id=uuid4())

    response = check_in(client, settings, student, class_session, fake)

    assert response.status_code == 400


def test_the_photo_is_never_stored(app, client, settings, photo_embedding):
    student, class_session, db = set_up(app)
    challenge = add_challenge(db, student, class_session)

    check_in(client, settings, student, class_session, challenge)

    stored = [obj for obj in db.added if isinstance(obj, StudentFaceEmbedding)]
    assert stored == []
    assert db.objects[(StudentFaceEmbedding, student.id)].embedding == ENROLLED
    assert not hasattr(records(db)[0], "photo")


# -- Distance -------------------------------------------------------------------


def test_cosine_distance():
    assert cosine_distance(ENROLLED, SAME_FACE) == pytest.approx(0.0)
    assert cosine_distance(ENROLLED, OTHER_FACE) == pytest.approx(1.0)
    assert cosine_distance(ENROLLED, [0.0] * 512) == 1.0  # no direction, never a match
