"""
Security Module - Enhanced Version

Security utilities for authentication and authorization.
Includes JWT with refresh token rotation support.

This is the core security module - import from here, not from utils.
"""
import os
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List
import bcrypt
import jwt
from jwt import PyJWTError
from pydantic import BaseModel
from dataclasses import dataclass

from app.core.config import settings
from app.core.exceptions import (
    InvalidCredentialsError,
    TokenExpiredError,
    InvalidTokenError,
    RefreshTokenError
)

# Password hashing
# bcrypt reads at most 72 bytes; longer passwords are refused by the schemas, and truncated here as before.


# ==================== Password Functions ====================

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    try:
        return bcrypt.checkpw(plain_password.encode()[:72], hashed_password.encode())
    except ValueError:
        return False


def get_password_hash(password: str) -> str:
    """Generate password hash."""
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


def generate_strong_password(length: int = 16) -> str:
    """
    Generate a cryptographically strong random password.
    Guarantees at least one lowercase, one uppercase, one digit, and one special character.

    Args:
        length: Password length (minimum 8 recommended)

    Returns:
        Random password string
    """
    if length < 4:
        length = 4

    lowercase = "abcdefghijklmnopqrstuvwxyz"
    uppercase = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    digits = "0123456789"
    special = "!@#$%^&*"

    # Ensure at least one of each
    password = [
        secrets.choice(lowercase),
        secrets.choice(uppercase),
        secrets.choice(digits),
        secrets.choice(special)
    ]

    # Fill the rest
    alphabet = lowercase + uppercase + digits + special
    password += [secrets.choice(alphabet) for _ in range(length - 4)]

    # Shuffle the result
    secrets.SystemRandom().shuffle(password)

    return ''.join(password)


# ==================== JWT Configuration ====================

# Get keys from settings, with fallbacks for development
SECRET_KEY = settings.SECRET_KEY
if not SECRET_KEY:
    if settings.ENVIRONMENT == "production":
        raise ValueError("SECRET_KEY environment variable must be set in production")
    SECRET_KEY = "dev-secret-key-change-in-production-use-environment-variable"

REFRESH_SECRET_KEY = settings.REFRESH_SECRET_KEY
if not REFRESH_SECRET_KEY:
    REFRESH_SECRET_KEY = SECRET_KEY

ALGORITHM = settings.ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES
REFRESH_TOKEN_EXPIRE_DAYS = settings.REFRESH_TOKEN_EXPIRE_DAYS


# ==================== Token Data Models ====================

class TokenData(BaseModel):
    """Token payload data structure."""
    email: str | None = None
    token_type: str = "access"
    user_id: int | None = None
    issued: float = 0


