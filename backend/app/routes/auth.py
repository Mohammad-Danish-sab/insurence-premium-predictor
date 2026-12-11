from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.user import UserSignup, UserLogin
from app.services.auth_service import create_user, login_user



from app.models.user import (
    UserSignup,
    UserLogin,
    UserUpdateProfile,
    ChangePassword
)

from app.services.auth_service import (
    create_user,
    login_user,
    get_user_by_id,
    update_profile,
    change_password
)

from app.middleware.auth_middleware import get_current_user

router = APIRouter()

@router.post("/signup")
async def signup(user: UserSignup, db: AsyncSession = Depends(get_db)):
    try:
        result = await create_user(db, user)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/login")
async def login(user: UserLogin, db: AsyncSession = Depends(get_db)):
    try:
        result = await login_user(db, user)
        if not result:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/me")
async def get_profile(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user = await get_user_by_id(db, current_user["id"])
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@router.put("/me")
async def update_my_profile(
    data: UserUpdateProfile,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        updated = await update_profile(db, current_user["id"], data)
        return {"message": "Profile updated ✅", "user": updated}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/change-password")
async def change_my_password(
    data: ChangePassword,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await change_password(db, current_user["id"], data)
        return {"message": "Password changed successfully ✅"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))