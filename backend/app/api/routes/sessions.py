from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db_session, require_role
from app.api.routes.courses import can_view_course
from app.models.attendance import AttendanceRecord
from app.models.audit_log import AuditLog
from app.models.check_in_challenge import CheckInChallenge
from app.models.class_session import ClassSession, SessionRequiredCheck
from app.models.course import CourseInstructor, Enrollment
from app.models.enums import AttendanceStatus, CheckKind, SessionStatus
from app.models.user import User, UserRole
from app.schemas.session import (
    AttendanceEntry,
    CheckInChallengePublic,
    CheckInResult,
    SessionAttendance,
    SessionPublic,
    SessionStart,
)
from app.services.attendance_checks import (
    CheckEvidence,
    ChecksUnavailable,
    required_kinds,
    run_checks,
)
from app.services.face_embedding import extract_face_embedding
from app.services.realtime import SESSION_ENDED, SESSION_STARTED, publish_session_event

router = APIRouter(tags=["Sessions"])

DbSession = Annotated[Session, Depends(get_db_session)]
Professor = Annotated[User, Depends(require_role(UserRole.PROFESSOR))]
Student = Annotated[User, Depends(require_role(UserRole.STUDENT))]
CourseMember = Annotated[User, Depends(require_role(UserRole.PROFESSOR, UserRole.STUDENT))]


def require_instructor(db: Session, professor: User, course_id: UUID) -> None:
    if db.get(CourseInstructor, (course_id, professor.id)) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Course not found")


def find_course_session(
    db: Session, course_id: UUID, session_id: UUID, *, lock: bool | dict[str, bool] = False
) -> ClassSession:
    class_session = db.get(ClassSession, session_id, with_for_update=lock)
    if class_session is None or class_session.course_id != course_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    return class_session


def audit(db: Session, professor: User, action: str, class_session: ClassSession) -> None:
    """Record who did it; created_at records when. Saved in the same transaction as the change."""
    db.add(
        AuditLog(
            actor_id=professor.id,
            action=action,
            entity_type="class_session",
            entity_id=str(class_session.id),
            details={
                "course_id": str(class_session.course_id),
                "required_checks": [check.check_kind.value for check in class_session.required_checks],
            },
        )
    )


@router.post(
    "/courses/{course_id}/sessions",
    response_model=SessionPublic,
    status_code=status.HTTP_201_CREATED,
)
def start_session(
    course_id: UUID,
    request: Request,
    db: DbSession,
    professor: Professor,
    payload: Annotated[SessionStart | None, Body()] = None,
) -> SessionPublic:
    require_instructor(db, professor, course_id)
    payload = payload or SessionStart()

    class_session = ClassSession(
        id=uuid4(),  # set now so the audit entry can name it before the flush
        course_id=course_id,
        started_by=professor.id,
        actual_start=datetime.now(timezone.utc),
        status=SessionStatus.ACTIVE,
        required_checks=[SessionRequiredCheck(check_kind=kind) for kind in payload.required_checks],
    )
    db.add(class_session)
    audit(db, professor, "session.start", class_session)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A session is already open for this course"
        ) from None
    db.refresh(class_session)
    publish_session_event(request.app.state.settings, class_session, SESSION_STARTED)
    return SessionPublic.model_validate(class_session)


@router.post("/courses/{course_id}/sessions/{session_id}/end", response_model=SessionPublic)
def end_session(
    course_id: UUID, session_id: UUID, request: Request, db: DbSession, professor: Professor
) -> SessionPublic:
    require_instructor(db, professor, course_id)

    # Lock the row so two end requests at once can't both succeed.
    class_session = find_course_session(db, course_id, session_id, lock=True)
    if class_session.status != SessionStatus.ACTIVE:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This session is not open")

    class_session.status = SessionStatus.ENDED
    class_session.actual_end = datetime.now(timezone.utc)
    audit(db, professor, "session.end", class_session)
    db.commit()
    db.refresh(class_session)
    publish_session_event(request.app.state.settings, class_session, SESSION_ENDED)
    return SessionPublic.model_validate(class_session)


