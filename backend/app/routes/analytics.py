from fastapi import APIRouter, Depends
from app.middleware.auth_middleware import require_admin
from app.database import get_db
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.sql_models import Blog, Contact, Prediction, User

router = APIRouter()

@router.get("/admin/analytics")
async def get_analytics(
    current_user: dict = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    total_users = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    total_predictions = (await db.execute(select(func.count()).select_from(Prediction))).scalar_one()
    total_blogs = (await db.execute(select(func.count()).select_from(Blog))).scalar_one()
    total_contacts = (await db.execute(select(func.count()).select_from(Contact))).scalar_one()

    return {
        "total_users": total_users,
        "total_predictions": total_predictions,
        "total_blogs": total_blogs,
        "total_contacts": total_contacts
    }