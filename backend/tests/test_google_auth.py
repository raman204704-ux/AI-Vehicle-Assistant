import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database.connection import Base, get_db
from app.main import app


class GoogleAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.SessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=self.engine
        )
        Base.metadata.create_all(bind=self.engine)

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_google_login_requires_client_id(self) -> None:
        with patch.object(settings, "google_client_id", None):
            res = self.client.post(
                "/auth/google",
                json={"credential": "dummy-google-token-value"},
            )
            self.assertEqual(res.status_code, 503)

    def test_google_login_creates_user_and_returns_token(self) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "aud": "client-123.apps.googleusercontent.com",
            "iss": "https://accounts.google.com",
            "email": "google.driver@gmail.com",
            "email_verified": "true",
        }
        with (
            patch.object(
                settings,
                "google_client_id",
                "client-123.apps.googleusercontent.com",
            ),
            patch("app.routers.auth.httpx.get", return_value=mock_response),
        ):
            res = self.client.post(
                "/auth/google",
                json={"credential": "valid-google-id-token-12345"},
            )
            self.assertEqual(res.status_code, 200)
            token = res.json()["access_token"]
            me = self.client.get(
                "/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            self.assertEqual(me.status_code, 200)
            self.assertEqual(me.json()["email"], "google.driver@gmail.com")

    def test_google_login_rejects_wrong_audience(self) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "aud": "other-client.apps.googleusercontent.com",
            "iss": "https://accounts.google.com",
            "email": "google.driver@gmail.com",
            "email_verified": "true",
        }
        with (
            patch.object(
                settings,
                "google_client_id",
                "client-123.apps.googleusercontent.com",
            ),
            patch("app.routers.auth.httpx.get", return_value=mock_response),
        ):
            res = self.client.post(
                "/auth/google",
                json={"credential": "wrong-aud-token-12345"},
            )
            self.assertEqual(res.status_code, 401)
