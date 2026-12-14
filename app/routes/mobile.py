
import json
import shutil
import uuid

from datetime import datetime
from pathlib import Path

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    HTTPException,
    Depends,
    Form
)

from sqlalchemy.orm import Session

from app.auth_dependencies import get_current_user
from app.auth_database import get_auth_db
from app.services.mobile_service import detect_mobile
from app.services.notification_service import start_incident_workflow


router = APIRouter()


# Upload folder
BASE_DIR = Path(__file__).resolve().parents[1]

UPLOAD_FOLDER = BASE_DIR / "uploads"
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

INCIDENTS_FILE = DATA_DIR / "incidents.json"


@router.post("/detect")
async def detect(
    file: UploadFile = File(...),
    camera_id: str = Form(...),
    classroom: str = Form(...),
    db: Session = Depends(get_auth_db),
    current_user: dict = Depends(get_current_user)
):

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="No file was uploaded."
        )

    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    extension = Path(file.filename).suffix.lower()

    if extension not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail="Upload a JPG, JPEG, PNG, or WEBP image."
        )

    filename = f"mobile_{uuid.uuid4().hex}{extension}"
    file_path = UPLOAD_FOLDER / filename

    try:
        # Save uploaded image
        with file_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Run AI mobile detection
        result = detect_mobile(str(file_path))

        if result is None:
            raise HTTPException(
                status_code=422,
                detail="Unable to process image."
            )

        incident_id = None

        # Create incident only when mobile is detected
        if result.get("mobile_detected"):

            incident_id = f"INC-{uuid.uuid4().hex[:12].upper()}"

            now = datetime.now()

            incident_record = {
                "incident_id": incident_id,
                "camera_id": camera_id,
                "classroom": classroom,
                "detection_type": "Mobile Phone",
                "confidence": None,
                "mobile_image": filename,
                "face_snapshot": None,
                "date": now.strftime("%Y-%m-%d"),
                "day": now.strftime("%A"),
                "time": now.strftime("%H:%M:%S"),
                "status": "OPEN"
            }

            # Save incident history
            try:
                if INCIDENTS_FILE.exists():
                    with open(
                        INCIDENTS_FILE,
                        "r",
                        encoding="utf-8"
                    ) as f:
                        incidents = json.load(f)

                        if not isinstance(incidents, list):
                            incidents = []
                else:
                    incidents = []

                incidents.insert(0, incident_record)

                with open(
                    INCIDENTS_FILE,
                    "w",
                    encoding="utf-8"
                ) as f:
                    json.dump(incidents, f, indent=4)

            except Exception as error:
                raise HTTPException(
                    status_code=500,
                    detail=f"Incident history save failed: {str(error)}"
                )

            # Start teacher notification workflow
            try:
                start_incident_workflow(
                    db=db,
                    incident_id=incident_id,
                    classroom=classroom
                )

            except ValueError as error:
                raise HTTPException(
                    status_code=400,
                    detail=str(error)
                )

        result["incident_id"] = incident_id

        return {
            "message": "Mobile Detection Completed",
            "incident_id": incident_id,
            "mobile_detected": result["mobile_detected"],
            "mobile_count": result["mobile_count"],
            "student_count": result["student_count"],
            "detections": result["detections"],
            "output_image": result["output_image"]
        }

    except HTTPException:
        raise

    except Exception as error:
        print(f"Mobile detection error: {error}")

        raise HTTPException(
            status_code=500,
            detail="An error occurred while processing the image."
        )

    finally:
        await file.close()
