"""Structured request logs (app/logs.py and the request middleware), and the load-test tool's safety caps."""

import logging
import re

import pytest
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

import app.main as main
from app.logs import logfmt_value, request_event, request_line
from eval import load_test


def _boom():
    raise RuntimeError("kaboom")


def _unavailable():
    return JSONResponse({"detail": "down"}, status_code=503)


def _demo_marked(request: Request):
    request.state.is_demo = True  # what an auth dependency would do once it knows the account
    return {"ok": True}


main.app.add_api_route("/api/test-only-log-boom", _boom, methods=["GET"])
main.app.add_api_route("/api/test-only-log-503", _unavailable, methods=["GET"])
main.app.add_api_route("/api/test-only-log-demo", _demo_marked, methods=["GET"])

# One logfmt line: key=value pairs, values bare or double-quoted, nothing else.
LOGFMT = re.compile(r'^(?:[a-z_]+=(?:[^\s"=]+|"(?:[^"\\]|\\.)*")(?: |$))+$')


@pytest.fixture
def smarty_log(caplog):
    """The app's logger doesn't propagate to the root logger (where caplog listens), so listen on it directly."""
    logger = logging.getLogger("smarty")
    logger.addHandler(caplog.handler)
    caplog.handler.setLevel(logging.WARNING)
    yield caplog
    logger.removeHandler(caplog.handler)


@pytest.fixture
def every_request_slow(monkeypatch):
    """Every request counts as slow, so normal requests get a log line without sleeping for 3 seconds."""
    monkeypatch.setattr(main, "SLOW_REQUEST_MS", -1)


def _request_lines(caplog) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.getMessage().startswith("event=")]


def _fields(line: str) -> dict[str, str]:
    assert LOGFMT.match(line), line
    return dict(re.findall(r'([a-z_]+)=("(?:[^"\\]|\\.)*"|\S+)', line))


def test_request_line_is_logfmt_with_the_agreed_fields():
    line = request_line("slow", "3f9a1c2b4d5e", "GET", "/api/coach", 200, 3412.4)
    assert line == "event=slow rid=3f9a1c2b4d5e method=GET path=/api/coach status=200 duration_ms=3412"
    assert request_line("error", "a", "POST", "/x", 503, 1, demo=False).endswith(" demo=0")
    assert request_line("error", "a", "POST", "/x", 503, 1, demo=True).endswith(" demo=1")
    assert "demo" not in request_line("error", "a", "POST", "/x", 503, 1, demo="yes")  # only a real bool counts


def test_values_that_could_break_a_line_are_quoted_and_escaped():
    assert logfmt_value("/api/log/12") == "/api/log/12"
    assert logfmt_value("a b") == '"a b"'
    assert logfmt_value('x" rid=fake') == '"x\\" rid=fake"'
    assert logfmt_value("a\nevent=crash") == '"a\\nevent=crash"'
    assert logfmt_value("dal\u00e9") == '"dal\\u00e9"'
    assert logfmt_value("") == '""'
    assert len(logfmt_value("/" + "a" * 1000)) < 210


def test_which_requests_are_logged():
    assert request_event(200, 10, crashed=False) is None
    assert request_event(404, 10, crashed=False) is None
    assert request_event(200, 3001, crashed=False) == "slow"
    assert request_event(503, 10, crashed=False) == "error"
    assert request_event(500, 10, crashed=True) == "crash"


def test_fast_successful_requests_are_not_logged(client, smarty_log):
    assert client.get("/health").status_code == 200
    assert _request_lines(smarty_log) == []


def test_slow_request_line_has_the_path_but_never_the_query_string(client, auth, smarty_log, every_request_slow):
    r = client.get("/api/foods/search?q=paneer%20tikka&limit=5", headers=auth)
    assert r.status_code == 200
    (record,) = _request_lines(smarty_log)
    line = record.getMessage()
    fields = _fields(line)
    assert fields == {
        "event": "slow",
        "rid": r.headers["X-Request-ID"],
        "method": "GET",
        "path": "/api/foods/search",
        "status": "200",
        "duration_ms": fields["duration_ms"],
        "demo": "0",  # set by get_current_user once it knows the account
    }
    assert fields["duration_ms"].isdigit()
    assert record.levelno == logging.WARNING
    for leak in ("?", "paneer", "limit", "q="):
        assert leak not in line


