from fastapi import APIRouter, HTTPException
from app.database import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.sql_models import User
from app.schemas.user_schema import UserCreate, UserLogin
from app.utils.password_hash import (
    hash_password,
    verify_password
)
from app.utils.jwt_handler import create_access_token

router = APIRouter()

@router.post("/login")
async def login(user: UserLogin, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == str(user.email)))
    existing_user = result.scalar_one_or_none()

    if not existing_user:

        raise HTTPException(
            status_code=400,
            detail="Invalid email"
        )

    # CHECK BLOCKED USER
    if existing_user.is_blocked:

        raise HTTPException(
            status_code=403,
            detail="Your account has been blocked"
        )

    valid_password = verify_password(
        user.password,
        existing_user.hashed_password
    )

    if not valid_password:

        raise HTTPException(
            status_code=400,
            detail="Invalid password"
        )

    token = create_access_token(
        {
            "email": existing_user.email,
            "role": existing_user.role,
            "sub": str(existing_user.id)
        }
    )

    return {

        "access_token": token,

        "role": existing_user.role
    }