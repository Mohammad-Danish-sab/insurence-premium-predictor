from fastapi import APIRouter, Depends, HTTPException
from datetime import datetime
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.sql_models import Blog
from app.middleware.admin_middleware import admin_required

from app.models.blog_model import BlogCreate, blog_structure

from app.utils.activity_logger import create_activity_log


router = APIRouter(
    prefix="/api/blogs",
    tags=["Blogs"]
)

@router.post("/admin")
async def create_blog(
    blog: BlogCreate,
    admin: dict = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    new_blog = Blog(
        title=blog.title,
        description=getattr(blog, "description", None),
        content=blog.content,
        image=blog.image,
    )
    db.add(new_blog)
    await db.commit()
    await db.refresh(new_blog)

    await create_activity_log(db, "Created Blog", admin["email"], "admin")
    await db.commit()

    return {
        "message": "Blog created successfully",
        "blog_id": str(new_blog.id)
    }

@router.get("/")
async def get_all_blogs(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Blog).order_by(Blog.created_at.desc()))
    blogs = [
        {"_id": str(blog.id), "title": blog.title, "description": blog.description,
         "content": blog.content, "image": blog.image, "created_at": blog.created_at,
         "updated_at": blog.updated_at}
        for blog in result.scalars().all()
    ]

    return {
        "blogs": blogs
    }


@router.get("/{blog_id}")
async def get_single_blog(blog_id: str, db: AsyncSession = Depends(get_db)):
    try:
        uid = UUID(blog_id)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=400,
            detail="Invalid blog ID"
        )
    blog = (await db.execute(select(Blog).where(Blog.id == uid))).scalar_one_or_none()

    if not blog:

        raise HTTPException(
            status_code=404,
            detail="Blog not found"
        )

    return {"_id": str(blog.id), "title": blog.title, "description": blog.description,
            "content": blog.content, "image": blog.image, "created_at": blog.created_at,
            "updated_at": blog.updated_at}


@router.put("/admin/{blog_id}")
async def update_blog(
    blog_id: str,
    updated_blog: BlogCreate,
    admin: dict = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    try:
        uid = UUID(blog_id)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=400,
            detail="Invalid blog ID"
        )
    blog = (await db.execute(select(Blog).where(Blog.id == uid))).scalar_one_or_none()
    if not blog:
        raise HTTPException(
            status_code=404,
            detail="Blog not found"
        )
    blog.title = updated_blog.title
    blog.description = getattr(updated_blog, "description", blog.description)
    blog.content = updated_blog.content
    blog.image = updated_blog.image
    await db.commit()
    await create_activity_log(db, "Updated Blog", admin["email"], "admin")
    await db.commit()

    return {
        "message": "Blog updated successfully"
    }


@router.delete("/admin/{blog_id}")
async def delete_blog(
    blog_id: str,
    admin: dict = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    try:
        uid = UUID(blog_id)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=400,
            detail="Invalid blog ID"
        )
    blog = (await db.execute(select(Blog).where(Blog.id == uid))).scalar_one_or_none()
    if not blog:
        raise HTTPException(
            status_code=404,
            detail="Blog not found"
        )
    await db.delete(blog)
    await db.commit()
    await create_activity_log(db, "Deleted Blog", admin["email"], "admin")
    await db.commit()

    return {
        "message": "Blog deleted successfully"
    }