@router.get("/courses/{course_id}/sessions/active", response_model=SessionPublic | None)
def read_active_session(
    course_id: UUID, db: DbSession, user: CourseMember
) -> SessionPublic | None:
    if not can_view_course(db, user, course_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Course not found")

    class_session = db.scalars(
        select(ClassSession).where(
            ClassSession.course_id == course_id,
            ClassSession.status == SessionStatus.ACTIVE,
        )
    ).first()
    if class_session is None:
        return None
    return SessionPublic.model_validate(class_session)


@router.get(
    "/courses/{course_id}/sessions/{session_id}/attendance", response_model=SessionAttendance
)
def list_attendance(
    course_id: UUID, session_id: UUID, db: DbSession, professor: Professor
) -> SessionAttendance:
    require_instructor(db, professor, course_id)
    class_session = find_course_session(db, course_id, session_id)

    # Select only the columns the list shows, so nothing else about the
    # student (and certainly no face data) is ever loaded.
    rows = db.execute(
        select(
            AttendanceRecord.student_id,
            User.full_name,
            AttendanceRecord.status,
            AttendanceRecord.checked_in_at,
            AttendanceRecord.reason,
        )
        .join(User, User.id == AttendanceRecord.student_id)
        .where(AttendanceRecord.session_id == class_session.id)
        .order_by(AttendanceRecord.checked_in_at, User.full_name)
    ).all()

    groups: dict[AttendanceStatus, list[AttendanceEntry]] = {kind: [] for kind in AttendanceStatus}
    for student_id, full_name, record_status, checked_in_at, reason in rows:
        groups[record_status].append(
            AttendanceEntry(
                student_id=student_id,
                full_name=full_name,
                checked_in_at=checked_in_at,
                # Present students passed every check; any leftover note isn't a failure reason.
                reason=None if record_status == AttendanceStatus.PRESENT else reason,
            )
        )
    return SessionAttendance(
        session=SessionPublic.model_validate(class_session),
        present=groups[AttendanceStatus.PRESENT],
        flagged=groups[AttendanceStatus.FLAGGED],
        failed=groups[AttendanceStatus.FAILED],
    )


def find_own_record(
    db: Session, student: User, class_session: ClassSession, *, lock: bool = False
) -> AttendanceRecord | None:
    statement = select(AttendanceRecord).where(
        AttendanceRecord.session_id == class_session.id,
        AttendanceRecord.student_id == student.id,
    )
    if lock:
        statement = statement.with_for_update()
    return db.scalars(statement).first()


def require_enrolment(db: Session, student: User, course_id: UUID) -> None:
    if db.get(Enrollment, (course_id, student.id)) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Course not found")


@router.get(
    "/courses/{course_id}/sessions/{session_id}/check-in",
    response_model=CheckInResult | None,
)
def read_own_check_in(
    course_id: UUID, session_id: UUID, db: DbSession, student: Student
) -> CheckInResult | None:
    """The signed-in student's own result for a session, or null if they haven't checked in."""
    require_enrolment(db, student, course_id)
    class_session = find_course_session(db, course_id, session_id)
    record = find_own_record(db, student, class_session)
    return None if record is None else CheckInResult.model_validate(record)


def open_session_for_check_in(
    db: Session, student: User, course_id: UUID, session_id: UUID
) -> ClassSession:
    """The session, if it's open and the student hasn't already checked in. Takes no locks."""
    require_enrolment(db, student, course_id)
    class_session = find_course_session(db, course_id, session_id)
    if class_session.status != SessionStatus.ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, "This session is not open")
    record = find_own_record(db, student, class_session)
    if record is not None and record.status == AttendanceStatus.PRESENT:
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already checked in")
    return class_session


INVALID_CHALLENGE = "This check-in request is no longer valid. Take the photo again."


def use_challenge(
    db: Session, challenge_id: UUID, student: User, class_session: ClassSession
) -> None:
    """Spend a challenge, or reject the request. Committed at once, so a replay always fails."""
    challenge = db.get(CheckInChallenge, challenge_id, with_for_update=True)
    now = datetime.now(timezone.utc)
    # The same message for every case, so nothing is learned by probing.
    if (
        challenge is None
        or challenge.student_id != student.id
        or challenge.session_id != class_session.id
        or challenge.used_at is not None
        or challenge.expires_at <= now
    ):
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, INVALID_CHALLENGE)
    challenge.used_at = now
    db.commit()


