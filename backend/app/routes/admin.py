from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.middleware.auth_middleware import require_admin
from app.models.sql_models import Blog, Contact, Prediction, User


router = APIRouter()


def public_user(user: User) -> dict:
    return {
        "_id": str(user.id),
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "avatar_url": user.avatar_url,
        "is_active": user.is_active,
        "is_blocked": user.is_blocked,
        "created_at": user.created_at,
    }


def public_prediction(prediction: Prediction) -> dict:
    return {
        "_id": str(prediction.id),
        "id": str(prediction.id),
        "user_id": str(prediction.user_id) if prediction.user_id else None,
        "input": prediction.input,
        "result": prediction.result,
        "created_at": prediction.created_at,
    }


@router.get("/dashboard")
async def admin_dashboard(_: dict = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    counts = await db.execute(select(
        func.count(func.distinct(User.id)),
        func.count(func.distinct(Prediction.id)),
        func.count(func.distinct(Blog.id)),
        func.count(func.distinct(Contact.id)),
    ))
    total_users, total_predictions, total_blogs, total_contacts = counts.one()

    recent_users = (await db.execute(select(User).order_by(User.created_at.desc()).limit(5))).scalars().all()
    recent_predictions = (await db.execute(select(Prediction).order_by(Prediction.created_at.desc()).limit(5))).scalars().all()

    return {
        "analytics": {
            "total_users": total_users,
            "total_predictions": total_predictions,
            "total_blogs": total_blogs,
            "total_contacts": total_contacts,
        },
        "recent_users": [public_user(user) for user in recent_users],
        "recent_predictions": [public_prediction(prediction) for prediction in recent_predictions],
    }


@router.get("/users")
async def get_all_users(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    _: dict = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * limit
    users = (await db.execute(select(User).order_by(User.created_at.desc()).offset(offset).limit(limit))).scalars().all()
    total = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    return {"users": [public_user(user) for user in users], "total": total, "page": page, "limit": limit}


@router.get("/predictions")
async def get_all_predictions(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    smoker: str | None = None,
    region: str | None = None,
    min_premium: float | None = None,
    max_premium: float | None = None,
    _: dict = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    statement = select(Prediction)
    if smoker:
        statement = statement.where(Prediction.smoker == (smoker.lower() == "true"))
    if region:
        statement = statement.where(Prediction.region == region)
    if min_premium is not None:
        statement = statement.where(Prediction.predicted_premium >= min_premium)
    if max_premium is not None:
        statement = statement.where(Prediction.predicted_premium <= max_premium)

    count_statement = select(func.count()).select_from(Prediction)
    if smoker:
        count_statement = count_statement.where(Prediction.smoker == (smoker.lower() == "true"))
    if region:
        count_statement = count_statement.where(Prediction.region == region)
    if min_premium is not None:
        count_statement = count_statement.where(Prediction.predicted_premium >= min_premium)
    if max_premium is not None:
        count_statement = count_statement.where(Prediction.predicted_premium <= max_premium)

    offset = (page - 1) * limit
    predictions = (await db.execute(statement.order_by(Prediction.created_at.desc()).offset(offset).limit(limit))).scalars().all()
    total = (await db.execute(count_statement)).scalar_one()
    return {
        "predictions": [public_prediction(prediction) for prediction in predictions],
        "total": total,
        "page": page,
        "limit": limit,
        "filters": {"smoker": smoker, "region": region, "min_premium": min_premium, "max_premium": max_premium},
    }


@router.delete("/predictions/{prediction_id}")
async def delete_prediction(
    prediction_id: str,
    _: dict = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        uid = UUID(prediction_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid prediction ID")
    prediction = (await db.execute(select(Prediction).where(Prediction.id == uid))).scalar_one_or_none()
    if not prediction:
        raise HTTPException(status_code=404, detail="Prediction not found")
    await db.delete(prediction)
    await db.commit()
    return {"message": "Prediction deleted successfully"}


@router.get("/stats")
async def admin_stats(_: dict = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    total_users = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    total_predictions = (await db.execute(select(func.count()).select_from(Prediction))).scalar_one()
    averages = (await db.execute(select(func.avg(Prediction.predicted_premium), func.avg(Prediction.risk_score)))).one()
    avg_premium, avg_risk = averages
    return {
        "total_users": total_users,
        "total_predictions": total_predictions,
        "avg_premium": round(avg_premium or 0, 2),
        "avg_risk_score": round(avg_risk or 0, 2),
    }


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: str,
    _: dict = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        uid = UUID(user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid user ID")
    user = (await db.execute(select(User).where(User.id == uid))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    await db.delete(user)
    await db.commit()
    return {"message": "User and predictions deleted"}


@router.put("/users/block/{user_id}")
async def block_user(user_id: str, _: dict = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    try:
        uid = UUID(user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid user ID")
    user = (await db.execute(select(User).where(User.id == uid))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_blocked = True
    await db.commit()
    return {"message": "User blocked successfully"}


@router.put("/users/unblock/{user_id}")
async def unblock_user(user_id: str, _: dict = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    try:
        uid = UUID(user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid user ID")
    user = (await db.execute(select(User).where(User.id == uid))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_blocked = False
    await db.commit()
    return {"message": "User unblocked successfully"}
