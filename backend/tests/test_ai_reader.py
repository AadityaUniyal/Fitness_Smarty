"""The AI meal reader, with Groq replaced by a fake: tests never call the network."""

import json
import urllib.error

import pytest

from app.ai import meal_reader
from app.config import get_settings


@pytest.fixture
def groq(monkeypatch):
    """Switch the reader on and capture what would be sent to Groq."""
    settings = get_settings()
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    sent: list[dict] = []
    answer = {"items": [{"quantity": 2, "unit": "piece", "food": "roti"}]}

    def fake_post(payload, api_key):
        sent.append(payload)
        if isinstance(answer, Exception):
            raise answer
        return {"choices": [{"message": {"content": json.dumps(answer)}}]}

    monkeypatch.setattr(meal_reader, "_post", fake_post)

    class Control:
        requests = sent

        def answer_with(self, value):
            nonlocal answer
            answer = value

    return Control()


def test_parse_says_whether_ai_is_available(client, auth, monkeypatch):
    assert client.post("/api/foods/parse", json={"text": "2 roti"}, headers=auth).json()["ai_available"] is False
    monkeypatch.setattr(get_settings(), "groq_api_key", "test-key")
    assert client.post("/api/foods/parse", json={"text": "2 roti"}, headers=auth).json()["ai_available"] is True


def test_ai_read_is_refused_when_not_set_up(client, auth):
    r = client.post("/api/foods/parse/ai", json={"text": "do roti"}, headers=auth)
    assert r.status_code == 503


def test_ai_read_needs_sign_in(client, groq):
    assert client.post("/api/foods/parse/ai", json={"text": "do roti"}).status_code == 401


def test_ai_read_sends_only_the_meal_text_and_returns_parser_items(client, auth, groq):
    r = client.post("/api/foods/parse/ai", json={"text": "do roti"}, headers=auth)
    assert r.status_code == 200, r.text
    (payload,) = groq.requests
    assert payload["messages"][1] == {"role": "user", "content": "do roti"}
    assert payload["temperature"] == 0
    assert "Asha" not in json.dumps(payload) and "@" not in json.dumps(payload)
    (item,) = r.json()["items"]
    assert item["quantity"] == 2 and item["unit"] == "piece"
    assert item["notes"][0].startswith('AI read this as "2 piece roti"')
    assert item["confidence"] != "high"


def test_ai_never_supplies_nutrients(client, auth, groq):
    # Extra fields such as calories are ignored; grams and nutrients only come from the catalog.
    groq.answer_with({"items": [{"quantity": 1, "unit": "", "food": "unknownfood xyz", "kcal": 9999}]})
    (item,) = client.post("/api/foods/parse/ai", json={"text": "kuch"}, headers=auth).json()["items"]
    assert item["food"] is None and item["nutrients"]["kcal"] == 0


def test_bad_items_are_dropped(client, auth, groq):
    groq.answer_with(
        {"items": [{"quantity": 0, "unit": "", "food": "roti"}, {"quantity": 1, "unit": "bucket", "food": " "}]}
    )
    assert client.post("/api/foods/parse/ai", json={"text": "x"}, headers=auth).json()["items"] == []


def test_ai_failures_become_a_clear_error(client, auth, groq):
    failures = [
        (urllib.error.HTTPError("u", 429, "busy", {}, None), "busy"),
        (urllib.error.URLError("down"), "in time"),
        (TimeoutError(), "in time"),
        ({"wrong": "shape"}, "couldn't use"),
    ]
    for failure, words in failures:
        groq.answer_with(failure)
        r = client.post("/api/foods/parse/ai", json={"text": "do roti"}, headers=auth)
        assert r.status_code == 502 and words in r.json()["detail"], (failure, r.text)


def test_daily_cap_per_user(client, auth, groq, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_reads_per_user_per_day", 2)
    codes = [client.post("/api/foods/parse/ai", json={"text": "roti"}, headers=auth).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_name_variants_try_the_name_without_its_description():
    item = meal_reader.RewrittenItem(1, "katori", "moong dal (yellow lentil curry)")
    assert item.name_variants() == ["moong dal (yellow lentil curry)", "moong dal", "yellow lentil curry"]
    assert meal_reader.RewrittenItem(2, "", "roti").name_variants() == ["roti"]


def test_the_key_can_be_named_groq(monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("GROQ", "from-render")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert Settings(_env_file=None).groq_api_key == "from-render"
