from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session

from app.core.exceptions import GrobsAIException
from app.database.session import get_db
from app.models import User, UserSubscription
from app.modules.auth import service
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _password(v: str) -> str:
    if len(v.encode()) > 72:
        raise ValueError("Password must be at most 72 characters")
    if not v.strip():
        raise ValueError("Password cannot be blank")
    return v


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str | None = Field(None, max_length=200)
    _check = field_validator("password")(_password)


class RefreshBody(BaseModel):
    refresh_token: str


class EmailBody(BaseModel):
    email: EmailStr


class TokenBody(BaseModel):
    token: str


class ResetBody(TokenBody):
    new_password: str = Field(min_length=8)
    _check = field_validator("new_password")(_password)


class ChangeBody(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8)
    _check = field_validator("new_password")(_password)


class DeleteBody(BaseModel):
    password: str


def _pair(p) -> dict:
    return {"access_token": p.access_token, "refresh_token": p.refresh_token, "token_type": "bearer"}


@router.post("/register", status_code=201)
def register(body: Register, db: Session = Depends(get_db)):
    return _pair(service.tokens_for(service.register(db, body.email, body.password, body.full_name)))


@router.post("/token")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    try:
        return _pair(service.tokens_for(service.authenticate(db, form.username, form.password)))
    except GrobsAIException as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, exc.message, headers={"WWW-Authenticate": "Bearer"})


@router.post("/refresh")
def refresh(body: RefreshBody, db: Session = Depends(get_db)):
    try:
        return _pair(service.refresh(db, body.refresh_token))
    except GrobsAIException:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired refresh token", headers={"WWW-Authenticate": "Bearer"})


@router.post("/logout")
def logout(body: RefreshBody):
    return {"message": "Logged out successfully" if service.logout(body.refresh_token) else "Token already revoked"}


@router.post("/password-reset")
def request_reset(body: EmailBody, db: Session = Depends(get_db)):
    service.request_reset(db, body.email)
    return {"message": "If the email exists, a password reset link has been sent"}


@router.post("/password-reset/confirm")
def confirm_reset(body: ResetBody, db: Session = Depends(get_db)):
    try:
        service.reset_password(db, body.token, body.new_password)
    except GrobsAIException as exc:
        raise HTTPException(400, exc.message)
    return {"message": "Password reset successfully"}


@router.post("/verify-email")
def verify_email(body: TokenBody, db: Session = Depends(get_db)):
    try:
        service.verify_email(db, body.token)
    except GrobsAIException as exc:
        raise HTTPException(400, exc.message)
    return {"message": "Email confirmed"}


@router.post("/verify-email/resend")
def resend(user: User = Depends(get_current_user)):
    from app.workers.email import configured
    if not configured():
        raise HTTPException(503, "Email is not set up on this server.")
    service.send_verification(user)
    return {"message": "We sent you a new link"}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "title": user.title, "avatar_url": user.avatar_url, "is_active": user.is_active,
            "is_admin": user.is_admin, "email_verified": bool(user.email_verified_at), "created_at": user.created_at}


@router.put("/password")
def change_password(body: ChangeBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return {"message": "Password changed successfully", **_pair(service.change_password(db, user, body.old_password, body.new_password))}
    except GrobsAIException as exc:
        raise HTTPException(400, exc.message)


@router.post("/delete-account")
def delete_account(body: DeleteBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if db.query(UserSubscription.id).filter(UserSubscription.user_id == user.id, UserSubscription.status.in_(("active", "past_due")),
                                            UserSubscription.cancel_at_period_end.is_(False)).first():
        raise HTTPException(409, "Cancel your subscription first (Billing), so you are not charged again.")
    try:
        service.delete_account(db, user, body.password)
    except GrobsAIException as exc:
        raise HTTPException(400, exc.message)
    return {"message": "Account deleted"}
