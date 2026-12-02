from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.enums import AttendanceStatus, enum_column


class AttendanceRecord(Base):
    """A student's check-in result for one session.

    One row per student per session: a retry updates the row, so a student who
    failed and then passed shows as present. Holds results only, never face
    images or embeddings.
    """

    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_attendance_records_session_student"),
        Index("ix_attendance_records_student_id", "student_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("class_sessions.id", ondelete="CASCADE")
    )
    student_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id"))
    status: Mapped[AttendanceStatus] = mapped_column(
        enum_column(AttendanceStatus, "attendance_status")
    )
    # Why a check-in failed or was flagged, e.g. "Face match failed" or "QR expired".
    reason: Mapped[str | None] = mapped_column(String(200))
    checked_in_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
