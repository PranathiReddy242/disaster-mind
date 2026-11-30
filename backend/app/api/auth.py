from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, set_rls_context
from app.core.deps import get_current_user, require_roles
from app.core.rate_limit import rate_limit
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_secure_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.user import AuthSession, PasswordResetToken, Profile
from app.schemas.auth import (
    AuthTokenResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RefreshTokenRequest,
    UserLoginRequest,
    UserProfileResponse,
    UserRegisterRequest,
    UserRoleUpdateRequest,
)
from app.services.audit import record_audit_log

router = APIRouter(prefix="/auth", tags=["Authentication"])


class ProfileSelfUpdate(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    preferred_language: str | None = None


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(15, 60))],
)
def register_citizen(
    payload: UserRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    set_rls_context(db, None, "system_auth")
    email = payload.email.lower().strip()
    if db.query(Profile).filter(Profile.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    # Never trust role from client on public registration — always create 'citizen'
    user = Profile(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip() if payload.phone else None,
        role="citizen",
        preferred_language=payload.preferred_language,
        is_demo=False,
        is_active=True,
    )
    db.add(user)
    db.flush()

    access = create_access_token(str(user.id), user.role, user.email, user.is_demo)
    refresh, exp = create_refresh_token(str(user.id))
    session = AuthSession(
        user_id=user.id,
        refresh_token_hash=hash_token(refresh),
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
        expires_at=exp,
    )
    db.add(session)
    record_audit_log(
        db,
        actor=user,
        action="user_registered",
        entity_type="profile",
        entity_id=str(user.id),
        new_state={"email": user.email, "role": user.role},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    set_rls_context(db, str(user.id), user.role)
    db.refresh(user)

    return AuthTokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserProfileResponse.model_validate(user),
    )


@router.post("/login", response_model=AuthTokenResponse, dependencies=[Depends(rate_limit(20, 60))])
def login(payload: UserLoginRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    set_rls_context(db, None, "system_auth")
    email = payload.email.lower().strip()
    user = db.query(Profile).filter(Profile.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated. Contact administrator.")

    access = create_access_token(str(user.id), user.role, user.email, user.is_demo)
    refresh, exp = create_refresh_token(str(user.id))
    session = AuthSession(
        user_id=user.id,
        refresh_token_hash=hash_token(refresh),
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
        expires_at=exp,
    )
    db.add(session)
    record_audit_log(
        db,
        actor=user,
        action="user_login",
        entity_type="auth_session",
        entity_id=str(session.id),
        new_state={"email": user.email, "is_demo": user.is_demo},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    return AuthTokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserProfileResponse.model_validate(user),
    )


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_session(payload: RefreshTokenRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    set_rls_context(db, None, "system_auth")
    try:
        decoded = decode_token(payload.refresh_token)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token.")
    if decoded.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid token type.")

    token_h = hash_token(payload.refresh_token)
    session = db.query(AuthSession).filter(AuthSession.refresh_token_hash == token_h).first()
    now = datetime.now(timezone.utc)
    if not session or session.revoked_at is not None or session.expires_at < now:
        raise HTTPException(status_code=401, detail="Session expired or revoked.")

    user = db.query(Profile).filter(Profile.id == session.user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User unavailable.")

    # Rotate refresh token
    session.revoked_at = now
    new_access = create_access_token(str(user.id), user.role, user.email, user.is_demo)
    new_refresh, new_exp = create_refresh_token(str(user.id))
    db.add(
        AuthSession(
            user_id=user.id,
            refresh_token_hash=hash_token(new_refresh),
            user_agent=request.headers.get("user-agent"),
            ip_address=request.client.host if request.client else None,
            expires_at=new_exp,
        )
    )
    db.commit()

    return AuthTokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserProfileResponse.model_validate(user),
    )


@router.post("/logout")
def logout(
    payload: RefreshTokenRequest,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    set_rls_context(db, str(current_user.id), "system_auth")
    session = (
        db.query(AuthSession)
        .filter(
            AuthSession.refresh_token_hash == hash_token(payload.refresh_token),
            AuthSession.user_id == current_user.id,
        )
        .first()
    )
    if session and session.revoked_at is None:
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return {"status": "logged_out"}


@router.post("/password-reset/request", dependencies=[Depends(rate_limit(10, 60))])
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    set_rls_context(db, None, "system_auth")
    user = db.query(Profile).filter(Profile.email == payload.email.lower().strip()).first()
    reset_token_preview = None

    if user and user.is_active:
        raw_token = generate_secure_token(32)
        exp = datetime.now(timezone.utc) + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=exp,
            )
        )
        record_audit_log(
            db,
            actor=user,
            action="password_reset_requested",
            entity_type="profile",
            entity_id=str(user.id),
        )
        db.commit()
        if settings.APP_ENV == "development":
            reset_token_preview = raw_token

    response = {
        "message": "If an active account exists for this email, a password recovery token has been issued.",
    }
    if reset_token_preview:
        response["dev_reset_token"] = reset_token_preview
    return response


@router.post("/password-reset/confirm", dependencies=[Depends(rate_limit(10, 60))])
def confirm_password_reset(payload: PasswordResetConfirmRequest, db: Session = Depends(get_db)):
    set_rls_context(db, None, "system_auth")
    now = datetime.now(timezone.utc)
    rec = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == hash_token(payload.token))
        .first()
    )
    if not rec or rec.used_at is not None or rec.expires_at < now:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset token.")

    user = db.query(Profile).filter(Profile.id == rec.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    user.password_hash = hash_password(payload.new_password)
    rec.used_at = now
    # Revoke active sessions on password change
    db.query(AuthSession).filter(
        AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)
    ).update({"revoked_at": now})
    record_audit_log(
        db,
        actor=user,
        action="password_reset_completed",
        entity_type="profile",
        entity_id=str(user.id),
    )
    db.commit()
    return {"message": "Password updated successfully. Please log in with your new password."}


@router.get("/me", response_model=UserProfileResponse)
def get_me(current_user: Profile = Depends(get_current_user)):
    return UserProfileResponse.model_validate(current_user)


@router.patch("/me", response_model=UserProfileResponse)
def update_me(
    payload: ProfileSelfUpdate,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name:
        current_user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        current_user.phone = payload.phone.strip() or None
    if payload.preferred_language in ("en", "te"):
        current_user.preferred_language = payload.preferred_language
    db.commit()
    set_rls_context(db, str(current_user.id), current_user.role)
    db.refresh(current_user)
    return UserProfileResponse.model_validate(current_user)


@router.get("/users", response_model=list[UserProfileResponse])
def list_users(
    role: str | None = None,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    q = db.query(Profile)
    if role:
        q = q.filter(Profile.role == role)
    return [UserProfileResponse.model_validate(u) for u in q.order_by(Profile.created_at.desc()).all()]


@router.patch("/users/{user_id}/role", response_model=UserProfileResponse)
def update_user_role(
    user_id: UUID,
    payload: UserRoleUpdateRequest,
    request: Request,
    current_user: Profile = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    target = db.query(Profile).filter(Profile.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    prev = {"role": target.role, "assigned_zone": target.assigned_zone, "is_active": target.is_active}
    target.role = payload.role
    if payload.assigned_zone is not None:
        target.assigned_zone = payload.assigned_zone
    if payload.is_active is not None:
        target.is_active = payload.is_active

    record_audit_log(
        db,
        actor=current_user,
        action="user_role_updated",
        entity_type="profile",
        entity_id=str(target.id),
        previous_state=prev,
        new_state={"role": target.role, "assigned_zone": target.assigned_zone, "is_active": target.is_active},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    set_rls_context(db, str(current_user.id), current_user.role)
    db.refresh(target)
    return UserProfileResponse.model_validate(target)
