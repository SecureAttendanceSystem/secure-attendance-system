from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.course import CoursePublic
from app.services.attendance_summary import AttendanceOutcome


class AttendanceCounts(BaseModel):
    """Totals produced by app.services.attendance_summary.count_outcomes.

    `total` is the number of sessions counted for one student, or the number
    of students expected at one session, depending on the endpoint.
    """

    model_config = ConfigDict(from_attributes=True)

    total: int
    present: int
    excused: int
    absent: int
    pending_review: int


class CourseAttendance(BaseModel):
    """A student's totals for one course they are enrolled in."""

    course: CoursePublic
    counts: AttendanceCounts


class SessionAttendance(BaseModel):
    """A student's outcome for one ended session."""

    session_id: UUID
    started_at: datetime
    ended_at: datetime | None
    outcome: AttendanceOutcome
    # When the student's check-in was recorded; None if they never checked in.
    checked_in_at: datetime | None


class StudentAttendance(BaseModel):
    """One enrolled student's totals, as shown to admins and the course's professors."""

    id: UUID
    email: str
    full_name: str
    counts: AttendanceCounts


class SessionSummary(BaseModel):
    """Totals for one ended session, as shown to admins and the course's professors."""

    session_id: UUID
    started_at: datetime
    ended_at: datetime | None
    counts: AttendanceCounts
