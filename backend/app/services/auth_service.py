from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    verify_password,
)
from app.models.auth_tokens import PasswordResetToken, RefreshToken
from app.models.user import User


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def register_user(db: Session, email: str, password: str) -> User | None:
    normalized_email = email.strip().casefold()
    existing_user = db.query(User).filter(User.email == normalized_email).first()
    if existing_user:
        return None

    new_user = User(
        email=normalized_email,
        hashed_password=hash_password(password),
    )
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.query(User).filter(User.email == normalized_email).first():
            return None
        raise

    db.refresh(new_user)
    return new_user


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    normalized_email = email.strip().casefold()
    user = db.query(User).filter(User.email == normalized_email).first()
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def issue_refresh_token(db: Session, user_id: int) -> str:
    raw_token = generate_opaque_token()
    record = RefreshToken(
        user_id=user_id,
        token_hash=hash_opaque_token(raw_token),
        expires_at=datetime.now(timezone.utc)
        + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(record)
    db.commit()
    return raw_token


def rotate_refresh_token(
    db: Session,
    raw_token: str,
) -> tuple[User, str] | None:
    token_hash = hash_opaque_token(raw_token)
    existing = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == token_hash)
        .first()
    )
    if existing is None:
        return None

    now = datetime.now(timezone.utc)
    if existing.revoked_at is not None:
        # Possible token reuse: revoke all active sessions for this user.
        revoke_all_user_refresh_tokens(db, existing.user_id)
        return None

    expires_at = _as_utc(existing.expires_at)
    if expires_at is None or expires_at <= now:
        existing.revoked_at = now
        db.commit()
        return None

    user = db.query(User).filter(User.id == existing.user_id).first()
    if user is None or not user.is_active:
        existing.revoked_at = now
        db.commit()
        return None

    existing.revoked_at = now
    new_raw_token = generate_opaque_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_opaque_token(new_raw_token),
            expires_at=now + timedelta(days=settings.refresh_token_expire_days),
        )
    )
    db.commit()
    return user, new_raw_token


def revoke_refresh_token(db: Session, raw_token: str) -> None:
    token_hash = hash_opaque_token(raw_token)
    existing = (
        db.query(RefreshToken)
        .filter(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked_at.is_(None),
        )
        .first()
    )
    if existing is not None:
        existing.revoked_at = datetime.now(timezone.utc)
        db.commit()


def revoke_all_user_refresh_tokens(db: Session, user_id: int) -> None:
    now = datetime.now(timezone.utc)
    (
        db.query(RefreshToken)
        .filter(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
        .update({"revoked_at": now}, synchronize_session=False)
    )
    db.commit()


def create_password_reset_token(db: Session, user: User) -> str:
    now = datetime.now(timezone.utc)
    # Invalidate older unused reset tokens for this user
    (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .update({"used_at": now}, synchronize_session=False)
    )
    raw_token = generate_opaque_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_opaque_token(raw_token),
            expires_at=now + timedelta(minutes=settings.password_reset_expire_minutes),
        )
    )
    db.commit()
    return raw_token


def consume_password_reset_token(
    db: Session,
    raw_token: str,
    new_password: str,
) -> bool:
    token_hash = hash_opaque_token(raw_token)
    record = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None),
        )
        .first()
    )
    if record is None:
        return False

    now = datetime.now(timezone.utc)
    expires_at = _as_utc(record.expires_at)
    if expires_at is None or expires_at <= now:
        record.used_at = now
        db.commit()
        return False

    user = db.query(User).filter(User.id == record.user_id).first()
    if user is None or not user.is_active:
        record.used_at = now
        db.commit()
        return False

    user.hashed_password = hash_password(new_password)
    record.used_at = now
    (
        db.query(RefreshToken)
        .filter(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
        )
        .update({"revoked_at": now}, synchronize_session=False)
    )
    db.commit()
    return True
