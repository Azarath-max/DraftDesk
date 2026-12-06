import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models, schemas, security
from .config import get_settings
from .db import get_db
from .deps import get_current_user
from .rate_limit import (
    enforce,
    login_email_limiter,
    login_ip_limiter,
    register_ip_limiter,
)
from .security_log import client_ip, log_event

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _email_domain_allowed(email: str) -> bool:
    """True when no allowlist is configured or the domain is on it."""
    allowed = get_settings().allowed_email_domain_set
    if not allowed:
        return True
    domain = email.rsplit("@", 1)[-1].lower()
    return domain in allowed


def _domain_rejection() -> HTTPException:
    domains = sorted(get_settings().allowed_email_domain_set)
    allowed = ", ".join(f"@{domain}" for domain in domains)
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            "This workspace only accepts company email addresses "
            f"({allowed}). Ask your administrator for access."
        ),
    )


@router.get("/config", response_model=schemas.AuthConfig)
def auth_config():
    """Public policy: lets the login/register pages hint the company domain."""
    domains = sorted(get_settings().allowed_email_domain_set)
    return schemas.AuthConfig(
        email_domain_restriction=bool(domains),
        allowed_domains=domains,
    )


@router.post(
    "/register",
    response_model=schemas.UserRead,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: schemas.UserCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    enforce(
        register_ip_limiter,
        client_ip(request),
        scope="register_ip",
        request=request,
    )
    email = payload.email.lower()
    if not _email_domain_allowed(email):
        log_event(
            "auth.register_domain_blocked",
            request,
            level=logging.WARNING,
            email=email,
        )
        raise _domain_rejection()
    existing = db.scalar(select(models.User).where(models.User.email == email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
        )

    user = models.User(
        email=email, hashed_password=security.hash_password(payload.password)
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=schemas.Token)
def login(
    payload: schemas.UserCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    email = payload.email.lower()
    # One host cannot spray many accounts, and one account cannot be sprayed
    # from many hosts. Both windows are fixed and in-process.
    enforce(login_ip_limiter, client_ip(request), scope="login_ip", request=request)
    enforce(login_email_limiter, email, scope="login_email", request=request)

    if not _email_domain_allowed(email):
        log_event("auth.login_domain_blocked", request, level=logging.WARNING, email=email)
        raise _domain_rejection()

    user = db.scalar(select(models.User).where(models.User.email == email))
    if not user or not security.verify_password(payload.password, user.hashed_password):
        log_event("auth.login_failed", request, level=logging.WARNING, email=email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )
    return schemas.Token(access_token=security.create_access_token(user.id))


@router.get("/me", response_model=schemas.UserRead)
def me(current_user: models.User = Depends(get_current_user)):
    return current_user
