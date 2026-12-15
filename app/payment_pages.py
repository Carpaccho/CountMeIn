from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app import lifecycle
from app.auth import DB, current_user
from app.friends import address_book, templates
from app.models import PaymentSession, User
from app.payment_api import get_payment

router = APIRouter(prefix="/payments", include_in_schema=False)
Visitor = Annotated[User | None, Depends(current_user)]
LABELS = {
    "draft": "Черновик", "awaiting_confirmations": "Ждём подтверждений",
    "ready_to_pay": "Перевод продавцу", "completed": "Оплачено",
    "expired": "Время истекло", "failed": "Платёж отклонён",
    "pending": "Ожидает решения", "confirmed": "Подтверждено", "rejected": "Отклонено",
}


@router.get("")
def new_payment(request: Request, db: DB, user: Visitor):
    if not user:
        return RedirectResponse("/")
    recent = db.scalars(select(PaymentSession).where(
        PaymentSession.creator_user_id == user.id
    ).order_by(PaymentSession.created_at.desc()).limit(5)).all()
    return templates.TemplateResponse(request=request, name="index.html", context={
        "page": "new", "user": user, "friends": address_book(db, user.id),
        "recent": recent,
    })


@router.get("/{payment_id}")
def payment_page(payment_id: UUID, request: Request, db: DB, user: Visitor):
    if not user:
        return RedirectResponse("/")
    payment = get_payment(payment_id, db, user)
    return templates.TemplateResponse(request=request, name="index.html", context={
        "page": "status", "user": user, "payment": payment, "labels": LABELS,
        "remaining": max(0, (payment.expires_at - lifecycle.now()).total_seconds()),
    })
