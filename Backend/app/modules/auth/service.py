"""Accounts: registration, login, tokens, password reset, email verification, deletion."""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AlreadyExistsError, InvalidCredentialsError, InvalidTokenError
from app.core.logging import get_logger
from app.core.security import (
    TokenPair, create_email_verification_token, create_password_reset_token, create_token_pair, decode_refresh_token, get_password_hash, revoke_refresh_token,
    rotate_refresh_token, verify_email_verification_token, verify_password, verify_password_reset_token,
)
from app.models import User
from app.utils.dependencies import resolve_user
from app.workers.email import send_email

logger = get_logger(__name__)
# Compared against when the account does not exist, so both answers take the same time
_DUMMY_HASH = get_password_hash("no such account")


def _mail(to: str, template: str, data: dict) -> None:
    """Queue an email; an unreachable queue must not fail the request that triggered it."""
    try:
        send_email.delay(to, template, data)
    except Exception as exc:
        logger.error(f"Email '{template}' could not be queued: {type(exc).__name__}")


def find(db: Session, email: str) -> Optional[User]:
    from sqlalchemy import func
    return db.query(User).filter(func.lower(User.email) == email.strip().lower()).first()


def tokens_for(user: User) -> TokenPair:
    return create_token_pair({"sub": user.email, "user_id": user.id})


def register(db: Session, email: str, password: str, full_name: Optional[str] = None) -> User:
    if find(db, email):
        raise AlreadyExistsError("User", "An account with this email already exists. Please log in instead.")
    user = User(email=email.strip().lower(), hashed_password=get_password_hash(password), full_name=(full_name or "").strip() or None, is_active=True)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AlreadyExistsError("User", "An account with this email already exists. Please log in instead.")
    _mail(user.email, "welcome", {"name": user.full_name or "", "token": create_email_verification_token(user.email)})
    logger.info(f"user {user.id} registered")
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = find(db, email)
    ok = verify_password(password, user.hashed_password if user else _DUMMY_HASH)
    if not user or not ok or not user.is_active:
        raise InvalidCredentialsError()
    return user


def refresh(db: Session, token: str) -> TokenPair:
    user = resolve_user(db, decode_refresh_token(token))
    if user is None:
        raise InvalidTokenError("Invalid or expired refresh token")
    pair = rotate_refresh_token(token, {"sub": user.email, "user_id": user.id})
    if not pair:
        raise InvalidTokenError("Invalid or expired refresh token")
    return pair


def logout(token: str) -> bool:
    return revoke_refresh_token(token)


def request_reset(db: Session, email: str) -> None:
    user = find(db, email)
    if user and user.is_active:
        _mail(user.email, "password_reset", {"name": user.full_name or "", "token": create_password_reset_token(user.email, user.hashed_password)})


def _set_password(db: Session, user: User, password: str) -> None:
    user.hashed_password = get_password_hash(password)
    user.tokens_valid_after = datetime.now(timezone.utc).replace(tzinfo=None)      # signs out every other device
    db.commit()
    _mail(user.email, "password_changed", {"name": user.full_name or ""})


def reset_password(db: Session, token: str, password: str) -> None:
    email = verify_password_reset_token(token)
    user = find(db, email) if email else None
    if user is None or not user.is_active or not verify_password_reset_token(token, user.hashed_password):
        raise InvalidTokenError("This link is invalid or has expired. Request a new one.")
    # receiving the link proves the address
    user.email_verified_at = user.email_verified_at or datetime.utcnow()
    _set_password(db, user, password)


def change_password(db: Session, user: User, old: str, new: str) -> TokenPair:
    if not verify_password(old, user.hashed_password):
        raise InvalidCredentialsError("Current password is incorrect")
    _set_password(db, user, new)
    return tokens_for(user)


def send_verification(user: User) -> None:
    if not user.email_verified_at:
        _mail(user.email, "verify", {"name": user.full_name or "", "token": create_email_verification_token(user.email)})


def verify_email(db: Session, token: str) -> None:
    email = verify_email_verification_token(token)
    user = find(db, email) if email else None
    if user is None:
        raise InvalidTokenError("This link is invalid or has expired. Request a new one.")
    user.email_verified_at = user.email_verified_at or datetime.utcnow()
    db.commit()


def delete_account(db: Session, user: User, password: str) -> None:
    """Delete the account and everything in it, including stored files. Cancels nothing at Stripe by itself."""
    if not verify_password(password, user.hashed_password):
        raise InvalidCredentialsError("Password is incorrect")
    from app.integrations.cloud_storage import cloud_storage_service as storage
    files = [r.file_path for r in user.resumes if r.file_path]
    email = user.email
    for row in [*user.interview_sessions, *user.applications, *user.saved_jobs]:
        db.delete(row)
    db.flush()
    db.delete(user)
    db.commit()
    for path in files:
        try:
            storage.delete_file(path)
        except Exception as exc:
            logger.error(f"Stored file of a deleted account could not be removed: {type(exc).__name__}")
    _mail(email, "account_deleted", {"name": ""})
