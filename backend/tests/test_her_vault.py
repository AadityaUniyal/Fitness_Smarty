"""Sakhi's encrypted vault: the server stores opaque ciphertext, refuses stale saves and deletes it with the account."""

import base64
import os

from app.schemas import GCM_TAG_BYTES, VAULT_PAD_BYTES, VAULT_SCHEME


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _body(base_version=None, kib=1, **changes):
    body = {
        "scheme": VAULT_SCHEME,
        "salt": _b64(os.urandom(16)),
        "kdf_iterations": 600_000,
        "iv": _b64(os.urandom(12)),
        "ciphertext": _b64(os.urandom(kib * VAULT_PAD_BYTES + GCM_TAG_BYTES)),
        "base_version": base_version,
    }
    return body | changes


def test_a_new_user_has_no_vault(client, onboarded):
    assert client.get("/api/her/vault", headers=onboarded).status_code == 404


def test_saving_and_reading_back_returns_the_same_bytes(client, onboarded):
    body = _body()
    r = client.put("/api/her/vault", headers=onboarded, json=body)
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["version"] == 1
    got = client.get("/api/her/vault", headers=onboarded).json()
    for field in ("scheme", "salt", "kdf_iterations", "iv", "ciphertext"):
        assert got[field] == body[field]
    assert got["version"] == 1


def test_saves_are_compare_and_swap(client, onboarded):
    assert client.put("/api/her/vault", headers=onboarded, json=_body()).json()["version"] == 1
    # Creating again (another device that thought there was no vault) is refused.
    again = client.put("/api/her/vault", headers=onboarded, json=_body())
    assert again.status_code == 409 and again.json()["detail"]["version"] == 1
    second = client.put("/api/her/vault", headers=onboarded, json=_body(base_version=1))
    assert second.status_code == 200 and second.json()["version"] == 2
    # A save from the copy at version 1 would overwrite version 2.
    stale = client.put("/api/her/vault", headers=onboarded, json=_body(base_version=1))
    assert stale.status_code == 409 and stale.json()["detail"]["version"] == 2
    assert client.get("/api/her/vault", headers=onboarded).json()["version"] == 2


def test_a_version_that_does_not_exist_is_refused(client, onboarded):
    r = client.put("/api/her/vault", headers=onboarded, json=_body(base_version=3))
    assert r.status_code == 409 and r.json()["detail"]["version"] is None


MALFORMED = {
    "scheme": {"scheme": "aes-cbc"},
    "short salt": {"salt": _b64(os.urandom(8))},
    "long iv": {"iv": _b64(os.urandom(16))},
    "iv not base64": {"iv": "not base64!"},
    "few iterations": {"kdf_iterations": 1000},
    "not padded to whole KiB": {"ciphertext": _b64(os.urandom(500))},
    "empty plaintext": {"ciphertext": _b64(os.urandom(GCM_TAG_BYTES))},
}


def test_malformed_vaults_are_rejected(client, onboarded):
    for case, changes in MALFORMED.items():
        r = client.put("/api/her/vault", headers=onboarded, json=_body(**changes))
        assert r.status_code == 422, case
    assert client.get("/api/her/vault", headers=onboarded).status_code == 404


def test_the_size_limit(client, onboarded):
    assert client.put("/api/her/vault", headers=onboarded, json=_body(kib=64)).status_code == 200
    assert client.put("/api/her/vault", headers=onboarded, json=_body(base_version=1, kib=65)).status_code == 422


def test_only_eligible_users_can_read_or_save(client, auth):
    assert client.get("/api/her/vault", headers=auth).status_code == 403
    assert client.put("/api/her/vault", headers=auth, json=_body()).status_code == 403


def test_delete_starts_over_and_is_idempotent(client, onboarded):
    client.put("/api/her/vault", headers=onboarded, json=_body())
    assert client.delete("/api/her/vault", headers=onboarded).status_code == 204
    assert client.get("/api/her/vault", headers=onboarded).status_code == 404
    assert client.delete("/api/her/vault", headers=onboarded).status_code == 204
    assert client.put("/api/her/vault", headers=onboarded, json=_body()).json()["version"] == 1


def test_vaults_are_private_to_their_owner(client, onboarded):
    client.put("/api/her/vault", headers=onboarded, json=_body())
    r = client.post(
        "/api/auth/register", json={"email": "other-vault@example.com", "password": "correct horse", "name": "B"}
    )
    other = {"Authorization": f"Bearer {r.json()['access_token']}"}
    client.put(
        "/api/me/profile",
        headers=other,
        json={
            "name": "B",
            "sex": "female",
            "birth_year": 1995,
            "height_cm": 158,
            "weight_kg": 55,
            "activity": "light",
            "goal_kind": "maintain",
            "goal_rate_kg_per_week": 0,
        },
    )
    assert client.get("/api/her/vault", headers=other).status_code == 404


def test_export_includes_the_vault_still_encrypted_and_delete_account_removes_it(client, onboarded):
    body = _body()
    client.put("/api/her/vault", headers=onboarded, json=body)
    exported = client.get("/api/me/export", headers=onboarded).json()["her_vault"]
    assert exported["ciphertext"] == body["ciphertext"] and exported["salt"] == body["salt"]

    from app.db import SessionLocal
    from app.models import HerVault

    with SessionLocal() as db:
        assert db.query(HerVault).count() >= 1
        before = db.query(HerVault).count()
    assert client.delete("/api/me?confirm=DELETE", headers=onboarded).status_code == 204
    with SessionLocal() as db:
        assert db.query(HerVault).count() == before - 1


def test_export_without_a_vault(client, onboarded):
    assert client.get("/api/me/export", headers=onboarded).json()["her_vault"] is None
