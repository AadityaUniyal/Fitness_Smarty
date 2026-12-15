"""Real-data capture: corrections saved while logging, and blind labelling of contributed meals."""

import uuid
from datetime import date


def _parse(client, headers, text):
    return client.post("/api/foods/parse", headers=headers, json={"text": text}).json()["items"]


def test_logging_a_parsed_meal_records_suggestion_and_choice(client, onboarded):
    milk, banana = _parse(client, onboarded, "1 glass doodh aur 2 kele")
    items = [
        {  # accepted as suggested
            "food_code": milk["food"]["code"],
            "grams": milk["grams"],
            "feedback": {
                "said": milk["text"],
                "suggested_code": milk["food"]["code"],
                "candidates": [milk["food"]["code"], *[a["code"] for a in milk["alternatives"]]],
                "parsed_grams": milk["grams"],
            },
        },
        {  # food kept, amount corrected
            "food_code": banana["food"]["code"],
            "grams": 150,
            "feedback": {
                "said": banana["text"],
                "suggested_code": banana["food"]["code"],
                "candidates": [banana["food"]["code"]],
                "parsed_grams": banana["grams"],
            },
        },
        {"custom_name": "Ghar ka ladoo", "custom_kcal": 180, "grams": 40},  # typed by hand: no feedback
    ]
    body = {"eaten_on": date.today().isoformat(), "meal": "snack", "items": items, "client_id": str(uuid.uuid4())}
    assert client.post("/api/log", headers=onboarded, json=body).status_code == 201
    assert client.post("/api/log", headers=onboarded, json=body).status_code == 200  # retried: stored once

    rows = client.get("/api/me/export", headers=onboarded).json()["match_feedback"]
    assert len(rows) == 2
    assert rows[0]["chosen_code"] == rows[0]["suggested_code"] == milk["food"]["code"]
    assert rows[1]["final_grams"] == 150 and rows[1]["parsed_grams"] == banana["grams"]


def test_demo_accounts_neither_record_feedback_nor_label(client):
    headers = {"Authorization": f"Bearer {client.post('/api/auth/demo').json()['access_token']}"}
    [milk] = _parse(client, headers, "ek glass doodh")
    item = {
        "food_code": milk["food"]["code"],
        "grams": milk["grams"],
        "feedback": {"said": "ek glass doodh", "suggested_code": milk["food"]["code"], "parsed_grams": milk["grams"]},
    }
    body = {"eaten_on": date.today().isoformat(), "meal": "breakfast", "items": [item]}
    assert client.post("/api/log", headers=headers, json=body).status_code == 201
    assert client.get("/api/me/export", headers=headers).json()["match_feedback"] == []
    assert client.get("/api/labels", headers=headers).status_code == 403


def test_blind_labelling_flow(client, auth):
    r = client.post(
        "/api/labels/import",
        headers=auth,
        json={"author": "C01", "texts": ["2 kele", "  2   kele ", "", "ek glass doodh"]},
    )
    assert r.json() == {"added": 2, "skipped": 2}  # duplicate (after whitespace folding) and blank skipped
    todo = client.get("/api/labels?status=todo", headers=auth).json()
    assert [m["text"] for m in todo] == ["2 kele", "ek glass doodh"]
    assert "food" not in todo[0] and todo[0]["items"] is None  # the parser's answer is never sent

    [banana] = _parse(client, auth, "kela")
    code = banana["food"]["code"]
    bad = client.put(f"/api/labels/{todo[0]['id']}", headers=auth, json={"items": [{"codes": ["NOPE"], "qty": 2}]})
    assert bad.status_code == 422
    bad_unit = client.put(
        f"/api/labels/{todo[0]['id']}", headers=auth, json={"items": [{"codes": [code], "qty": 2, "unit": "bucket"}]}
    )
    assert bad_unit.status_code == 422

    done = client.put(
        f"/api/labels/{todo[0]['id']}", headers=auth, json={"items": [{"said": "2 kele", "codes": [code], "qty": 2}]}
    ).json()
    assert done["status"] == "done" and done["items"][0] == {"said": "2 kele", "codes": [code], "qty": 2, "unit": None}
    assert client.post(f"/api/labels/{todo[1]['id']}/skip", headers=auth).json()["status"] == "skipped"
    assert [m["status"] for m in client.get("/api/labels", headers=auth).json()] == ["done", "skipped"]


def test_labels_belong_to_their_labeller(client, auth):
    client.post("/api/labels/import", headers=auth, json={"author": "C02", "texts": ["dal chawal"]})
    [meal] = client.get("/api/labels", headers=auth).json()
    other = client.post(
        "/api/auth/register", json={"email": "other-labeller@example.com", "password": "correct horse", "name": "B"}
    ).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.get("/api/labels", headers=other_headers).json() == []
    assert client.delete(f"/api/labels/{meal['id']}", headers=other_headers).status_code == 404
    assert client.delete(f"/api/labels/{meal['id']}", headers=auth).status_code == 204


def test_author_codes_are_pseudonymous_tokens(client, auth):
    r = client.post("/api/labels/import", headers=auth, json={"author": "Priya Sharma", "texts": ["poha"]})
    assert r.status_code == 422  # codes like C07, never names
