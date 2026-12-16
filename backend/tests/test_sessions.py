"""Changing the password and signing out everywhere refuse every older token."""

import time


def _login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_change_password_signs_out_other_devices(client):
    email = "sessions-change@example.com"
    r = client.post("/api/auth/register", json={"email": email, "password": "correct horse", "name": "Ravi"})
    phone = _headers(r.json()["access_token"])
    time.sleep(1.1)  # token times are whole seconds; the laptop signs in a second later
    laptop = _headers(_login(client, email, "correct horse").json()["access_token"])
    time.sleep(1.1)

    wrong = client.put("/api/me/password", headers=laptop, json={"current_password": "nope", "new_password": "x" * 9})
    assert wrong.status_code == 403  # not 401: the session itself is still fine
    same = {"current_password": "correct horse", "new_password": "correct horse"}
    assert client.put("/api/me/password", headers=laptop, json=same).status_code == 422
    short = {"current_password": "correct horse", "new_password": "short"}
    assert client.put("/api/me/password", headers=laptop, json=short).status_code == 422

    body = {"current_password": "correct horse", "new_password": "battery staple"}
    r = client.put("/api/me/password", headers=laptop, json=body)
    assert r.status_code == 200, r.text
    new = _headers(r.json()["access_token"])
    assert client.get("/api/me", headers=new).status_code == 200
    assert client.get("/api/me", headers=phone).status_code == 401
    assert client.get("/api/me", headers=laptop).status_code == 401
    assert _login(client, email, "correct horse").status_code == 401
    assert _login(client, email, "battery staple").status_code == 200


def test_sign_out_everywhere(client):
    email = "sessions-revoke@example.com"
    r = client.post("/api/auth/register", json={"email": email, "password": "correct horse", "name": "Ravi"})
    old = _headers(r.json()["access_token"])
    time.sleep(1.1)
    r = client.post("/api/me/sessions/revoke", headers=old)
    assert r.status_code == 200
    assert client.get("/api/me", headers=old).status_code == 401
    assert client.get("/api/me", headers=_headers(r.json()["access_token"])).status_code == 200


def test_demo_accounts_cannot_set_a_password(client):
    token = client.post("/api/auth/demo").json()["access_token"]
    body = {"current_password": "anything", "new_password": "battery staple"}
    assert client.put("/api/me/password", headers=_headers(token), json=body).status_code == 403
