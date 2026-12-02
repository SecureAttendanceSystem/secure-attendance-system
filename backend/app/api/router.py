from fastapi import APIRouter

from app.api.routes.attendance import router as attendance_router
from app.api.routes.auth import router as auth_router
from app.api.routes.courses import router as courses_router
from app.api.routes.face import router as face_router
from app.api.routes.health import router as health_router
from app.api.routes.face_verification import router as face_verification

router = APIRouter()
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(courses_router)
router.include_router(attendance_router)
router.include_router(face_router)
router.include_router(face_verification)
