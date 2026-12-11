from fastapi import APIRouter, Depends, HTTPException
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.sql_models import Contact

from app.database import get_db

from app.middleware.admin_middleware import admin_required

from app.schemas.contact_schema import ContactCreate

from app.models.contact_model import contact_structure

router = APIRouter()

@router.post("/contact")
async def create_contact_message(
    contact: ContactCreate,
    db: AsyncSession = Depends(get_db),
):
    new_contact = Contact(
        name=contact.name,
        email=str(contact.email),
        subject=contact.subject,
        message=contact.message,
        status="pending",
    )
    db.add(new_contact)
    await db.commit()
    await db.refresh(new_contact)

    return {

        "message": "Message sent successfully",

        "contact_id": str(new_contact.id)
    }

@router.get("/admin/contacts")
async def get_all_contacts(
    _: dict = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Contact).order_by(Contact.created_at.desc()))
    contacts = [
        {"_id": str(contact.id), "name": contact.name, "email": contact.email,
         "subject": contact.subject, "message": contact.message, "status": contact.status,
         "created_at": contact.created_at}
        for contact in result.scalars().all()
    ]

    return {
        "contacts": contacts
    }

@router.put("/admin/contacts/{contact_id}")
async def mark_contact_resolved(
    contact_id: str,
    _: dict = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    try:
        uid = UUID(contact_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid contact ID")
    contact = (await db.execute(select(Contact).where(Contact.id == uid))).scalar_one_or_none()
    if not contact:
            raise HTTPException(
                status_code=404,
                detail="Contact not found"
            )
    contact.status = "resolved"
    await db.commit()
    return {"message": "Contact marked resolved"}
    

@router.delete("/admin/contacts/{contact_id}")
async def delete_contact(
    contact_id: str,
    _: dict = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    try:
        uid = UUID(contact_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid contact ID")
    contact = (await db.execute(select(Contact).where(Contact.id == uid))).scalar_one_or_none()
    if not contact:
            raise HTTPException(
                status_code=404,
                detail="Contact not found"
            )
    await db.delete(contact)
    await db.commit()
    return {"message": "Contact deleted successfully"}