"""Administrator password authentication and Redis-backed sessions."""

from __future__ import annotations

import hashlib
import secrets
import time
from typing import Annotated, TypedDict

from fastapi import Header, HTTPException

from backend.models import AdminModel
from backend.redis_state import (
    create_admin_session,
    delete_admin_session,
    get_admin_session,
)

ADMIN_SESSION_TTL_SECONDS = 8 * 60 * 60


class AdminSession(TypedDict):
    token: str
    username: str
    expires_in: int


def issue_admin_session(username: str, password: str) -> AdminSession | None:
    if not AdminModel.authenticate(username, password):
        return None

    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    expires_at = time.time() + ADMIN_SESSION_TTL_SECONDS
    create_admin_session(token_hash, username, expires_at)

    return {
        "token": token,
        "username": username,
        "expires_in": ADMIN_SESSION_TTL_SECONDS,
    }


def require_admin_session(
    token: Annotated[str | None, Header(alias="X-Admin-Session")] = None,
) -> str:
    if not token:
        raise HTTPException(status_code=401, detail="Wymagane logowanie administratora.")

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    session = get_admin_session(token_hash)
    if session is None or session[1] <= time.time():
        delete_admin_session(token_hash)
        raise HTTPException(status_code=401, detail="Sesja administratora wygasła.")
    return session[0]


def revoke_admin_session(token: str) -> None:
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    delete_admin_session(token_hash)
