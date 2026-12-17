"""Request ids, logged server errors, crash reports from the app, and where email links point."""

import logging

import pytest

from app.config import Settings
from app.main import app


def _boom():
    raise RuntimeError("kaboom")


app.add_api_route("/api/test-only-boom", _boom, methods=["GET"])


@pytest.fixture
def smarty_log(caplog):
    """The app's logger doesn't propagate to the root logger (where caplog listens), so listen on it directly."""
    logger = logging.getLogger("smarty")
    logger.addHandler(caplog.handler)
    caplog.handler.setLevel(logging.WARNING)
    yield caplog
    logger.removeHandler(caplog.handler)


def test_every_response_has_a_request_id(client):
    r = client.get("/health")
    assert len(r.headers["X-Request-ID"]) == 12


def test_unhandled_error_is_logged_and_quotes_the_reference(client, smarty_log):
    from fastapi.testclient import TestClient

    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/api/test-only-boom", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 500
    rid = r.headers["X-Request-ID"]
    assert r.json() == {"detail": f"Something went wrong on our side. Reference: {rid}"}
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"  # the app can read the message
    assert any(rid in rec.getMessage() and rec.exc_info for rec in smarty_log.records)


def test_client_error_reports_are_logged_not_stored(client, smarty_log):
    body = {"kind": "render", "message": "Cannot read x", "stack": "at Plan.tsx:10", "path": "/plan", "release": "abc"}
    assert client.post("/api/client-errors", json=body).status_code == 204
    assert any("client error" in rec.getMessage() and "Cannot read x" in rec.getMessage() for rec in smarty_log.records)


def test_client_error_reports_refuse_query_strings_and_fragments(client):
    for path in ("/reset-password#token=secret", "/plan?x=1"):
        body = {"kind": "error", "message": "m", "path": path}
        assert client.post("/api/client-errors", json=body).status_code == 422


def test_email_links_use_the_deployed_site_unless_app_url_is_set():
    s = Settings(cors_origins="http://localhost:5173,https://smartyfit.vercel.app")
    assert s.public_app_url == "https://smartyfit.vercel.app"
    assert Settings(cors_origins="http://localhost:5173").public_app_url == "http://localhost:5173"
    assert Settings(app_url="https://example.org", cors_origins="https://x.app").public_app_url == "https://example.org"