def test_request_lines_hold_no_token_email_or_dates_from_the_query(client, smarty_log, every_request_slow):
    email = "log-privacy@example.com"
    r = client.post("/api/auth/register", json={"email": email, "password": "correct horse", "name": "Asha"})
    token = r.json()["access_token"]
    client.get("/api/log/day?date=2026-12-18", headers={"Authorization": f"Bearer {token}"})
    lines = [rec.getMessage() for rec in _request_lines(smarty_log)]
    assert [_fields(line)["path"] for line in lines] == ["/api/auth/register", "/api/log/day"]
    text = "\n".join(lines)
    for leak in (email, "log-privacy", token, "Bearer", "2026-12-18", "testclient", "127.0.0.1"):
        assert leak not in text


def test_server_error_line(client, smarty_log):
    r = client.get("/api/test-only-log-503?secret=1")
    assert r.status_code == 503
    (record,) = _request_lines(smarty_log)
    fields = _fields(record.getMessage())
    assert (fields["event"], fields["status"], fields["path"]) == ("error", "503", "/api/test-only-log-503")
    assert fields["rid"] == r.headers["X-Request-ID"]
    assert record.levelno == logging.WARNING and record.exc_info is None


def test_crash_is_one_error_line_with_the_reference_and_traceback(smarty_log):
    with TestClient(main.app, raise_server_exceptions=False) as c:
        r = c.get("/api/test-only-log-boom?date=2026-12-18")
    assert r.status_code == 500
    rid = r.headers["X-Request-ID"]
    assert r.json()["detail"].endswith(rid)
    (record,) = _request_lines(smarty_log)  # one line per request, not a crash line plus an error line
    fields = _fields(record.getMessage())
    assert (fields["event"], fields["rid"], fields["status"]) == ("crash", rid, "500")
    assert fields["path"] == "/api/test-only-log-boom"
    assert record.levelno == logging.ERROR
    assert record.exc_info and record.exc_info[0] is RuntimeError
    assert f"rid={rid}" in smarty_log.text  # the runbook's search term still finds it


def test_a_crafted_path_cannot_fake_a_field(client, smarty_log, every_request_slow):
    # The test client drops an encoded newline before it reaches the app; the unit test above covers newlines.
    client.get("/api/nothing%22%20event=crash%20rid=fake")
    (record,) = _request_lines(smarty_log)
    line = record.getMessage()
    fields = _fields(line)
    assert fields["event"] == "slow" and fields["rid"] != "fake" and fields["status"] == "404"
    assert fields["path"] == '"/api/nothing\\" event=crash rid=fake"'
    assert line.count("rid=") == 2 and line.index("rid=fake") > line.index('path="')  # the fake one is inside quotes


def test_demo_flag_is_logged_only_when_a_dependency_marks_the_request(client, smarty_log, every_request_slow):
    client.get("/api/test-only-log-demo")
    client.get("/health")
    marked, unmarked = (_fields(rec.getMessage()) for rec in _request_lines(smarty_log))
    assert marked["demo"] == "1"
    assert "demo" not in unmarked


# --- The load-test tool (eval/load_test.py): pure helpers and the caps that keep it gentle on the free tier ---


def test_load_test_caps_are_hard_limits():
    assert max(load_test.STEPS) <= load_test.MAX_CONCURRENCY == 10
    assert load_test.LOAD_BUDGET_S <= 120 and load_test.PAUSE_S >= 5
    assert load_test.clamp_requests(10_000) == load_test.MAX_REQUESTS_PER_STEP
    assert load_test.clamp_requests(0) == 1
    with pytest.raises(SystemExit):
        load_test.parse_args(["--target", "https://example.org", "--label", "../escape"])
    with pytest.raises(SystemExit):
        load_test.parse_args(["--target", "ftp://example.org", "--label", "ok"])


def test_load_test_mix_is_exact_and_reproducible():
    plan = load_test.schedule(40, seed=1)
    counts = {name: plan.count(name) for name in load_test.MIX}
    assert sum(counts.values()) == 40
    assert counts == {"log_day": 12, "coach": 8, "plan": 6, "food_search": 10, "health": 4}
    assert plan == load_test.schedule(40, seed=1) and plan != load_test.schedule(40, seed=2)


def test_load_test_percentiles_use_nearest_rank():
    values = list(range(1, 101))
    assert load_test.percentile(values, 50) == 50
    assert load_test.percentile(values, 95) == 95
    assert load_test.percentile(values, 99) == 99
    assert load_test.percentile([7.0], 99) == 7.0
    assert load_test.percentile([], 50) is None
