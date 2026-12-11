from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sql_models import ActivityLog

async def create_activity_log(
    db: AsyncSession,
    action: str,
    user_email: str,
    role: str = "user"
):
    db.add(ActivityLog(action=action, user_email=user_email, role=role))