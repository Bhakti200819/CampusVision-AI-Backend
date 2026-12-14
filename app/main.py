from app.auth_database import Base, engine
from app.models.auth_user import User
from app.models.notification import Notification, IncidentWorkflow
from app.models.user_assignment import UserAssignment
from app.routes.auth import router as auth_router
from app.models.classroom_department import ClassroomDepartment
from pathlib import Path
import asyncio
from app.services.escalation_scheduler import escalation_loop
from app.models.action_history import StudentActionHistory
from app.routes.action_history import router as action_history_router

from fastapi import FastAPI, APIRouter
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from app.routes.weapon import router as weapon_router
from app.routes.video import router as video_router
from app.routes.mobile import router as mobile_router
from app.routes.cameras import router as cameras_router
from app.routes.incidents import router as incidents_router
from app.routes.assignments import router as assignments_router
from app.routes.notifications import router as notifications_router
from app.routes.classroom_departments import router as classroom_departments_router
from app.routes.admin_setup import router as admin_setup_router


# Project paths
BASE_DIR = Path(__file__).resolve().parent

UPLOAD_FOLDER = BASE_DIR / "uploads"
OUTPUT_FOLDER = BASE_DIR / "outputs"
STUDENT_CROPS_FOLDER = BASE_DIR / "student_crops"

# Create folders if they do not exist
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
STUDENT_CROPS_FOLDER.mkdir(parents=True, exist_ok=True)


# FastAPI application
app = FastAPI(title="Autonomous AI Security Surveillance")

scheduler_task = None


@app.on_event("startup")
async def start_escalation_scheduler():
    global scheduler_task

    scheduler_task = asyncio.create_task(
        escalation_loop()
    )


@app.on_event("shutdown")
async def stop_escalation_scheduler():
    global scheduler_task

    if scheduler_task:
        scheduler_task.cancel()

        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass

Base.metadata.create_all(bind=engine)

router = APIRouter()


@router.get("/camera/start")
def start_camera():
    return {"status": "Camera Started"}


@app.get("/")
def home():
    return {
        "message": "Autonomous AI Security Surveillance Backend Running"
    }


# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://bhakti200819.github.io",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# API Routes
app.include_router(router)

app.include_router(
    weapon_router,
    prefix="/weapon",
    tags=["Weapon Detection"],
)

app.include_router(video_router)

app.include_router(
    mobile_router,
    prefix="/mobile",
    tags=["Mobile Detection"],
)

app.include_router(
    cameras_router,
    prefix="/api",
    tags=["Camera Management"],
)

app.include_router(
    incidents_router,
    prefix="/api",
    tags=["Incidents"],
)
app.include_router(auth_router, prefix="/auth", tags=["Authentication"])
app.include_router(assignments_router)
app.include_router(notifications_router)
app.include_router(classroom_departments_router)
app.include_router(admin_setup_router)
app.include_router(action_history_router)

# Static Image Serving
app.mount(
    "/uploads",
    StaticFiles(directory=str(UPLOAD_FOLDER)),
    name="uploads",
)

app.mount(
    "/outputs",
    StaticFiles(directory=str(OUTPUT_FOLDER)),
    name="outputs",
)

app.mount(
    "/app/student_crops",
    StaticFiles(directory=str(STUDENT_CROPS_FOLDER)),
    name="student_crops",
)