class TokenPair(BaseModel):
    """Access and refresh token pair."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = ACCESS_TOKEN_EXPIRE_MINUTES * 60


class TokenPayload(BaseModel):
    """JWT token payload."""
    sub: str  # Subject (email)
    exp: int  # Expiration
    token_type: str  # access or refresh
    user_id: Optional[int] = None


# ==================== Token Store ====================
#
# Refresh tokens (for rotation/revocation) and revoked access tokens must be shared by
# every API worker and survive restarts, so production uses Redis (REDIS_URL).
# Without REDIS_URL (local development / tests) a per-process in-memory store is used.

import logging
import time

_store_logger = logging.getLogger(__name__)


class _MemoryTokenStore:
    """Per-process store with TTLs. Development/testing only."""

    def __init__(self):
        self._data: Dict[str, float] = {}

    def add(self, key: str, ttl_seconds: int) -> None:
        self._data[key] = time.time() + max(int(ttl_seconds), 1)

    def exists(self, key: str) -> bool:
        expires_at = self._data.get(key)
        if expires_at is None:
            return False
        if expires_at < time.time():
            self._data.pop(key, None)
            return False
        return True

    def delete(self, key: str) -> bool:
        return self._data.pop(key, None) is not None

    def cleanup(self) -> None:
        now = time.time()
        for key in [k for k, exp in self._data.items() if exp < now]:
            self._data.pop(key, None)


class _RedisTokenStore:
    """Redis-backed store; keys expire automatically with the token."""

    def __init__(self, url: str):
        import redis
        self._redis = redis.Redis.from_url(url, socket_timeout=3, socket_connect_timeout=3)

    def add(self, key: str, ttl_seconds: int) -> None:
        self._redis.set(key, b"1", ex=max(int(ttl_seconds), 1))

    def exists(self, key: str) -> bool:
        return bool(self._redis.exists(key))

    def delete(self, key: str) -> bool:
        return bool(self._redis.delete(key))

    def cleanup(self) -> None:
        pass  # Redis expires keys itself


def _create_token_store():
    if settings.REDIS_URL:
        _store_logger.info("Using Redis token store")
        return _RedisTokenStore(settings.REDIS_URL)
    if settings.is_production:
        raise RuntimeError("REDIS_URL must be set in production for token storage")
    return _MemoryTokenStore()


_token_store = _create_token_store()

_REFRESH_PREFIX = "grobs:auth:refresh:"
_BLOCKLIST_PREFIX = "grobs:auth:revoked:"


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _seconds_until(exp: Optional[int]) -> int:
    if not exp:
        return ACCESS_TOKEN_EXPIRE_MINUTES * 60
    return max(int(exp - datetime.now(timezone.utc).timestamp()), 1)


def _password_fingerprint(hashed_password: str) -> str:
    """Short digest of the current password hash; changes whenever the password changes."""
    return hashlib.sha256(hashed_password.encode()).hexdigest()[:16]


# ==================== Access Token Functions ====================

def create_access_token(
    data: dict,
    expires_delta: Optional[timedelta] = None
) -> str:
    """
    Create a JWT access token.

    Args:
        data: Data to encode in the token (typically {"sub": email})
        expires_delta: Optional custom expiration time

    Returns:
        Encoded JWT token string
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({
        "exp": expire,
        "token_type": "access",
        "issued": datetime.now(timezone.utc).timestamp(),
        "jti": secrets.token_hex(16)  # Add unique ID for token uniqueness
    })
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def decode_access_token(token: str) -> Optional[TokenData]:
    """
    Decode an access token.

    Args:
        token: JWT token string

    Returns:
        TokenData if valid, None otherwise
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        token_type = payload.get("token_type")

        # Require an explicit access type so password-reset / verification tokens
        # (signed with the same key) can never be used as bearer tokens.
        if email is None or token_type != "access":
            return None

        if _token_store.exists(_BLOCKLIST_PREFIX + _token_hash(token)):
            return None

        return TokenData(email=email, token_type=token_type, user_id=payload.get("user_id"), issued=payload.get("issued") or 0)

    except PyJWTError:
        return None


# ==================== Refresh Token Functions ====================

def create_refresh_token(data: dict) -> str:
    """
    Create a JWT refresh token with rotation support.

    Args:
        data: Data to encode (must include "sub" with user email)

    Returns:
        Encoded refresh token string
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({
        "exp": expire,
        "token_type": "refresh",
        "issued": datetime.now(timezone.utc).timestamp(),
        "jti": secrets.token_hex(16)  # Add unique ID for token uniqueness
    })
    encoded_jwt = jwt.encode(to_encode, REFRESH_SECRET_KEY, algorithm=ALGORITHM)

    # Track issued refresh tokens so they can be rotated / revoked
    _token_store.add(_REFRESH_PREFIX + _token_hash(encoded_jwt), REFRESH_TOKEN_EXPIRE_DAYS * 86400)

    return encoded_jwt


def decode_refresh_token(token: str) -> Optional[TokenData]:
    """
    Decode a refresh token.

    Args:
        token: Refresh token string

    Returns:
        TokenData if valid, None otherwise
    """
    try:
        payload = jwt.decode(token, REFRESH_SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        token_type = payload.get("token_type")

        if email is None or token_type != "refresh":
            return None

        # Token must still be in the store (not rotated or revoked)
        if not _token_store.exists(_REFRESH_PREFIX + _token_hash(token)):
            return None

        return TokenData(email=email, token_type=token_type, user_id=payload.get("user_id"), issued=payload.get("issued") or 0)

    except PyJWTError:
        return None


def create_token_pair(data: dict) -> TokenPair:
    """
    Create both access and refresh tokens.

    Args:
        data: Data to encode (must include "sub" and "user_id")

    Returns:
        TokenPair with both tokens
    """
    access_token = create_access_token(data)
    refresh_token = create_refresh_token(data)

    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60
    )


