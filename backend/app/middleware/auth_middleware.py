from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError, ExpiredSignatureError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID

from app.config import settings
from app.database import get_db
from app.models.sql_models import User


# =========================
# OAuth2 Scheme
# =========================

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/auth/login"
)


# =========================
# Decode JWT Token
# =========================
def decode_token(token: str):

    try:

        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM]
        )

        user_id = payload.get("sub")

        role = payload.get("role")

        if not user_id:

            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )

        try:
            UUID(str(user_id))
        except (TypeError, ValueError):
            raise HTTPException(status_code=401, detail="Invalid user id")

        return {
            "id": user_id,
            "role": role
        }

    except JWTError:

        raise HTTPException(
            status_code=401,
            detail="Token expired or invalid"
        )

# =========================
# Get Current User
# =========================

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
):

    token_data = decode_token(token)

    user_id = UUID(token_data["id"])
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    # Check active account
    if not user.is_active or user.is_blocked:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account deactivated"
        )

    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "phone": user.phone,
        "avatar_url": user.avatar_url,
    }


# =========================
# Admin Access
# =========================

async def require_admin(
    current_user: dict = Depends(get_current_user)
):

    if current_user["role"] != "admin":

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )

    return current_user


# =========================
# Agent Access
# =========================

async def require_agent(
    current_user: dict = Depends(get_current_user)
):

    if current_user["role"] not in ["agent", "admin"]:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent/Admin access required"
        )

    return current_user


# =========================
# Optional Auth
# =========================

optional_oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/auth/login",
    auto_error=False
)


async def get_optional_user(
    token: str = Depends(optional_oauth2_scheme),
    db: AsyncSession = Depends(get_db),
):

    if not token:
        return None

    try:

        token_data = decode_token(token)

        user_id = UUID(token_data["id"])
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()

        if not user:
            return None

        return {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        }

    except Exception:
        return None