from fastapi import APIRouter, Depends, HTTPException, Query
from app.middleware.auth_middleware import get_current_user
from app.database import get_db
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.sql_models import Prediction
from uuid import UUID

router = APIRouter()

@router.get("/")
async def get_history(
    page:  int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    skip   = (page - 1) * limit
    uid = UUID(current_user["id"])
    result = await db.execute(
        select(Prediction)
        .where(Prediction.user_id == uid)
        .order_by(Prediction.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    predictions = [
        {"_id": str(doc.id), "user_id": str(doc.user_id), "input": doc.input,
         "result": doc.result, "created_at": doc.created_at}
        for doc in result.scalars().all()
    ]
    total_result = await db.execute(
        select(func.count()).select_from(Prediction).where(Prediction.user_id == uid)
    )
    total = total_result.scalar_one()

    return {
        "predictions": predictions,
        "total":       total,
        "page":        page,
        "pages":       (total + limit - 1) // limit
    }

@router.get("/{prediction_id}")
async def get_prediction(
    prediction_id: str,
    current_user:  dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        prediction_uid = UUID(prediction_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid prediction ID")
    result = await db.execute(select(Prediction).where(
        Prediction.id == prediction_uid,
        Prediction.user_id == UUID(current_user["id"]),
    ))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Prediction not found")
    return {"_id": str(doc.id), "user_id": str(doc.user_id), "input": doc.input,
            "result": doc.result, "created_at": doc.created_at}

@router.delete("/{prediction_id}")
async def delete_prediction(
    prediction_id: str,
    current_user:  dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        prediction_uid = UUID(prediction_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid prediction ID")
    result = await db.execute(select(Prediction).where(
        Prediction.id == prediction_uid,
        Prediction.user_id == UUID(current_user["id"]),
    ))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Prediction not found")
    await db.delete(doc)
    await db.commit()
    return {"message": "Prediction deleted "}


@router.get("/stats/summary")
async def get_stats(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    uid = UUID(current_user["id"])
    result = await db.execute(select(
        func.count(Prediction.id),
        func.avg(Prediction.predicted_premium),
        func.max(Prediction.predicted_premium),
        func.min(Prediction.predicted_premium),
        func.avg(Prediction.risk_score),
    ).where(Prediction.user_id == uid))
    total, avg_premium, max_premium, min_premium, avg_risk = result.one()
    return {
        "total": total or 0,
        "avg_premium": round(avg_premium or 0, 2),
        "max_premium": round(max_premium or 0, 2),
        "min_premium": round(min_premium or 0, 2),
        "avg_risk": round(avg_risk or 0, 2),
    }