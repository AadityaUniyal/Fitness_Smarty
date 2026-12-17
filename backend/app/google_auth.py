"""Check a "Sign in with Google" ID token.

Google Identity Services gives the browser a signed JWT (the ID token). The server checks the signature against
Google's published keys, that it was issued by Google, that it is meant for this app (audience = our client id)
and that it has not expired; google-auth does all four. Only then are the claims trusted.
"""

from dataclasses import dataclass
from functools import lru_cache

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token


class InvalidGoogleToken(Exception):
    pass


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    email_verified: bool
    name: str


@lru_cache(maxsize=1)
def _transport() -> google_requests.Request:
    # One HTTP session, so Google's signing keys are fetched once and reused while their cache headers allow.
    return google_requests.Request()


def verify_google_token(credential: str, client_id: str) -> GoogleIdentity:
    try:
        claims = id_token.verify_oauth2_token(credential, _transport(), client_id)
    except ValueError as err:  # bad signature, wrong audience or issuer, expired, malformed
        raise InvalidGoogleToken(str(err)) from None
    email = str(claims.get("email", "")).lower()
    if not claims.get("sub") or not email:
        raise InvalidGoogleToken("token has no account id or email")
    return GoogleIdentity(
        sub=str(claims["sub"]),
        email=email,
        email_verified=claims.get("email_verified") is True,
        name=str(claims.get("name") or email.split("@")[0]).strip()[:100],
    )
