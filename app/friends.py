from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.auth import DB, current_user, require_user
from app.lifecycle import expire_due
from app.models import Friend, ParticipantShare, PaymentSession, User

router = APIRouter(prefix="/friends", tags=["Friends"])
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
Owner = Annotated[User, Depends(require_user)]


class FriendCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=100, pattern=r"^[^\x00]+$")
    payment_details: str = Field(pattern=r"^demo-bank:[a-zA-Z0-9_-]{1,64}$",
                                 examples=["demo-bank:friend-001"])


class FriendView(BaseModel):
    id: UUID
    name: str
    payment_details: str
    created_at: datetime


def address_book(db: DB, owner_id: UUID):
    return db.scalars(select(Friend).where(
        Friend.owner_user_id == owner_id
    ).order_by(Friend.name, Friend.id)).all()


@router.get("", response_model=list[FriendView])
def list_friends(db: DB, user: Owner):
    return address_book(db, user.id)


@router.post("", status_code=201, response_model=FriendView)
def add_friend(data: FriendCreate, db: DB, user: Owner):
    friend = Friend(owner_user_id=user.id, **data.model_dump())
    db.add(friend)
    db.flush()
    return friend


@router.delete("/{friend_id}", status_code=204)
def remove_friend(friend_id: UUID, db: DB, user: Owner):
    friend = db.scalar(select(Friend).where(
        Friend.id == friend_id, Friend.owner_user_id == user.id
    ).with_for_update())
    if friend is None:
        raise HTTPException(404)
    expire_due(db, friend_id)
    active = db.scalar(select(ParticipantShare.id).join(PaymentSession).where(
        ParticipantShare.friend_id == friend_id,
        PaymentSession.status.in_(("draft", "awaiting_confirmations", "ready_to_pay")),
    ).limit(1))
    if active:
        raise HTTPException(409)
    db.delete(friend)


def home(request: Request, db: DB, user: Annotated[User | None, Depends(current_user)]):
    return templates.TemplateResponse(
        request=request, name="index.html",
        context={"user": user, "friends": address_book(db, user.id) if user else []},
    )
