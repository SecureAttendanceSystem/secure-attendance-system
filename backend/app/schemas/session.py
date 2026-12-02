from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AttendanceStatus, CheckKind, SessionStatus


class SessionStart(BaseModel):
    """Checks required on top of sign-in and an open session (ATT-21)."""

    model_config = ConfigDict(extra="forbid")

    required_checks: list[CheckKind] = Field(default_factory=list)

    @field_validator("required_checks")
    @classmethod
    def no_duplicates(cls, checks: list[CheckKind]) -> list[CheckKind]:
        if len(set(checks)) != len(checks):
            raise ValueError("Each check can only be listed once")
        return checks


class SessionPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    course_id: UUID
    status: SessionStatus
    actual_start: datetime | None
    actual_end: datetime | None
    required_checks: list[CheckKind]

    @field_validator("required_checks", mode="before")
    @classmethod
    def check_kinds(cls, checks):
        # The ORM gives SessionRequiredCheck rows; the API returns just their kinds, in a fixed order.
        kinds = {getattr(check, "check_kind", check) for check in checks}
        return [kind for kind in CheckKind if kind in kinds]


class AttendanceEntry(BaseModel):
    """One student's result. Deliberately has no face image or embedding fields."""

    student_id: UUID
    full_name: str
    checked_in_at: datetime
    reason: str | None


class SessionAttendance(BaseModel):
    session: SessionPublic
    present: list[AttendanceEntry]
    flagged: list[AttendanceEntry]
    failed: list[AttendanceEntry]


class CheckInResult(BaseModel):
    """The student's own result. Like AttendanceEntry, it never carries face data."""

    model_config = ConfigDict(from_attributes=True)

    session_id: UUID
    status: AttendanceStatus
    reason: str | None
    checked_in_at: datetime


class CheckInChallengePublic(BaseModel):
    challenge_id: UUID
    expires_at: datetime
