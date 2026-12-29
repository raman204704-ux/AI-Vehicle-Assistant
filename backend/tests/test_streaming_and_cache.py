import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.rate_limit import reset_in_memory_limits
from app.database.connection import Base, get_db
from app.main import app
from app.models import AIQueryCache, DiagnosticMessage, User, Vehicle
from app.services.rag.dependencies import get_rag_service
from app.services.rag.query_cache import (
    can_use_shared_cache,
    clear_memory_cache,
    get_cached_answer,
    store_cached_answer,
)


def _parse_sse(body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for raw_frame in body.split("\n\n"):
        if not raw_frame.strip():
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in raw_frame.splitlines():
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            events.append((event_name, json.loads("\n".join(data_lines))))
    return events


class _FakeRAGService:
    def __init__(self):
        self.ask_calls = 0
        self.stream_calls = 0
        self.last_vehicle_context: dict | None = None

    def ask(self, question: str, vehicle: dict):
        self.ask_calls += 1
        self.last_vehicle_context = vehicle
        return {
            "question": question,
            "answer": "Use 0W-20 synthetic oil [S1].",
            "sources": [
                {
                    "source_id": "S1",
                    "title": "Honda City 2022 Manual",
                    "url": "https://www.hondacarindia.com/manuals/city-2022",
                    "source_type": "manufacturer_documentation",
                    "retrieved_at": datetime.now(timezone.utc),
                }
            ],
            "documents_retrieved": 4,
            "documents_indexed": 2,
            "generated_at": datetime.now(timezone.utc),
        }

    def ask_stream(
        self,
        question: str,
        vehicle: dict,
        assistant_instructions: str | None = None,
        search_query: str | None = None,
    ):
        self.stream_calls += 1
        self.last_vehicle_context = vehicle
        source = {
            "source_id": "S1",
            "title": "Honda City 2022 Manual",
            "url": "https://www.hondacarindia.com/manuals/city-2022",
            "source_type": "manufacturer_documentation",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }
        yield {"event": "status", "data": {"stage": "searching", "message": "Searching..."}}
        yield {
            "event": "sources",
            "data": {
                "sources": [source],
                "documents_retrieved": 4,
                "documents_indexed": 2,
                "cached": False,
            },
        }
        yield {"event": "delta", "data": {"text": "Use 0W-20 "}}
        yield {"event": "delta", "data": {"text": "synthetic oil [S1]."}}
        yield {
            "event": "done",
            "data": {
                "question": question,
                "answer": "Use 0W-20 synthetic oil [S1].",
                "sources": [source],
                "documents_retrieved": 4,
                "documents_indexed": 2,
                "cached": False,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            },
        }


class StreamingAndQueryCacheTests(unittest.TestCase):
    def setUp(self):
        clear_memory_cache()
        reset_in_memory_limits()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.fake_rag = _FakeRAGService()

        def override_get_db():
            db = Session(self.engine)
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_rag_service] = lambda: self.fake_rag
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        clear_memory_cache()
        reset_in_memory_limits()

    def _create_user_vehicle(self, email: str, reg: str, odo: int) -> tuple[dict, int]:
        with patch.object(settings, "rate_limit_enabled", False):
            self.client.post("/auth/register", json={"email": email, "password": "StrongPassword123!"})
            tok = self.client.post("/auth/login", data={"username": email, "password": "StrongPassword123!"}).json()["access_token"]
            hdr = {"Authorization": f"Bearer {tok}"}
            vid = self.client.post(
                "/vehicles",
                headers=hdr,
                json={
                    "vehicle_name": "City",
                    "manufacturer": "Honda",
                    "model": "City",
                    "year": 2022,
                    "fuel_type": "Petrol",
                    "registration_number": reg,
                    "current_odometer": odo,
                },
            ).json()["id"]
            return hdr, vid

    def test_cache_eligibility_and_expiry(self):
        self.assertTrue(can_use_shared_cache("What engine oil does a 2022 Honda City need?"))
        self.assertFalse(can_use_shared_cache("When is my next service due?"))
        self.assertFalse(can_use_shared_cache("Check my insurance expiry date"))
        self.assertFalse(can_use_shared_cache("What oil?", assistant_instructions="mechanic"))

        with Session(self.engine) as db:
            # Fallback answers are not cached
            store_cached_answer(
                db,
                cache_key="fallback-key",
                question="Oil?",
                answer="I couldn't verify the generated citations against the retrieved sources.",
                sources=[{"source_id": "S1", "title": "T", "url": "https://example.com", "source_type": "web", "retrieved_at": "2026-01-01T00:00:00+00:00"}],
                documents_retrieved=1,
                documents_indexed=0,
            )
            self.assertIsNone(get_cached_answer(db, "fallback-key"))

            # Expired DB entries return None and are deleted
            db.add(
                AIQueryCache(
                    cache_key="expired-key",
                    question="Old?",
                    answer="Old answer [S1]",
                    sources=[{"source_id": "S1", "title": "T", "url": "https://example.com", "source_type": "web", "retrieved_at": "2026-01-01T00:00:00+00:00"}],
                    documents_retrieved=1,
                    documents_indexed=0,
                    expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
                )
            )
            db.commit()
            self.assertIsNone(get_cached_answer(db, "expired-key"))
            self.assertEqual(db.query(AIQueryCache).filter(AIQueryCache.cache_key == "expired-key").count(), 0)

    def test_assistant_stream_and_shared_cache_strips_private_data(self):
        hdr1, v1 = self._create_user_vehicle("stream1@example.com", "PB10ST1111", 25000)
        hdr2, v2 = self._create_user_vehicle("stream2@example.com", "PB10ST2222", 88000)

        with patch.object(settings, "rate_limit_enabled", False):
            # First call: stream miss
            r1 = self.client.post(
                f"/assistant/vehicles/{v1}/ask/stream",
                headers=hdr1,
                json={"question": "What engine oil viscosity does Honda City petrol need?", "market": "India"},
            )
            self.assertEqual(r1.status_code, 200)
            self.assertIn("text/event-stream", r1.headers.get("content-type", ""))
            self.assertEqual(r1.headers.get("x-accel-buffering"), "no")
            events1 = _parse_sse(r1.text)
            names1 = [name for name, _ in events1]
            self.assertIn("status", names1)
            self.assertIn("sources", names1)
            self.assertIn("delta", names1)
            self.assertEqual(names1[-1], "done")
            done1 = events1[-1][1]
            self.assertFalse(done1["cached"])
            self.assertEqual(done1["answer"], "Use 0W-20 synthetic oil [S1].")
            self.assertEqual(self.fake_rag.stream_calls, 1)
            # Private odometer/records stripped for shared cache safety
            self.assertIsNone(self.fake_rag.last_vehicle_context["current_odometer"])
            self.assertEqual(self.fake_rag.last_vehicle_context["user_records_summary"], "")

            # Second call from ANOTHER user with same vehicle model/year/fuel/market: instant cache hit!
            r2 = self.client.post(
                f"/assistant/vehicles/{v2}/ask/stream",
                headers=hdr2,
                json={"question": "What engine oil viscosity does Honda City petrol need?", "market": "India"},
            )
            self.assertEqual(r2.status_code, 200)
            events2 = _parse_sse(r2.text)
            done2 = events2[-1][1]
            self.assertTrue(done2["cached"])
            self.assertEqual(done2["answer"], "Use 0W-20 synthetic oil [S1].")
            self.assertEqual(self.fake_rag.stream_calls, 1)

            # Non-streaming endpoint also hits the same cache
            r3 = self.client.post(
                f"/assistant/vehicles/{v2}/ask",
                headers=hdr2,
                json={"question": "what engine oil viscosity does honda city petrol need", "market": "India"},
            )
            self.assertEqual(r3.status_code, 200)
            self.assertTrue(r3.json()["cached"])
            self.assertEqual(self.fake_rag.ask_calls, 0)

            # Personal question bypasses shared cache and preserves vehicle odometer/records
            r4 = self.client.post(
                f"/assistant/vehicles/{v2}/ask",
                headers=hdr2,
                json={"question": "When is my next oil change due?"},
            )
            self.assertEqual(r4.status_code, 200)
            self.assertFalse(r4.json()["cached"])
            self.assertEqual(self.fake_rag.ask_calls, 1)
            self.assertEqual(self.fake_rag.last_vehicle_context["current_odometer"], 88000)

    def test_mechanic_stream_safety_and_rag_persistence(self):
        hdr, vid = self._create_user_vehicle("mechstream@example.com", "PB10MS1111", 30000)
        with patch.object(settings, "rate_limit_enabled", False):
            # Urgent safety symptom streams immediately without RAG
            rs = self.client.post(
                f"/mechanic/vehicles/{vid}/ask/stream",
                headers=hdr,
                json={"question": "My brake failure warning light is on!"},
            )
            self.assertEqual(rs.status_code, 200)
            events_s = _parse_sse(rs.text)
            self.assertEqual(events_s[-1][0], "done")
            self.assertIn("unsafe to drive", events_s[-1][1]["answer"].lower())
            self.assertEqual(self.fake_rag.stream_calls, 0)

            # Normal symptom streams via RAG and persists assistant message
            rn = self.client.post(
                f"/mechanic/vehicles/{vid}/ask/stream",
                headers=hdr,
                json={"question": "Slight vibration at highway speeds"},
            )
            self.assertEqual(rn.status_code, 200)
            events_n = _parse_sse(rn.text)
            self.assertIn("delta", [name for name, _ in events_n])
            self.assertEqual(events_n[-1][0], "done")
            self.assertEqual(self.fake_rag.stream_calls, 1)
            with Session(self.engine) as db:
                self.assertEqual(db.query(DiagnosticMessage).count(), 4)

    def test_alembic_upgrade_head_creates_ai_query_cache(self):
        backend_dir = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "fresh_cache_mig.db"
            env = os.environ.copy()
            env.update(
                {
                    "APP_ENV": "test",
                    "DATABASE_URL": f"sqlite:///{db_path.as_posix()}",
                    "SECRET_KEY": "test-alembic-secret-key-at-least-32-chars",
                }
            )
            proc = subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                cwd=str(backend_dir),
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
