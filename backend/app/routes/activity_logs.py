from fastapi import APIRouter, Depends

from app.database import get_db

from app.middleware.admin_middleware import admin_required
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.sql_models import ActivityLog

router = APIRouter()


@router.get("/admin/activity-logs")
async def get_activity_logs(
    _: dict = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ActivityLog).order_by(ActivityLog.created_at.desc()))
    logs = [
        {"_id": str(log.id), "user_email": log.user_email, "action": log.action,
         "role": log.role, "created_at": log.created_at}
        for log in result.scalars().all()
    ]

    return {
        "activity_logs": logs
    }