# ==================== Token Rotation & Revocation ====================

def rotate_refresh_token(old_token: str, data: dict) -> Optional[TokenPair]:
    """
    Rotate refresh token - invalidate old token and issue new one.
    This provides security against token theft.

    Args:
        old_token: The current refresh token
        data: Data for the new token

    Returns:
        New TokenPair if successful, None otherwise
    """
    try:
        # Verify old token
        jwt.decode(old_token, REFRESH_SECRET_KEY, algorithms=[ALGORITHM])

        # Invalidate old token. If it was already gone, another request rotated it first
        # (or it was revoked) - refuse, so a stolen token can only be used once.
        if not _token_store.delete(_REFRESH_PREFIX + _token_hash(old_token)):
            return None

        # Create new token pair
        return create_token_pair(data)

    except PyJWTError:
        return None


def revoke_refresh_token(token: str) -> bool:
    """
    Manually revoke a refresh token.

    Args:
        token: Refresh token to revoke

    Returns:
        True if token was revoked, False otherwise
    """
    try:
        return _token_store.delete(_REFRESH_PREFIX + _token_hash(token))
    except Exception:
        return False


def revoke_access_token(token: str) -> bool:
    """
    Revoke an access token by adding it to the blocklist.

    Args:
        token: Access token to revoke

    Returns:
        True if token was revoked
    """
    try:
        try:
            exp = jwt.get_unverified_claims(token).get("exp")
        except Exception:
            exp = None
        _token_store.add(_BLOCKLIST_PREFIX + _token_hash(token), _seconds_until(exp))
        return True
    except Exception:
        return False


def is_token_revoked(token: str) -> bool:
    """
    Check if a token has been revoked.

    Args:
        token: Token to check

    Returns:
        True if revoked, False otherwise
    """
    try:
        return _token_store.exists(_BLOCKLIST_PREFIX + _token_hash(token))
    except Exception:
        return True  # Assume revoked on error for security


def cleanup_expired_tokens():
    """Clean up expired tokens from the store (no-op for Redis)."""
    _token_store.cleanup()


# ==================== Password Reset Tokens ====================

def create_password_reset_token(email: str, hashed_password: Optional[str] = None) -> str:
    """
    Create a password reset token.

    Args:
        email: User's email address
        hashed_password: The user's current password hash. When given, the token is
            bound to it and stops working once the password changes (single use).

    Returns:
        Password reset token
    """
    data = {
        "sub": email,
        "type": "password_reset",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1)  # 1 hour expiry
    }
    if hashed_password:
        data["pwd"] = _password_fingerprint(hashed_password)
    return jwt.encode(data, SECRET_KEY, algorithm=ALGORITHM)


def verify_password_reset_token(token: str, current_hashed_password: Optional[str] = None) -> Optional[str]:
    """
    Verify a password reset token.

    Args:
        token: Password reset token
        current_hashed_password: When given, the token must have been issued for this
            password hash (i.e. the password has not been changed since).

    Returns:
        Email if valid, None otherwise
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "password_reset":
            return None
        if current_hashed_password is not None:
            if payload.get("pwd") != _password_fingerprint(current_hashed_password):
                return None
        return payload.get("sub")
    except PyJWTError:
        return None


# ==================== Email Verification Tokens ====================

def create_email_verification_token(email: str) -> str:
    """
    Create an email verification token.

    Args:
        email: User's email address

    Returns:
        Email verification token
    """
    data = {
        "sub": email,
        "type": "email_verification",
        "exp": datetime.now(timezone.utc) + timedelta(days=7)
    }
    return jwt.encode(data, SECRET_KEY, algorithm=ALGORITHM)


def verify_email_verification_token(token: str) -> Optional[str]:
    """
    Verify an email verification token.

    Args:
        token: Email verification token

    Returns:
        Email if valid, None otherwise
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "email_verification":
            return None
        return payload.get("sub")
    except PyJWTError:
        return None


# ==================== Utility Functions ====================

def get_token_expiry(token_type: str = "access") -> datetime:
    """
    Get the expiration datetime for a token type.

    Args:
        token_type: Type of token ("access" or "refresh")

    Returns:
        Expiration datetime
    """
    if token_type == "refresh":
        return datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    return datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

