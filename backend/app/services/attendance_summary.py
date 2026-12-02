"""Attendance counting rules shared by the history and summary endpoints.

Only ended sessions count, and a student is only counted for sessions that
started after they enrolled in the course. For each counted session:

* present: the student has a record with status PRESENT
* excused: the student has a record with status EXCUSED
* pending review: the student has a record with status FLAGGED, meaning a
  check failed and the professor hasn't decided yet. It is never counted as
  present, and it isn't counted as an absence until the professor decides.
* absent: the student has a record with status ABSENT or REJECTED, or no
  record at all
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID

from app.models.class_session import ClassSession
from app.models.enums import AttendanceStatus


class AttendanceOutcome(str, Enum):
    PRESENT = "present"
    EXCUSED = "excused"
    ABSENT = "absent"
    PENDING_REVIEW = "pending_review"


_OUTCOME_BY_STATUS = {
    AttendanceStatus.PRESENT: AttendanceOutcome.PRESENT,
    AttendanceStatus.EXCUSED: AttendanceOutcome.EXCUSED,
    AttendanceStatus.FLAGGED: AttendanceOutcome.PENDING_REVIEW,
}


@dataclass(frozen=True)
class OutcomeCounts:
    total: int
    present: int
    excused: int
    absent: int
    pending_review: int


def outcome_for(status: AttendanceStatus | None) -> AttendanceOutcome:
    """Map a stored record status (or a missing record) to what we report."""
    return _OUTCOME_BY_STATUS.get(status, AttendanceOutcome.ABSENT)


def session_start(class_session: ClassSession) -> datetime:
    """When the session began: actual start, else scheduled start, else creation."""
    return (
        class_session.actual_start
        or class_session.scheduled_start
        or class_session.created_at
    )


def counts_for_student(class_session: ClassSession, enrolled_at: datetime) -> bool:
    """A session only counts for students who were enrolled when it started."""
    return session_start(class_session) >= enrolled_at


def student_outcomes(
    sessions: Iterable[ClassSession],
    statuses: Mapping[UUID, AttendanceStatus],
    enrolled_at: datetime,
) -> list[AttendanceOutcome]:
    """One student's outcome for each session that counts for them.

    `statuses` maps a session id to that student's record status; a session
    missing from it means the student never checked in.
    """
    return [
        outcome_for(statuses.get(class_session.id))
        for class_session in sessions
        if counts_for_student(class_session, enrolled_at)
    ]


def count_outcomes(outcomes: Iterable[AttendanceOutcome]) -> OutcomeCounts:
    tally = Counter(outcomes)
    return OutcomeCounts(
        total=sum(tally.values()),
        present=tally[AttendanceOutcome.PRESENT],
        excused=tally[AttendanceOutcome.EXCUSED],
        absent=tally[AttendanceOutcome.ABSENT],
        pending_review=tally[AttendanceOutcome.PENDING_REVIEW],
    )
