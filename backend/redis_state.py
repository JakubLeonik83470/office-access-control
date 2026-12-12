"""Shared Redis state for sessions and PIN attempt limits."""

from __future__ import annotations

import json
import time

from redis import Redis

from backend.config import REDIS_URL

_redis: Redis | None = None
_PIN_ATTEMPT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return count
"""


def get_redis() -> Redis:
    global _redis
    if _redis is None:
        client = Redis.from_url(
            REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        client.ping()
        _redis = client
    return _redis


def validate_redis() -> None:
    get_redis()


def create_admin_session(
    token_hash: str,
    username: str,
    expires_at: float,
) -> None:
    get_redis().setex(
        f"admin-session:{token_hash}",
        max(1, int(expires_at - time.time())),
        json.dumps((username, expires_at)),
    )


def get_admin_session(token_hash: str) -> tuple[str, float] | None:
    value = get_redis().get(f"admin-session:{token_hash}")
    if value is None:
        return None
    session = json.loads(value)
    if (
        not isinstance(session, list)
        or len(session) != 2
        or not isinstance(session[0], str)
        or not isinstance(session[1], (int, float))
    ):
        raise ValueError("Nieprawidłowa sesja administratora w Redis.")
    return session[0], float(session[1])


def delete_admin_session(token_hash: str) -> None:
    get_redis().delete(f"admin-session:{token_hash}")


def pin_attempt_limited(client_host: str) -> bool:
    count = get_redis().eval(
        _PIN_ATTEMPT_SCRIPT, 1, f"pin-attempts:{client_host}", 60
    )
    return count > 10


def reset_pin_attempts(client_host: str) -> None:
    get_redis().delete(f"pin-attempts:{client_host}")
