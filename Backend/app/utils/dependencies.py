"""FastAPI dependencies: the current user and admin."""
from datetime import timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import TokenData, decode_access_token
from app.database.session import get_db
from app.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/auth/token")


def resolve_user(db: Session, data: Optional[TokenData]) -> Optional[User]:
    """The active user a token belongs to; None when the token is no longer acceptable."""
    if data is None:
        return None
    user = db.query(User).filter(User.email == data.email).first()
    if user is None or not user.is_active or (data.user_id is not None and data.user_id != user.id):
        return None
    if user.tokens_valid_after and data.issued < user.tokens_valid_after.replace(tzinfo=timezone.utc).timestamp():
        return None         # issued before the last password change
    return user


def get_current_user(db: Session = Depends(get_db), token: str = Depends(oauth2_scheme)) -> User:
    user = resolve_user(db, decode_access_token(token))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Could not validate credentials", headers={"WWW-Authenticate": "Bearer"})
    return user


def get_current_admin_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not enough permissions")
    return user
