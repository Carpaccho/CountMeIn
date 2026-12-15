from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from typing import Annotated
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, SecretStr
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import Settings, get_session
from app.models import LoginSession, User

router = APIRouter(prefix="/auth", tags=["Auth"])
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
DB = Annotated[Session, Depends(get_session, scope="function")]
COOKIE = "countmein_session"
TTL = 8 * 3600
hasher = PasswordHasher()
dummy_hash = hasher.hash(token_urlsafe())


class Credentials(BaseModel):
    username: str
    password: SecretStr


class Profile(BaseModel):
    id: UUID
    username: str
    display_name: str


def token_hash(token: str):
    return sha256(token.encode()).hexdigest()


def current_user(request: Request, db: DB):
    token = request.cookies.get(COOKIE)
    if token:
        return db.scalar(select(User).join(LoginSession).where(
            LoginSession.token_hash == token_hash(token),
            LoginSession.expires_at > func.now(),
        ))
    return None


def require_user(user: Annotated[User | None, Depends(current_user)]) -> User:
    if user is None:
        raise HTTPException(401)
    return user


@router.post("/login", response_model=Profile)
def login(data: Credentials, request: Request, response: Response, db: DB):
    user = db.scalar(select(User).where(User.username == data.username.strip()))
    try:
        hasher.verify(user.password_hash if user else dummy_hash, data.password.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(401) from None
    if not user:
        raise HTTPException(401)

    previous = token_hash(request.cookies.get(COOKIE, ""))
    db.execute(delete(LoginSession).where(
        (LoginSession.expires_at <= func.now()) | (LoginSession.token_hash == previous)
    ))
    token = token_urlsafe(32)
    db.add(LoginSession(token_hash=token_hash(token), user_id=user.id,
                        expires_at=datetime.now(UTC) + timedelta(seconds=TTL)))
    response.set_cookie(COOKIE, token, max_age=TTL, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https" or Settings().cookie_secure)
    return user


@router.get("/me", response_model=Profile)
def me(user: Annotated[User, Depends(require_user)]):
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: DB,
           user: Annotated[User, Depends(require_user)]):
    db.execute(delete(LoginSession).where(
        LoginSession.token_hash == token_hash(request.cookies[COOKIE])
    ))
    response.delete_cookie(COOKIE)


def home(request: Request, user: Annotated[User | None, Depends(current_user)]):
    return templates.TemplateResponse(request=request, name="index.html", context={"user": user})
