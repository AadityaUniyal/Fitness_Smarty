"""Request log lines as logfmt (``key=value`` pairs), so Render's text search can find any field.

logfmt rather than JSON: Render's log viewer searches plain text, and ``rid=3f9a1c2b4d5e`` stays one search term
that a person can also read at a glance (JSON would print ``"rid": "3f9a1c2b4d5e"``).

What a line may hold: the request id, method, path without its query string (query strings carry dates and
search text), status, duration and, when something upstream marked it, whether the account is a demo. Never
emails, user ids, tokens, IP addresses or bodies.

Which requests are logged (``request_event``): crashes, 5xx responses and requests slower than 3 s. Everything
else stays out of the logs, which keeps the volume tiny on the free tier.
"""

import json
import re

SLOW_REQUEST_MS = 3000
MAX_VALUE_CHARS = 200  # a path longer than this is cut, so one odd request can't flood a log line

# Values made only of these characters are written bare; anything else (space, quote, '=', newline, non-ASCII) is
# quoted and escaped, so a crafted path can't break a line in two or fake a field.
_BARE = re.compile(r"[A-Za-z0-9_\-./:{}@+%,~]+")


def logfmt_value(value: object) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    text = str(value)
    if len(text) > MAX_VALUE_CHARS:
        text = text[:MAX_VALUE_CHARS] + "..."
    if _BARE.fullmatch(text):
        return text
    return json.dumps(text)  # double-quoted; escapes quotes, backslashes, control and non-ASCII characters


def logfmt(fields: dict[str, object]) -> str:
    return " ".join(f"{key}={logfmt_value(value)}" for key, value in fields.items() if value is not None)


def request_event(status: int, ms: float, crashed: bool, slow_ms: float = SLOW_REQUEST_MS) -> str | None:
    """``crash`` (an unhandled exception), ``error`` (a 5xx the app returned), ``slow`` (over ``slow_ms``), or None
    when the request is not worth a log line."""
    if crashed:
        return "crash"
    if status >= 500:
        return "error"
    if ms > slow_ms:
        return "slow"
    return None


def request_line(event: str, rid: str, method: str, path: str, status: int, ms: float, demo: bool | None = None) -> str:
    """One request as logfmt, e.g. ``event=slow rid=3f9a1c2b4d5e method=GET path=/api/coach status=200
    duration_ms=3412``. ``path`` must already be without its query string (``request.url.path``); ``demo`` is left
    out when unknown."""
    return logfmt(
        {
            "event": event,
            "rid": rid,
            "method": method,
            "path": path,
            "status": status,
            "duration_ms": round(ms),
            "demo": demo if isinstance(demo, bool) else None,
        }
    )
