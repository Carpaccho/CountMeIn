from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.auth import DB, require_user
from app.bank import BankSimulator
from app.db import Settings
from app.models import Friend, ParticipantShare, PaymentSession, User
from app.payments import Share, money, parse_qr, split_shares

router = APIRouter(prefix="/payments", tags=["Payments"])
Creator = Annotated[User, Depends(require_user)]
bank = BankSimulator()


class ExplicitShare(BaseModel):
    model_config = ConfigDict(extra="forbid")
    participant_id: UUID
    amount: str = Field(examples=["400.00"])


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    qr_payload: str = Field(examples=[
        "countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=order-1001"
    ])
    friend_ids: list[UUID] = Field(default_factory=list)
    shares: list[ExplicitShare] | None = None


class ShareView(BaseModel):
    participant_id: UUID
    name: str
    user_id: UUID | None
    friend_id: UUID | None
    amount: Decimal
    status: str
    bank_operation_id: UUID


class PaymentView(BaseModel):
    id: UUID
    creator_user_id: UUID
    payment_reference: str
    merchant_details: str
    total_amount: Decimal
    currency: str
    status: str
    created_at: datetime
    expires_at: datetime
    participants: list[ShareView]


def owned_payments(user_id: UUID):
    return select(PaymentSession).where(PaymentSession.creator_user_id == user_id).options(
        joinedload(PaymentSession.participants).joinedload(ParticipantShare.operation)
    )


@router.get("/{payment_id}", response_model=PaymentView)
def get_payment(payment_id: UUID, db: DB, user: Creator):
    payment = db.scalar(owned_payments(user.id).where(PaymentSession.id == payment_id))
    if payment is None:
        raise HTTPException(404)
    return payment


@router.post("/scan", response_model=PaymentView, status_code=201, responses={200: {"model": PaymentView}})
def scan(data: ScanRequest, response: Response, db: DB, user: Creator):
    try:
        qr = parse_qr(data.qr_payload)
        explicit = None if data.shares is None else [
            Share(s.participant_id, money(s.amount)) for s in data.shares
        ]
        shares = split_shares(qr.amount, user.id, data.friend_ids, explicit)
    except ValueError:
        raise HTTPException(422) from None
    # Keep indexed references within the PostgreSQL B-tree key limit.
    if len(qr.payment_reference) > 512:
        raise HTTPException(422)

    # Serialize scans per creator before checking the idempotency key.
    db.execute(select(User.id).where(User.id == user.id).with_for_update(key_share=True))
    existing = db.scalar(owned_payments(user.id).where(
        PaymentSession.payment_reference == qr.payment_reference
    ))
    if existing:
        if (existing.merchant_details != qr.merchant or existing.currency != qr.currency
                or existing.total_amount != qr.amount
                or [Share(p.participant_id, p.amount) for p in existing.participants] != shares):
            raise HTTPException(409)
        response.status_code = 200
        return existing

    # Lock in UUID order, but preserve the client's ordering for rounding.
    rows = db.scalars(select(Friend).where(
        Friend.owner_user_id == user.id, Friend.id.in_(data.friend_ids)
    ).order_by(Friend.id).with_for_update())
    friends = {friend.id: friend for friend in rows}
    if len(friends) != len(data.friend_ids):
        raise HTTPException(404)

    payment = PaymentSession(
        creator_user_id=user.id, payment_reference=qr.payment_reference,
        merchant_details=qr.merchant, total_amount=qr.amount, currency=qr.currency,
        expires_at=datetime.now(UTC) + timedelta(seconds=Settings().payment_ttl_seconds),
        participants=[],
    )
    db.add(payment)
    db.flush()
    for position, item in enumerate(shares):
        friend = friends.get(item.participant_id)
        share = ParticipantShare(
            position=position, participant_id=item.participant_id, amount=item.amount,
            name=friend.name if friend else user.display_name,
            user_id=None if friend else user.id, friend_id=friend.id if friend else None,
        )
        payment.participants.append(share)
        bank.request(share, friend.payment_details if friend else f"demo-bank:{user.id}")
    db.flush()
    payment.status = "awaiting_confirmations"
    return payment
