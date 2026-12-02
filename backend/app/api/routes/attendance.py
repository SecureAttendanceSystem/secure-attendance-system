"""Attendance history, absence counts and staff summaries.

Counting rules live in app.services.attendance_summary so every endpoint
reports the same numbers.
"""

from collections import defaultdict
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db_session
from app.api.routes.courses import require_roster_access
from app.models.attendance import AttendanceRecord
from app.models.class_session import ClassSession
from app.models.course import Course, Enrollment
from app.models.enums import SessionStatus
from app.models.user import User, UserRole
from app.schemas.attendance import (
    AttendanceCounts,
    CourseAttendance,
    SessionAttendance,
    SessionSummary,
    StudentAttendance,
)
from app.schemas.course import CoursePublic
from app.services.attendance_summary import (
    count_outcomes,
    counts_for_student,
    outcome_for,
    session_start,
    student_outcomes,
)

router = APIRouter(tags=["Attendance"])

DbSession = Annotated[Session, Depends(get_db_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]

# SQL version of attendance_summary.session_start, for filtering and sorting.
SESSION_START = func.coalesce(
    ClassSession.actual_start, ClassSession.scheduled_start, ClassSession.created_at
)


def require_student(user: User) -> None:
    if user.role != UserRole.STUDENT:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Only students have their own attendance history"
        )


def ended_sessions(*course_ids: UUID):
    return select(ClassSession).where(
        ClassSession.course_id.in_(course_ids),
        ClassSession.status == SessionStatus.ENDED,
    )


def counts_model(outcomes) -> AttendanceCounts:
    return AttendanceCounts.model_validate(count_outcomes(outcomes))


@router.get("/me/attendance", response_model=list[CourseAttendance])
def my_attendance_by_course(session: DbSession, user: CurrentUser) -> list[CourseAttendance]:
    """The signed-in student's totals for each course they are enrolled in."""
    require_student(user)

    enrolled = session.execute(
        select(Course, Enrollment.enrolled_at)
        .join(Enrollment, Enrollment.course_id == Course.id)
        .where(Enrollment.student_id == user.id)
        .order_by(Course.term.desc(), Course.code)
    ).all()
    if not enrolled:
        return []

    sessions = session.scalars(ended_sessions(*(course.id for course, _ in enrolled))).all()
    statuses = {}
    if sessions:
        statuses = {
            row.session_id: row.status
            for row in session.execute(
                select(AttendanceRecord.session_id, AttendanceRecord.status).where(
                    AttendanceRecord.student_id == user.id,
                    AttendanceRecord.session_id.in_([s.id for s in sessions]),
                )
            ).all()
        }

    sessions_by_course = defaultdict(list)
    for class_session in sessions:
        sessions_by_course[class_session.course_id].append(class_session)

    return [
        CourseAttendance(
            course=CoursePublic.model_validate(course),
            counts=counts_model(
                student_outcomes(sessions_by_course[course.id], statuses, enrolled_at)
            ),
        )
        for course, enrolled_at in enrolled
    ]


@router.get("/me/attendance/courses/{course_id}", response_model=list[SessionAttendance])
def my_course_history(
    course_id: UUID,
    session: DbSession,
    user: CurrentUser,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[SessionAttendance]:
    """The signed-in student's outcome for each ended session of one course, newest first."""
    require_student(user)

    enrollment = session.get(Enrollment, (course_id, user.id))
    # 404 rather than 403 for courses the student isn't in, so IDs can't be probed.
    if enrollment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Course not found")

    sessions = session.scalars(
        ended_sessions(course_id)
        .where(SESSION_START >= enrollment.enrolled_at)
        .order_by(SESSION_START.desc(), ClassSession.id)
        .limit(limit)
        .offset(offset)
    ).all()
    if not sessions:
        return []

    records = {
        row.session_id: row
        for row in session.execute(
            select(
                AttendanceRecord.session_id,
                AttendanceRecord.status,
                AttendanceRecord.checked_in_at,
            ).where(
                AttendanceRecord.student_id == user.id,
                AttendanceRecord.session_id.in_([s.id for s in sessions]),
            )
        ).all()
    }

    history = []
    for class_session in sessions:
        record = records.get(class_session.id)
        history.append(
            SessionAttendance(
                session_id=class_session.id,
                started_at=session_start(class_session),
                ended_at=class_session.actual_end,
                outcome=outcome_for(record.status if record else None),
                checked_in_at=record.checked_in_at if record else None,
            )
        )
    return history


@router.get("/courses/{course_id}/attendance/students", response_model=list[StudentAttendance])
def course_student_totals(
    course_id: UUID,
    session: DbSession,
    user: CurrentUser,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[StudentAttendance]:
    """Each enrolled student's totals for one course (admins and the course's professors)."""
    require_roster_access(session, user, course_id)

    students = session.execute(
        select(User, Enrollment.enrolled_at)
        .join(Enrollment, Enrollment.student_id == User.id)
        .where(Enrollment.course_id == course_id)
        .order_by(User.full_name, User.email, User.id)
        .limit(limit)
        .offset(offset)
    ).all()
    if not students:
        return []

    sessions = session.scalars(ended_sessions(course_id)).all()
    statuses_by_student: dict[UUID, dict] = defaultdict(dict)
    if sessions:
        for row in session.execute(
            select(
                AttendanceRecord.session_id,
                AttendanceRecord.student_id,
                AttendanceRecord.status,
            ).where(
                AttendanceRecord.session_id.in_([s.id for s in sessions]),
                AttendanceRecord.student_id.in_([student.id for student, _ in students]),
            )
        ).all():
            statuses_by_student[row.student_id][row.session_id] = row.status

    return [
        StudentAttendance(
            id=student.id,
            email=student.email,
            full_name=student.full_name,
            counts=counts_model(
                student_outcomes(sessions, statuses_by_student[student.id], enrolled_at)
            ),
        )
        for student, enrolled_at in students
    ]


@router.get("/courses/{course_id}/attendance/sessions", response_model=list[SessionSummary])
def course_session_totals(
    course_id: UUID,
    session: DbSession,
    user: CurrentUser,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[SessionSummary]:
    """Totals for each ended session of one course, newest first (admins and the course's professors)."""
    require_roster_access(session, user, course_id)

    sessions = session.scalars(
        ended_sessions(course_id)
        .order_by(SESSION_START.desc(), ClassSession.id)
        .limit(limit)
        .offset(offset)
    ).all()
    if not sessions:
        return []

    enrolled = session.execute(
        select(Enrollment.student_id, Enrollment.enrolled_at).where(
            Enrollment.course_id == course_id
        )
    ).all()
    statuses = {
        (row.session_id, row.student_id): row.status
        for row in session.execute(
            select(
                AttendanceRecord.session_id,
                AttendanceRecord.student_id,
                AttendanceRecord.status,
            ).where(AttendanceRecord.session_id.in_([s.id for s in sessions]))
        ).all()
    }

    # Only students enrolled now are counted; records left by students who
    # have since been unenrolled are ignored.
    return [
        SessionSummary(
            session_id=class_session.id,
            started_at=session_start(class_session),
            ended_at=class_session.actual_end,
            counts=counts_model(
                outcome_for(statuses.get((class_session.id, row.student_id)))
                for row in enrolled
                if counts_for_student(class_session, row.enrolled_at)
            ),
        )
        for class_session in sessions
    ]