@router.post(
    "/courses/{course_id}/sessions/{session_id}/check-in/challenge",
    response_model=CheckInChallengePublic,
    status_code=status.HTTP_201_CREATED,
)
def issue_check_in_challenge(
    course_id: UUID, session_id: UUID, request: Request, db: DbSession, student: Student
) -> CheckInChallengePublic:
    """A one-time token to send with the photo. The page asks for one right before each capture."""
    class_session = open_session_for_check_in(db, student, course_id, session_id)
    seconds = request.app.state.settings.check_in_challenge_seconds
    challenge = CheckInChallenge(
        id=uuid4(),
        session_id=class_session.id,
        student_id=student.id,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=seconds),
    )
    db.add(challenge)
    db.commit()
    return CheckInChallengePublic(challenge_id=challenge.id, expires_at=challenge.expires_at)


@router.post(
    "/courses/{course_id}/sessions/{session_id}/check-in", response_model=CheckInResult
)
def check_in(
    course_id: UUID,
    session_id: UUID,
    request: Request,
    db: DbSession,
    student: Student,
    photo: Annotated[UploadFile | None, File()] = None,
    challenge: Annotated[UUID | None, Form()] = None,
) -> CheckInResult:
    """Record the signed-in student's attendance after running the session's required checks.

    Passing every check records them present. A failed or flagged result is
    recorded too, so the professor can see it, and the student may retry; a
    retry updates the same row. Once present, further check-ins are refused.

    When the session requires face, send a live `photo` and a `challenge` from
    the challenge endpoint as multipart form data. The photo is compared and
    discarded, never stored.
    """
    try:
        class_session = open_session_for_check_in(db, student, course_id, session_id)
    except HTTPException:
        db.rollback()
        raise

    evidence = CheckEvidence(face_threshold=request.app.state.settings.face_match_threshold)
    if CheckKind.FACE in required_kinds(class_session):
        if photo is None or challenge is None:
            db.rollback()
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "This session needs a live face photo to check in.",
            )
        use_challenge(db, challenge, student, class_session)
        # The slow part. It runs before any lock is taken, and a photo with no
        # face, several faces or a spoof is rejected here with nothing saved.
        evidence = replace(evidence, face_embedding=extract_face_embedding(photo))

    # A shared lock lets classmates check in at the same time but makes
    # end_session wait, so the session can't close between this check and the commit.
    class_session = find_course_session(db, course_id, session_id, lock={"read": True})
    if class_session.status != SessionStatus.ACTIVE:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This session is not open")

    # Lock this student's row so two retries at once can't both write.
    record = find_own_record(db, student, class_session, lock=True)
    if record is not None and record.status == AttendanceStatus.PRESENT:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already checked in")

    try:
        result = run_checks(db, student, class_session, evidence)
    except ChecksUnavailable as error:
        db.rollback()
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, str(error)) from None

    now = datetime.now(timezone.utc)
    retry = record is not None
    if record is None:
        record = AttendanceRecord(
            id=uuid4(), session_id=class_session.id, student_id=student.id,
            status=result.status, reason=result.reason, checked_in_at=now,
        )
        db.add(record)
    else:
        record.status = result.status
        record.reason = result.reason
        record.checked_in_at = now

    # The record keeps only the latest attempt; the audit log keeps every one.
    db.add(
        AuditLog(
            actor_id=student.id,
            action="attendance.check_in",
            entity_type="attendance_record",
            entity_id=str(record.id),
            details={
                "course_id": str(course_id),
                "session_id": str(class_session.id),
                "status": result.status.value,
                "retry": retry,
            },
        )
    )
    try:
        db.commit()
    except IntegrityError:
        # Another first check-in for this student was saved at the same moment.
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Your check-in was already recorded"
        ) from None

    return CheckInResult.model_validate(record)
