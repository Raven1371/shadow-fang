"""Authentication, sessions, CSRF, RBAC, and rate limiting."""

from __future__ import annotations

import hashlib
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

ROLES = {"Admin", "Analyst", "Read Only"}
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("password must contain at least 12 characters")
    return _hasher.hash(password)


def verify_password(encoded: str, password: str) -> bool:
    try:
        return _hasher.verify(encoded, password)
    except VerifyMismatchError:
        return False


def new_session(minutes: int = 480) -> tuple[str, str, str, datetime]:
    token = secrets.token_urlsafe(48)
    csrf = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    expires = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return token, digest, csrf, expires


def require_role(actual: set[str], allowed: set[str]) -> None:
    if not actual <= ROLES or not actual.intersection(allowed):
        raise PermissionError("role does not permit this action")


def verify_csrf(expected: str, supplied: str) -> None:
    if not expected or not supplied or not secrets.compare_digest(expected, supplied):
        raise PermissionError("invalid CSRF token")


@dataclass
class LoginRateLimiter:
    attempts: int = 5
    window_seconds: int = 300

    def __post_init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, identity: str, now: float | None = None) -> bool:
        current = time.monotonic() if now is None else now
        queue = self._events[identity]
        while queue and queue[0] <= current - self.window_seconds:
            queue.popleft()
        if len(queue) >= self.attempts:
            return False
        queue.append(current)
        return True

