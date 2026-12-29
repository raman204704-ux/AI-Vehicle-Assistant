import logging
import secrets
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import enforce_cookie_csrf, get_current_user
from app.core.rate_limit import rate_limit
from app.core.security import (
    REFRESH_COOKIE_NAME,
    clear_auth_cookies,
    create_access_token,
    hash_password,
    set_auth_cookies,
    verify_password,
)
from app.database.connection import get_db
from app.models.auth_tokens import PasswordResetToken, RefreshToken
from app.models.diagnostic_session import DiagnosticSession
from app.models.document import Document
from app.models.maintenance_reminder import MaintenanceReminder
from app.models.notification import Notification
from app.models.service_record import ServiceRecord
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.auth import (
    AccountDeleteRequest,
    ForgotPasswordRequest,
    GoogleLoginRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserProfileUpdate,
    UserRegister,
    UserResponse,
)
from app.services.alert_service import send_email_alert
from app.services.auth_service import (
    authenticate_user,
    consume_password_reset_token,
    create_password_reset_token,
    issue_refresh_token,
    register_user,
    revoke_refresh_token,
    rotate_refresh_token,
)
from app.services.document_service import delete_document_file

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_register", limit=5, window_seconds=60))],
)
def register(user_data: UserRegister, db: Session = Depends(get_db)) -> User:
    user = register_user(db, str(user_data.email), user_data.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )
    return user


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit("auth_login", limit=5, window_seconds=60))],
)
def login(
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    user = authenticate_user(db, form_data.username, form_data.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = issue_refresh_token(db, user.id)
    set_auth_cookies(response, access_token, refresh_token)

    return TokenResponse(
        access_token=access_token,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/google",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit("auth_google", limit=10, window_seconds=60))],
)
def google_login(
    payload: GoogleLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    client_id = (settings.google_client_id or "").strip()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is not configured on the server",
        )

    try:
        google_resp = httpx.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": payload.credential},
            timeout=10.0,
        )
    except httpx.HTTPError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not verify Google token",
        ) from None

    if google_resp.status_code != status.HTTP_200_OK:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google credential",
        )

    token_info = google_resp.json()
    aud = token_info.get("aud")
    iss = token_info.get("iss")
    email = (token_info.get("email") or "").strip().lower()
    email_verified = token_info.get("email_verified") in (True, "true", "True")

    if (
        aud != client_id
        or iss not in ("accounts.google.com", "https://accounts.google.com")
        or not email
        or not email_verified
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account verification failed",
        )

    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(
            email=email,
            hashed_password=hash_password(secrets.token_urlsafe(32)),
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    elif not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = issue_refresh_token(db, user.id)
    set_auth_cookies(response, access_token, refresh_token)

    return TokenResponse(
        access_token=access_token,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit("auth_refresh", limit=20, window_seconds=60))],
)
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    enforce_cookie_csrf(request)
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_token:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing",
        )

    rotated = rotate_refresh_token(db, raw_token)
    if rotated is None:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        )

    user, new_refresh_token = rotated
    new_access_token = create_access_token(data={"sub": str(user.id)})
    set_auth_cookies(response, new_access_token, new_refresh_token)
    return TokenResponse(
        access_token=new_access_token,
        user=UserResponse.model_validate(user),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Response:
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_token:
        revoke_refresh_token(db, raw_token)
    clear_auth_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post(
    "/forgot-password",
    dependencies=[Depends(rate_limit("auth_forgot", limit=5, window_seconds=60))],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    normalized_email = str(payload.email).strip().casefold()
    user = (
        db.query(User)
        .filter(User.email == normalized_email, User.is_active.is_(True))
        .first()
    )
    if user is not None:
        raw_token = create_password_reset_token(db, user)
        base_url = settings.frontend_url.rstrip("/")
        reset_link = f"{base_url}/reset-password?token={quote(raw_token, safe='')}"
        sent = send_email_alert(
            user.email,
            "Reset your Motorly password",
            (
                "We received a request to reset your Motorly password.\n\n"
                f"Reset link (valid for {settings.password_reset_expire_minutes} minutes):\n"
                f"{reset_link}\n\n"
                "If you did not request this, you can safely ignore this email."
            ),
        )
        if not sent:
            logger.warning("Password reset email could not be delivered for user %s", user.id)
    return {
        "message": "If an account with that email exists, a password reset link has been sent."
    }


@router.post(
    "/reset-password",
    dependencies=[Depends(rate_limit("auth_reset", limit=5, window_seconds=60))],
)
def reset_password(
    payload: ResetPasswordRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    ok = consume_password_reset_token(db, payload.token, payload.new_password)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset link is invalid or has expired",
        )
    clear_auth_cookies(response)
    return {"message": "Password updated. You can now sign in."}


@router.get("/me", response_model=UserResponse)
def get_profile(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.patch("/me", response_model=UserResponse)
def update_profile(
    payload: UserProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> User:
    if "phone_number" in payload.model_fields_set:
        cleaned_phone = (
            payload.phone_number.strip()
            if payload.phone_number and payload.phone_number.strip()
            else None
        )
        current_user.phone_number = cleaned_phone
    if (
        "email_alerts_enabled" in payload.model_fields_set
        and payload.email_alerts_enabled is not None
    ):
        current_user.email_alerts_enabled = payload.email_alerts_enabled
    db.commit()
    db.refresh(current_user)
    return current_user


def _cleanup_deleted_account_files(file_paths: list[str]) -> None:
    for path in file_paths:
        try:
            delete_document_file(path)
        except (OSError, ValueError):
            logger.exception("Failed to remove stored file during account deletion")


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_account(
    payload: AccountDeleteRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    if str(payload.confirm_email).strip().casefold() != current_user.email.strip().casefold():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email confirmation does not match your account",
        )
    if payload.password:
        if not verify_password(payload.password, current_user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect password",
            )

    file_rows = (
        db.query(Document.file_path, Document.file_type)
        .join(Vehicle, Document.vehicle_id == Vehicle.id)
        .filter(Vehicle.user_id == current_user.id)
        .all()
    )
    file_paths = [
        file_path
        for file_path, file_type in file_rows
        if file_path and file_type != "application/x-metadata"
    ]

    # Detach service_records -> documents first to avoid FK issues on PostgreSQL
    vehicle_ids = [
        row[0]
        for row in db.query(Vehicle.id).filter(Vehicle.user_id == current_user.id).all()
    ]
    if vehicle_ids:
        (
            db.query(ServiceRecord)
            .filter(
                ServiceRecord.vehicle_id.in_(vehicle_ids),
                ServiceRecord.source_document_id.isnot(None),
            )
            .update({"source_document_id": None}, synchronize_session=False)
        )

    db.query(Notification).filter(Notification.user_id == current_user.id).delete(
        synchronize_session=False
    )
    db.query(MaintenanceReminder).filter(
        MaintenanceReminder.user_id == current_user.id
    ).delete(synchronize_session=False)
    for session in (
        db.query(DiagnosticSession)
        .filter(DiagnosticSession.user_id == current_user.id)
        .all()
    ):
        db.delete(session)
    db.query(RefreshToken).filter(RefreshToken.user_id == current_user.id).delete(
        synchronize_session=False
    )
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == current_user.id
    ).delete(synchronize_session=False)

    db.delete(current_user)
    db.commit()

    if file_paths:
        background_tasks.add_task(_cleanup_deleted_account_files, file_paths)

    clear_auth_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
