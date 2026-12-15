from datetime import datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.auth import DB, require_user
from app import lifecycle
from app.lifecycle import bank
from app.db import Settings
from app.models import BankOperation, Friend, ParticipantShare, PaymentSession, User
from app.payments import Share, money, parse_qr, split_shares

router = APIRouter(prefix="/payments", tags=["Payments"])
Creator = Annotated[User, Depends(require_user)]
simulator = APIRouter(prefix="/simulator/bank", tags=["Bank simulator"])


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
    return lifecycle.locked_payments().where(PaymentSession.creator_user_id == user_id)


def load_payment(payment_id: UUID, db: DB, user: User):
    payment = db.scalar(owned_payments(user.id).where(PaymentSession.id == payment_id))
    if payment is None:
        raise HTTPException(404)
    return payment


@router.get("/{payment_id}", response_model=PaymentView)
def get_payment(payment_id: UUID, db: DB, user: Creator):
    payment = load_payment(payment_id, db, user)
    lifecycle.expire(payment)
    return payment


def creator_decision(payment_id: UUID, db: DB, user: User, decision: str):
    payment = load_payment(payment_id, db, user)
    share = next(item for item in payment.participants if item.user_id == user.id)
    return lifecycle.decide(db, payment, share, decision)


@router.post("/{payment_id}/confirm", response_model=PaymentView)
def confirm(payment_id: UUID, db: DB, user: Creator):
    return creator_decision(payment_id, db, user, "confirm")


@router.post("/{payment_id}/reject", response_model=PaymentView)
def reject(payment_id: UUID, db: DB, user: Creator):
    return creator_decision(payment_id, db, user, "reject")


class BankDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["confirm", "reject"]


@simulator.post("/{operation_id}/decision", response_model=PaymentView)
def simulate(operation_id: UUID, data: BankDecision, db: DB, user: Creator):
    friend_payment = select(ParticipantShare.payment_id).join(BankOperation).where(
        BankOperation.id == operation_id, ParticipantShare.user_id.is_(None)
    ).scalar_subquery()
    payment = db.scalar(owned_payments(user.id).where(PaymentSession.id == friend_payment))
    if payment is None:
        raise HTTPException(404)
    share = next(item for item in payment.participants if item.bank_operation_id == operation_id)
    return lifecycle.decide(db, payment, share, data.decision)


def calculate(data: ScanRequest, user: User):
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
    return qr, shares


class Preview(BaseModel):
    merchant: str
    total: Decimal
    amounts: list[Decimal]


@router.post("/preview", response_model=Preview)
def preview(data: ScanRequest, user: Creator):
    qr, shares = calculate(data, user)
    return Preview(merchant=qr.merchant, total=qr.amount, amounts=[s.amount for s in shares])


@router.post("/scan", response_model=PaymentView, status_code=201, responses={200: {"model": PaymentView}})
def scan(data: ScanRequest, response: Response, db: DB, user: Creator):
    qr, shares = calculate(data, user)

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
        lifecycle.expire(existing)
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
        expires_at=lifecycle.now() + timedelta(seconds=Settings().payment_ttl_seconds),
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
