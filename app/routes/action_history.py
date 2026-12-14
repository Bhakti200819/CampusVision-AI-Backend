
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth_database import get_auth_db
from app.auth_dependencies import get_current_user

from app.models.notification import Notification, IncidentWorkflow
from app.models.action_history import StudentActionHistory


router = APIRouter(
    prefix="/api",
    tags=["Student Action History"],
)


class ActionSubmit(BaseModel):
    student_name: str = Field(min_length=1, max_length=150)
    roll_number: str = Field(min_length=1, max_length=50)
    department: str = Field(min_length=1, max_length=100)
    classroom: str = Field(min_length=1, max_length=100)

    mobile_details: str | None = None

    action_type: str = Field(min_length=1, max_length=100)
    action_description: str = Field(min_length=1)

    evidence_image: str | None = None


def get_user_id(current_user: dict):
    try:
        return int(current_user.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid user authentication",
        )


@router.post("/incidents/{incident_id}/action-taken")
def submit_student_action(
    incident_id: str,
    data: ActionSubmit,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_auth_db),
):
    user_id = get_user_id(current_user)

    user_role = str(
        current_user.get("role", "")
    ).lower()

    if user_role not in {"teacher", "hod", "principal"}:
        raise HTTPException(
            status_code=403,
            detail="Only assigned staff can submit an action",
        )

    # Find the active incident workflow
    workflow = (
        db.query(IncidentWorkflow)
        .filter(
            IncidentWorkflow.incident_id == incident_id
        )
        .first()
    )

    if not workflow or workflow.status not in [
        "ACTIVE",
        "AWAITING_PRINCIPAL_ACTION"
    ]:
        raise HTTPException(
            status_code=404,
            detail="Active incident workflow not found"
        )

    # Verify that this user received the current escalation
    notification = (
        db.query(Notification)
        .filter(
            Notification.incident_id == incident_id,
            Notification.recipient_user_id == user_id,
            Notification.escalation_level == workflow.current_level,
        )
        .order_by(Notification.created_at.desc())
        .first()
    )

    if not notification:
        raise HTTPException(
            status_code=403,
            detail="You are not assigned to this incident's current escalation",
        )

    if notification.action_taken_at is not None:
        raise HTTPException(
            status_code=409,
            detail="Action has already been submitted",
        )

    if data.classroom.strip() != workflow.classroom:
        raise HTTPException(
            status_code=400,
            detail="Classroom does not match the incident",
        )

    # Save teacher/HOD/Principal action history
    action = StudentActionHistory(
        incident_id=incident_id,
        student_name=data.student_name.strip(),
        roll_number=data.roll_number.strip(),
        department=data.department.strip(),
        classroom=data.classroom.strip(),
        mobile_details=data.mobile_details,
        action_type=data.action_type.strip(),
        action_description=data.action_description.strip(),
        evidence_image=data.evidence_image,
        action_by_user_id=user_id,
        action_by_name=current_user.get("full_name", "Staff"),
        action_by_role=user_role,
        created_at=datetime.utcnow(),
    )

    # Mark notification as Action Taken
    now = datetime.utcnow()

    notification.action_taken_at = now
    notification.status = "ACTION_TAKEN"

    # Stop further escalation immediately
    workflow.status = "ACTION_TAKEN"
    workflow.next_escalation_at = None
    workflow.updated_at = now

    try:
        db.add(action)
        db.commit()
        db.refresh(action)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to save action history",
        )

    return {
        "message": "Student action saved successfully",
        "action_id": action.id,
        "incident_id": incident_id,
        "action_by": action.action_by_name,
        "action_by_role": action.action_by_role,
        "action_type": action.action_type,
        "status": "ACTION_TAKEN",
        "escalation_stopped": True,
        "created_at": action.created_at.isoformat(),
    }


@router.get("/incidents/{incident_id}/action-history")
def get_action_history(
    incident_id: str,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_auth_db),
):
    user_role = str(
        current_user.get("role", "")
    ).lower()

    if user_role not in {"admin", "principal", "hod", "teacher"}:
        raise HTTPException(
            status_code=403,
            detail="Access denied",
        )

    records = (
        db.query(StudentActionHistory)
        .filter(
            StudentActionHistory.incident_id == incident_id
        )
        .order_by(StudentActionHistory.created_at.desc())
        .all()
    )

    return [
        {
            "id": item.id,
            "incident_id": item.incident_id,
            "student_name": item.student_name,
            "roll_number": item.roll_number,
            "department": item.department,
            "classroom": item.classroom,
            "mobile_details": item.mobile_details,
            "action_type": item.action_type,
            "action_description": item.action_description,
            "evidence_image": item.evidence_image,
            "action_by_name": item.action_by_name,
            "action_by_role": item.action_by_role,
            "created_at": item.created_at.isoformat(),
        }
        for item in records
    ]
