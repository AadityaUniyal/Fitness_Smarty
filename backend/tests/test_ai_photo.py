"""Gemini: meal photos, and the fallback reader for typed meals. Gemini is replaced by a fake; no network."""

import base64
import json
import urllib.error

import pytest

from app.ai import meal_reader
from app.config import get_settings

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200


def photo(data: bytes = JPEG, mime: str = "image/jpeg") -> dict:
    return {"image": base64.b64encode(data).decode(), "mime_type": mime}


@pytest.fixture
def gemini(monkeypatch):
    """Switch Gemini on and capture what would be sent to it."""
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-gemini")
    sent: list[dict] = []
    answer: object = {"items": [{"quantity": 1, "unit": "glass", "food": "milk"}]}

    def fake_post(payload, api_key, model, timeout):
        sent.append({"payload": payload, "model": model})
        if isinstance(answer, Exception):
            raise answer
        parts = [{"text": "thinking about it", "thought": True}, {"text": json.dumps(answer)}]
        return {"candidates": [{"content": {"parts": parts}}]}

    monkeypatch.setattr(meal_reader, "_post_gemini", fake_post)

    class Control:
        requests = sent

        def answer_with(self, value):
            nonlocal answer
            answer = value

    return Control()


def test_photo_is_refused_when_not_set_up(client, auth):
    assert client.post("/api/foods/parse/photo", json=photo(), headers=auth).status_code == 503


def test_photo_needs_sign_in(client, gemini):
    assert client.post("/api/foods/parse/photo", json=photo()).status_code == 401


def test_photo_sends_only_the_image_and_returns_catalog_items(client, auth, gemini):
    r = client.post("/api/foods/parse/photo", json=photo(), headers=auth)
    assert r.status_code == 200, r.text
    (sent,) = gemini.requests
    assert sent["model"] == get_settings().gemini_model
    parts = sent["payload"]["contents"][0]["parts"]
    assert parts[1]["inline_data"] == {"mime_type": "image/jpeg", "data": base64.b64encode(JPEG).decode()}
    assert "@" not in json.dumps(sent["payload"]["contents"])
    (item,) = r.json()["items"]
    assert item["unit"] == "glass"
    assert item["notes"][0].startswith('From your photo: "1 glass milk"')
    assert item["confidence"] != "high"


def test_photo_must_be_the_type_it_claims(client, auth, gemini):
    cases = [
        photo(b"not an image at all" * 20),
        photo(PNG, "image/jpeg"),
        photo(b"RIFF\x00\x00\x00\x00AVI " + b"\x00" * 200, "image/webp"),
        {"image": "%%%not-base64%%%" * 10, "mime_type": "image/jpeg"},
    ]
    for body in cases:
        assert client.post("/api/foods/parse/photo", json=body, headers=auth).status_code == 422
    assert client.post("/api/foods/parse/photo", json=photo(PNG, "image/png"), headers=auth).status_code == 200
    assert client.post("/api/foods/parse/photo", json=photo(mime="image/gif"), headers=auth).status_code == 422
    assert len(gemini.requests) == 1  # only the good photo reached Gemini


def test_photo_too_large(client, auth, gemini):
    r = client.post("/api/foods/parse/photo", json=photo(JPEG + b"\x00" * 1_500_000), headers=auth)
    assert r.status_code == 413 and gemini.requests == []


def test_photo_failures_become_a_clear_error(client, auth, gemini):
    gemini.answer_with(urllib.error.HTTPError("u", 429, "busy", {}, None))
    r = client.post("/api/foods/parse/photo", json=photo(), headers=auth)
    assert r.status_code == 502 and "busy" in r.json()["detail"]


