from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.bank import BankSimulator
from app.models import ParticipantShare, PaymentSession

bank = BankSimulator()
WAITING = "awaiting_confirmations"


def now():
    return datetime.now(UTC)


def locked_payments(*, skip_locked=False):
    # Load shares in a separate statement AFTER acquiring the parent lock.
    # A concurrent decision may have changed them while this query waited.
    return select(PaymentSession).with_for_update(skip_locked=skip_locked).options(
        selectinload(PaymentSession.participants).joinedload(ParticipantShare.operation)
    )


def set_status(share: ParticipantShare, status: str):
    share.status = share.operation.status = status


def expire(payment: PaymentSession):
    if payment.status == WAITING and now() >= payment.expires_at:
        for share in payment.participants:
            if share.status == "pending":
                set_status(share, "expired")
        payment.status = "expired"


def expire_due(db: Session, friend_id=None):
    query = locked_payments(skip_locked=friend_id is None).where(
        PaymentSession.status == WAITING, PaymentSession.expires_at <= now()
    ).order_by(PaymentSession.id)
    if friend_id is None:
        query = query.limit(100)
    else:
        query = query.where(PaymentSession.participants.any(ParticipantShare.friend_id == friend_id))
    for payment in db.scalars(query):
        expire(payment)


def decide(db: Session, payment: PaymentSession, share: ParticipantShare, decision: str):
    expire(payment)
    if payment.status != WAITING or share.status != "pending":
        return payment
    if decision == "reject":
        set_status(share, "rejected")
        payment.status = "failed"
    elif decision == "confirm":
        set_status(share, "confirmed")
        if all(item.status == "confirmed" for item in payment.participants):
            payment.status = "ready_to_pay"
            db.flush()
            db.add(bank.pay_merchant(payment))
            db.flush()
            payment.status = "completed"
    else:
        raise ValueError("Unknown decision")
    return payment
