"""Import each model here so Alembic discovers its table metadata.

All models should inherit from app.database.base.Base.
"""

from app.models.course import Course, CourseInstructor, Enrollment
from app.models.student_face_embedding import StudentFaceEmbedding
from app.models.user import User, UserRole

__all__ = [
    "Course",
    "CourseInstructor",
    "Enrollment",
    "StudentFaceEmbedding",
    "User",
    "UserRole",
]
