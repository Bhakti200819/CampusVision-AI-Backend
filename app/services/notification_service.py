
from datetime import datetime, timedelta

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.notification import Notification, IncidentWorkflow
from app.models.auth_user import User
from app.models.user_assignment import UserAssignment
from app.models.classroom_department import ClassroomDepartment


# Escalation waiting time: 90 minutes
ESCALATION_MINUTES = 90


def get_class_teachers(db: Session, classroom: str):
    """Find teachers assigned to the classroom."""

    return (
        db.query(User)
        .join(UserAssignment, User.id == UserAssignment.user_id)
        .filter(
            UserAssignment.assignment_type == "classroom",
            UserAssignment.assignment_value == classroom,
            UserAssignment.is_active.is_(True),
            User.is_active.is_(True),
            func.lower(User.role) == "teacher",
        )
        .all()
    )


def get_department_hods(db: Session, classroom: str):
    """Find HODs assigned to the classroom's department."""

    mapping = (
        db.query(ClassroomDepartment)
        .filter(
            ClassroomDepartment.classroom == classroom,
            ClassroomDepartment.is_active.is_(True),
        )
        .first()
    )

    if not mapping:
        return []

    return (
        db.query(User)
        .join(UserAssignment, User.id == UserAssignment.user_id)
        .filter(
            UserAssignment.assignment_type == "department",
            UserAssignment.assignment_value == mapping.department,
            UserAssignment.is_active.is_(True),
            User.is_active.is_(True),
            func.lower(User.role) == "hod",
        )
        .all()
    )


def get_principals(db: Session):
    """Find active Principal accounts."""

    return (
        db.query(User)
        .filter(
            func.lower(User.role) == "principal",
            User.is_active.is_(True),
        )
        .all()
    )


def create_notifications(
    db: Session,
    incident_id: str,
    classroom: str,
    users: list,
    level: int,
    role: str,
):
    """Create in-app notifications for selected users."""

    titles = {
        1: "Mobile Detection Alert - Class Teacher",
        2: "Escalated Alert - HOD",
        3: "Final Escalation - Principal",
    }

    messages = {
        1: f"Mobile phone detected in classroom {classroom}. Please take necessary action.",
        2: f"No Action Taken by Class Teacher within 90 minutes. Incident in {classroom} requires your attention.",
        3: f"No Action Taken by HOD within 90 minutes. Incident in {classroom} requires Principal attention.",
    }

    for user in users:
        notification = Notification(
            incident_id=incident_id,
            recipient_user_id=user.id,
            recipient_role=role,
            title=titles[level],
            message=messages[level],
            status="UNREAD",
            escalation_level=level,
            email_sent=False,
        )

        db.add(notification)


def start_incident_workflow(
    db: Session,
    incident_id: str,
    classroom: str,
):
    """
    Start workflow after a confirmed mobile detection.
    First notification goes to the Class Teacher.
    """

    existing = (
        db.query(IncidentWorkflow)
        .filter(IncidentWorkflow.incident_id == incident_id)
        .first()
    )

    if existing:
        return {
            "message": "Workflow already exists",
            "incident_id": incident_id,
        }

    teachers = get_class_teachers(db, classroom)

    if not teachers:
        raise ValueError(
            f"No active Class Teacher assigned to classroom {classroom}"
        )

    now = datetime.utcnow()

    workflow = IncidentWorkflow(
        incident_id=incident_id,
        classroom=classroom,
        current_level=1,
        status="ACTIVE",
        next_escalation_at=now + timedelta(
            minutes=ESCALATION_MINUTES
        ),
    )

    db.add(workflow)

    create_notifications(
        db=db,
        incident_id=incident_id,
        classroom=classroom,
        users=teachers,
        level=1,
        role="teacher",
    )

    db.commit()
    db.refresh(workflow)

    return {
        "message": "Teacher notification created",
        "incident_id": incident_id,
        "current_level": 1,
        "next_escalation_at": workflow.next_escalation_at.isoformat(),
    }


def process_due_escalations(db: Session):
    """
    Process overdue workflows.

    Seen does not stop escalation.
    Only Action Taken stops escalation.
    """

    now = datetime.utcnow()

    workflows = (
        db.query(IncidentWorkflow)
        .filter(
            IncidentWorkflow.status == "ACTIVE",
            IncidentWorkflow.next_escalation_at <= now,
        )
        .all()
    )

    processed = []

    for workflow in workflows:

       current_notifications = db.query(Notification).filter(
    Notification.incident_id == workflow.incident_id,
    Notification.escalation_level == workflow.current_level,
).all()

if any(n.action_taken_at is not None for n in current_notifications):
    workflow.status = "ACTION_TAKEN"
    workflow.next_escalation_at = None
    workflow.updated_at = now
    continue
        )

        # Only Action Taken stops escalation.
        # SEEN status is deliberately ignored.
        if (
            current_notification
            and current_notification.action_taken_at is not None
        ):
            workflow.status = "ACTION_TAKEN"
            workflow.next_escalation_at = None
            workflow.updated_at = now

            processed.append({
                "incident_id": workflow.incident_id,
                "status": "ACTION_TAKEN",
            })
            continue

        # Teacher -> HOD
        if workflow.current_level == 1:
            users = get_department_hods(
                db,
                workflow.classroom,
            )
            next_level = 2
            role = "hod"

        # HOD -> Principal
        elif workflow.current_level == 2:
            users = get_principals(db)
            next_level = 3
            role = "principal"

        else:
            # Principal is the final escalation level.
            workflow.status = "AWAITING_PRINCIPAL_ACTION"
            workflow.next_escalation_at = None
            workflow.updated_at = now

            processed.append({
                "incident_id": workflow.incident_id,
                "status": "AWAITING_PRINCIPAL_ACTION",
            })
            continue

        # Retry later if no recipient is assigned.
        if not users:
            workflow.next_escalation_at = (
                now + timedelta(minutes=15)
            )
            workflow.updated_at = now

            processed.append({
                "incident_id": workflow.incident_id,
                "status": "RECIPIENT_NOT_FOUND",
            })
            continue

        create_notifications(
            db=db,
            incident_id=workflow.incident_id,
            classroom=workflow.classroom,
            users=users,
            level=next_level,
            role=role,
        )

        workflow.current_level = next_level
        workflow.updated_at = now

        if next_level == 2:
            workflow.next_escalation_at = (
                now + timedelta(minutes=ESCALATION_MINUTES)
            )
        else:
            # Principal is the final level.
            workflow.next_escalation_at = None
            workflow.status = "AWAITING_PRINCIPAL_ACTION"

        processed.append({
            "incident_id": workflow.incident_id,
            "status": "ESCALATED",
            "new_level": next_level,
        })

    db.commit()

    return {
        "processed_count": len(processed),
        "results": processed,
    }
