
import asyncio
from app.auth_database import SessionLocal
from app.services.notification_service import process_due_escalations


async def escalation_loop():
    """Check pending escalations every 60 seconds."""

    while True:
        db = SessionLocal()

        try:
            result = process_due_escalations(db)

            if result["processed_count"] > 0:
                print("ESCALATION RESULTS:", result)

        except Exception as error:
            print("ESCALATION SCHEDULER ERROR:", error)

        finally:
            db.close()

        await asyncio.sleep(60)
