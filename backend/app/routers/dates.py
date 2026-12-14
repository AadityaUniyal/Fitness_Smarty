"""The user's "today" comes from their browser (India is UTC+5:30, servers usually run in UTC)."""

from datetime import date

from fastapi import HTTPException, Query


def client_today(today: date | None = Query(default=None, description="The user's local date")) -> date:
    server = date.today()
    if today is None:
        return server
    if abs((today - server).days) > 1:
        raise HTTPException(422, "Local date is too far from the server date")
    return today
