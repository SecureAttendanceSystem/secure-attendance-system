from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class CheckInChallenge(Base):
    """A one-time token a student must send with a face check-in (ATT-25).

    Issued just before the photo is taken, tied to one student and one session,
    short-lived and usable once, so a recorded check-in request can't be replayed.
    """

    __tablename__ = "check_in_challenges"
    __table_args__ = (Index("ix_check_in_challenges_session_id", "session_id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("class_sessions.id", ondelete="CASCADE")
    )
    student_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
