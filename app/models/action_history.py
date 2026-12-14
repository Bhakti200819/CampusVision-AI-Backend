
from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
)

from app.auth_database import Base


class StudentActionHistory(Base):
    __tablename__ = "campusvision_student_action_history"

    id = Column(Integer, primary_key=True, index=True)

    incident_id = Column(
        String(50),
        nullable=False,
        index=True,
    )

    student_name = Column(String(150), nullable=False)
    roll_number = Column(String(50), nullable=False)
    department = Column(String(100), nullable=False)
    classroom = Column(String(100), nullable=False)

    mobile_details = Column(Text, nullable=True)

    action_type = Column(String(100), nullable=False)
    action_description = Column(Text, nullable=False)

    evidence_image = Column(String(500), nullable=True)

    action_by_user_id = Column(
        Integer,
        ForeignKey("campusvision_users.id"),
        nullable=False,
    )

    action_by_name = Column(String(100), nullable=False)

    action_by_role = Column(String(30), nullable=False)

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )
