from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import ACCESS_COOKIE_NAME, decode_access_token
from app.database.connection import get_db
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)
_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _allowed_origins() -> set[str]:
    origins = {
        origin.strip().rstrip("/")
        for origin in settings.cors_origins.split(",")
        if origin.strip()
    }
    if settings.frontend_url:
        origins.add(settings.frontend_url.strip().rstrip("/"))
    return origins


def enforce_cookie_csrf(request: Request) -> None:
    if request.method.upper() not in _UNSAFE_METHODS:
        return
    allowed = _allowed_origins()
    origin = request.headers.get("origin", "").strip().rstrip("/")
    if origin:
        if origin not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Origin not allowed",
            )
        return
    referer = request.headers.get("referer", "").strip()
    if referer:
        parsed = urlsplit(referer)
        referer_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
        if referer_origin not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Origin not allowed",
            )


def get_current_user(
    request: Request,
    bearer_token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    using_cookie = False
    token = bearer_token
    if not token:
        cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
        if cookie_token:
            token = cookie_token
            using_cookie = True

    if not token:
        raise credentials_exception

    if using_cookie:
        enforce_cookie_csrf(request)

    try:
        payload = decode_access_token(token)
    except InvalidTokenError:
        raise credentials_exception from None

    subject = payload.get("sub")
    if not isinstance(subject, str):
        raise credentials_exception

    try:
        user_id = int(subject)
    except ValueError:
        raise credentials_exception from None

    if user_id <= 0:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise credentials_exception

    now = datetime.now(timezone.utc)
    last_active = user.last_active_at
    if last_active is not None and last_active.tzinfo is None:
        last_active = last_active.replace(tzinfo=timezone.utc)
    if last_active is None or (now - last_active) >= timedelta(seconds=60):
        user.last_active_at = now
        db.commit()

    return user


def get_admin_user(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user