def test_photo_daily_cap_per_user(client, auth, gemini, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_photos_per_user_per_day", 1)
    codes = [client.post("/api/foods/parse/photo", json=photo(), headers=auth).status_code for _ in range(2)]
    assert codes == [200, 429]


def test_parse_says_whether_photos_are_available(client, auth, monkeypatch):
    body = client.post("/api/foods/parse", json={"text": "2 roti"}, headers=auth).json()
    assert body["photo_available"] is False and body["ai_available"] is False
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-gemini")
    body = client.post("/api/foods/parse", json={"text": "2 roti"}, headers=auth).json()
    assert body["photo_available"] is True and body["ai_available"] is True  # Gemini also reads typed meals


def test_typed_meals_use_gemini_when_groq_is_missing(client, auth, gemini):
    r = client.post("/api/foods/parse/ai", json={"text": "ek glass doodh"}, headers=auth)
    assert r.status_code == 200, r.text
    (sent,) = gemini.requests
    assert sent["payload"]["contents"][0]["parts"] == [{"text": "ek glass doodh"}]
    assert r.json()["items"][0]["notes"][0].startswith("AI read this as")


def test_typed_meals_fall_back_to_gemini_when_groq_fails(client, auth, gemini, monkeypatch):
    monkeypatch.setattr(get_settings(), "groq_api_key", "test-groq")

    def groq_down(payload, api_key):
        raise urllib.error.HTTPError("u", 500, "error", {}, None)

    monkeypatch.setattr(meal_reader, "_post", groq_down)
    r = client.post("/api/foods/parse/ai", json={"text": "ek glass doodh"}, headers=auth)
    assert r.status_code == 200 and len(gemini.requests) == 1


def test_health_says_which_ai_features_are_on_without_keys(client, gemini):
    body = client.get("/health").json()
    assert body["ai"] == {"meal_text": True, "meal_photo": True}
    assert "test-gemini" not in json.dumps(body)


def test_the_key_can_be_named_gemini(monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("GEMINI", "from-render")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert Settings().gemini_api_key == "from-render"


# Gemini's free tier may not serve the EEA, Switzerland or the UK (app/ai/region.py).


def test_photos_are_off_in_europe_by_time_zone_or_country(client, auth, gemini):
    for headers in ({"X-Time-Zone": "Europe/Berlin"}, {"CF-IPCountry": "GB"}, {"X-Time-Zone": "Atlantic/Reykjavik"}):
        r = client.post("/api/foods/parse/photo", json=photo(), headers={**auth, **headers})
        assert r.status_code == 403, headers
        assert client.get("/api/auth/features", headers=headers).json()["meal_photo"] is False
    assert gemini.requests == []
    assert client.get("/api/auth/features", headers={"X-Time-Zone": "Asia/Kolkata"}).json()["meal_photo"] is True
    assert client.get("/api/auth/features", headers={"X-Time-Zone": "America/New_York"}).json()["meal_photo"] is True


def test_no_gemini_fallback_for_typed_meals_in_europe(client, auth, gemini, monkeypatch):
    europe = {**auth, "X-Time-Zone": "Europe/Paris"}
    # Gemini only: no AI reading at all there.
    assert client.post("/api/foods/parse/ai", json={"text": "doodh"}, headers=europe).status_code == 503
    assert client.post("/api/foods/parse", json={"text": "2 roti"}, headers=europe).json()["ai_available"] is False
    # Groq set up but failing: the error stands rather than falling back to Gemini.
    monkeypatch.setattr(get_settings(), "groq_api_key", "test-groq")

    def groq_down(payload, api_key):
        raise urllib.error.HTTPError("u", 500, "error", {}, None)

    monkeypatch.setattr(meal_reader, "_post", groq_down)
    assert client.post("/api/foods/parse/ai", json={"text": "doodh"}, headers=europe).status_code == 502
    assert gemini.requests == []


def test_provider_error_message_is_logged(client, auth, gemini, caplog):
    import io
    import logging

    body = io.BytesIO(json.dumps({"error": {"code": 400, "message": "model not found"}}).encode())
    gemini.answer_with(urllib.error.HTTPError("u", 400, "bad", {}, body))
    logger = logging.getLogger("smarty")
    logger.addHandler(caplog.handler)
    try:
        client.post("/api/foods/parse/photo", json=photo(), headers=auth)
    finally:
        logger.removeHandler(caplog.handler)
    assert "HTTP 400: model not found" in caplog.text


def test_gemini_schema_has_no_empty_enum_values_and_none_means_no_unit(client, auth, gemini):
    # Gemini rejects an empty enum value (seen live: "enum[0]: cannot be empty").
    assert "" not in meal_reader.GEMINI_SCHEMA["properties"]["items"]["items"]["properties"]["unit"]["enum"]
    gemini.answer_with({"items": [{"quantity": 1, "unit": "none", "food": "banana"}]})
    (item,) = client.post("/api/foods/parse/photo", json=photo(), headers=auth).json()["items"]
    assert item["notes"][0].startswith('From your photo: "1 banana"')
