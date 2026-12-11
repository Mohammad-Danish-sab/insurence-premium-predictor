from datetime import datetime, timedelta, timezone
from uuid import UUID

from jose import jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.sql_models import User
from app.models.user import ChangePassword, UserLogin, UserSignup, UserUpdateProfile
from app.utils.activity_logger import create_activity_log


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict) -> str:
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def format_user(user: User) -> dict:
    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "avatar_url": user.avatar_url,
        "created_at": user.created_at,
        "last_login": user.last_login,
        "is_active": user.is_active,
        "is_blocked": user.is_blocked,
    }


async def create_user(db: AsyncSession, user: UserSignup) -> dict:
    result = await db.execute(select(User).where(User.email == str(user.email)))
    if result.scalar_one_or_none():
        raise ValueError("Email already registered")

    role = user.role.value if hasattr(user.role, "value") else str(user.role)
    db_user = User(
        full_name=user.full_name,
        email=str(user.email),
        phone=user.phone,
        hashed_password=hash_password(user.password),
        role=role,
        avatar_url="",
        is_active=True,
        is_blocked=False,
    )
    db.add(db_user)
    await db.commit()
    await db.refresh(db_user)

    token = create_access_token({"sub": str(db_user.id), "role": db_user.role})
    await create_activity_log(db, "New User Registered", db_user.email, db_user.role)
    await db.commit()

    return {
        "message": "User registered successfully",
        "access_token": token,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": format_user(db_user),
    }


async def login_user(db: AsyncSession, user: UserLogin) -> dict | None:
    result = await db.execute(select(User).where(User.email == str(user.email)))
    db_user = result.scalar_one_or_none()
    if not db_user:
        return None
    if not verify_password(user.password, db_user.hashed_password):
        return None
    if db_user.is_blocked:
        raise ValueError("Your account has been blocked")
    if not db_user.is_active:
        raise ValueError("Account is deactivated")

    db_user.last_login = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(db_user)

    token = create_access_token({"sub": str(db_user.id), "role": db_user.role})
    await create_activity_log(db, "User Logged In", db_user.email, db_user.role)
    await db.commit()

    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": format_user(db_user),
    }


async def get_user_by_id(db: AsyncSession, user_id: str) -> dict | None:
    try:
        uid = UUID(user_id)
    except (TypeError, ValueError):
        return None
    result = await db.execute(select(User).where(User.id == uid))
    user = result.scalar_one_or_none()
    return format_user(user) if user else None


async def update_profile(db: AsyncSession, user_id: str, data: UserUpdateProfile) -> dict:
    uid = UUID(user_id)
    result = await db.execute(select(User).where(User.id == uid))
    user = result.scalar_one_or_none()
    if not user:
        raise ValueError("User not found")

    update_fields = data.model_dump(exclude_none=True)
    if update_fields:
        for key, value in update_fields.items():
            setattr(user, key, value)
        await db.commit()
        await db.refresh(user)
        await create_activity_log(db, "Profile Updated", user.email, user.role)
        await db.commit()
    return format_user(user)


async def change_password(db: AsyncSession, user_id: str, data: ChangePassword) -> None:
    uid = UUID(user_id)
    result = await db.execute(select(User).where(User.id == uid))
    user = result.scalar_one_or_none()
    if not user:
        raise ValueError("User not found")
    if not verify_password(data.old_password, user.hashed_password):
        raise ValueError("Old password is incorrect")

    user.hashed_password = hash_password(data.new_password)
    await db.commit()
    await create_activity_log(db, "Password Changed", user.email, user.role)
    await db.commit()


async def get_all_users(db: AsyncSession, skip: int = 0, limit: int = 20) -> list[dict]:
    result = await db.execute(select(User).order_by(User.created_at.desc()).offset(skip).limit(limit))
    return [format_user(user) for user in result.scalars().all()]
