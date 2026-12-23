"""JWT identifies an account. Current membership and permissions come from PostgreSQL."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.db.models import Account, AuditEvent

router = APIRouter(prefix="/api/auth", tags=["identity"])
hasher = PasswordHasher()
DUMMY = hasher.hash("unknown-account")
ISSUER = "esg-copilot"
AUDIENCE = "esg-api"
TTL = 1800


def transaction(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as db, db.begin():
        yield db


DB = Annotated[Session, Depends(transaction, scope="function")]
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def unauthorized():
    return HTTPException(
        401, "Invalid or expired credentials", headers={"WWW-Authenticate": "Bearer"}
    )


def audit(db: Session, request: Request, user: Account, action: str, target: UUID | None = None):
    db.add(
        AuditEvent(
            tenant_id=user.tenant_id,
            actor_id=user.id,
            action=action,
            request_id=request.state.request_id,
            target_id=target,
        )
    )


def identify(db: Session, actor: UUID):
    # A transaction-local setting disappears before the connection returns to the pool.
    db.execute(text("SELECT set_config('app.actor', :actor, true)"), {"actor": str(actor)})


def current_user(request: Request, db: DB, credentials: Credentials) -> Account:
    if not credentials or len(credentials.credentials) > 2048:
        raise unauthorized()
    try:
        claims = jwt.decode(
            credentials.credentials,
            request.app.state.settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["sub", "iat", "exp", "iss", "aud"]},
        )
        actor = UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
        raise unauthorized() from None
    identify(db, actor)
    user = db.get(Account, actor)
    if user is None or not user.active:
        raise unauthorized()
    request.app.state.limits.check("user", user.id, 120)
    request.app.state.limits.check("tenant", user.tenant_id, 600)
    return user


User = Annotated[Account, Depends(current_user)]


def require_admin(user: User) -> Account:
    if user.role != "admin":
        raise HTTPException(403, "Administrator permission required")
    return user


Admin = Annotated[Account, Depends(require_admin)]


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-z0-9._-]{1,80}$")
    password: SecretStr = Field(min_length=1, max_length=256)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = TTL


class Profile(BaseModel):
    id: UUID
    username: str
    tenant_id: UUID
    role: str
    groups: tuple[str, ...]


@router.post("/login")
def login(body: Login, request: Request, db: DB) -> Token:
    request.app.state.limits.check(
        "login", request.client.host if request.client else "unknown", 30
    )
    db.execute(text("SELECT set_config('app.login', :username, true)"), {"username": body.username})
    user = db.scalar(select(Account).where(Account.username == body.username))
    try:
        hasher.verify(user.password_hash if user else DUMMY, body.password.get_secret_value())
    except VerifyMismatchError:
        raise unauthorized() from None
    if not user or not user.active:
        raise unauthorized()
    identify(db, user.id)
    audit(db, request, user, "login")
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + timedelta(seconds=TTL),
        },
        request.app.state.settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    return Token(access_token=token)


@router.get("/me")
def profile(user: User) -> Profile:
    return Profile.model_validate(user, from_attributes=True)
