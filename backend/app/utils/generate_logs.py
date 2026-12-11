from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sql_models import ActivityLog


async def create_activity_log(
    db: AsyncSession,
    user_email,
    action,
    role
):
    db.add(ActivityLog(user_email=user_email, action=action, role=role))