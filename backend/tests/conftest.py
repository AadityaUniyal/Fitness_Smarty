"""Test setup: a fresh SQLite file per run, and no INDB table (CI never downloads third-party data).

Settings and the DB engine are created at import time, so the environment is set before any
app module is imported.
"""

import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="smarty-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp / 'test.db'}"
os.environ["FOODS_PATH"] = str(_tmp / "no-indb.json")
os.environ["JWT_SECRET"] = "test-secret-that-is-long-enough-for-hs256"
os.environ["ENVIRONMENT"] = "test"
os.environ["RATE_LIMIT_ENABLED"] = "false"  # every test registers a user; test_ratelimit.py turns it on
os.environ["GROQ_API_KEY"] = ""  # never call the real AI service from tests, even with a key in backend/.env
os.environ["GROQ"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["GEMINI"] = ""
os.environ["SMTP_HOST"] = ""  # never send real email from tests

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _register(client, email: str) -> dict[str, str]:
    r = client.post("/api/auth/register", json={"email": email, "password": "correct horse", "name": "Asha"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client, request):
    return _register(client, f"{request.node.name[:40]}@example.com")


@pytest.fixture
def onboarded(client, auth):
    r = client.put(
        "/api/me/profile",
        headers=auth,
        json={
            "name": "Asha",
            "sex": "female",
            "birth_year": 1998,
            "height_cm": 160,
            "weight_kg": 62,
            "activity": "light",
            "goal_kind": "lose",
            "goal_rate_kg_per_week": 0.4,
        },
    )
    assert r.status_code == 200, r.text
    return auth
