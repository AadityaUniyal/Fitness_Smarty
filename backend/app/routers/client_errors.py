"""Crash reports from the app: the error message, a short stack and the page path, written to the server log.

Nothing is stored in the database, and the app never sends query strings, URL fragments (where reset tokens
live), tokens or form contents. No sign-in is needed, since the app can crash before or during sign-in.
"""

import json
import logging
from typing import Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.ratelimit import rate_limit

router = APIRouter(prefix="/api", tags=["client errors"])
logger = logging.getLogger("smarty")
report_limit = rate_limit("client-errors", capacity=10, per_seconds=60)


class ClientErrorIn(BaseModel):
    kind: Literal["error", "unhandledrejection", "render"]
    message: str = Field(max_length=500)
    stack: str = Field(default="", max_length=4000)
    path: str = Field(default="", max_length=200, pattern=r"^(/[^?#]*)?$")
    release: str = Field(default="", max_length=40)


@router.post("/client-errors", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(report_limit)])
def report_client_error(body: ClientErrorIn):
    logger.warning("client error %s", json.dumps(body.model_dump(), ensure_ascii=False))
