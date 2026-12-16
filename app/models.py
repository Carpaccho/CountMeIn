from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.payments import MONEY_PRECISION, MONEY_SCALE

MONEY = Numeric(MONEY_PRECISION, MONEY_SCALE, asdecimal=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    display_name: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LoginSession(Base):
    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Friend(Base):
    __tablename__ = "friends"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]
    payment_details: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PaymentSession(Base):
    __tablename__ = "payment_sessions"
    __table_args__ = (
        UniqueConstraint("creator_user_id", "payment_reference"),
        CheckConstraint("total_amount > 0"),
        CheckConstraint("status IN ('draft','awaiting_confirmations','ready_to_pay','completed','failed','expired')"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    creator_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    payment_reference: Mapped[str]
    merchant_details: Mapped[str]
    total_amount: Mapped[Decimal] = mapped_column(MONEY)
    currency: Mapped[str]
    status: Mapped[str] = mapped_column(default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    participants: Mapped[list["ParticipantShare"]] = relationship(order_by="ParticipantShare.position")


class ParticipantShare(Base):
    __tablename__ = "participant_shares"
    __table_args__ = (
        UniqueConstraint("payment_id", "position"),
        UniqueConstraint("payment_id", "participant_id"),
        CheckConstraint("amount > 0"),
        CheckConstraint("status IN ('pending','confirmed','rejected','expired')"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    payment_id: Mapped[UUID] = mapped_column(ForeignKey("payment_sessions.id", ondelete="CASCADE"))
    position: Mapped[int]
    # Original identity and label survive deletion of an address-book entry.
    participant_id: Mapped[UUID]
    name: Mapped[str]
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    friend_id: Mapped[UUID | None] = mapped_column(ForeignKey("friends.id", ondelete="SET NULL"), index=True)
    amount: Mapped[Decimal] = mapped_column(MONEY)
    status: Mapped[str] = mapped_column(default="pending")
    operation: Mapped["BankOperation"] = relationship()

    @property
    def bank_operation_id(self) -> UUID:
        return self.operation.id


class BankOperation(Base):
    __tablename__ = "bank_operations"
    __table_args__ = (CheckConstraint("status IN ('pending','confirmed','rejected','expired')"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    share_id: Mapped[UUID] = mapped_column(ForeignKey("participant_shares.id", ondelete="CASCADE"), unique=True)
    payment_details: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(MONEY)
    status: Mapped[str] = mapped_column(default="pending")


class MerchantTransfer(Base):
    __tablename__ = "merchant_transfers"

    payment_id: Mapped[UUID] = mapped_column(
        ForeignKey("payment_sessions.id", ondelete="CASCADE"), primary_key=True
    )
    merchant_details: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(MONEY)
    currency: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
