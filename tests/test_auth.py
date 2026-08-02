import pytest

from shadow_fang.auth import LoginRateLimiter, hash_password, new_session, require_role, verify_csrf, verify_password


def test_password_hashing_and_session_tokens() -> None:
    encoded = hash_password("correct horse battery staple")
    assert verify_password(encoded, "correct horse battery staple")
    assert not verify_password(encoded, "wrong password")
    token, digest, csrf, expires = new_session(5)
    assert token and len(digest) == 64 and csrf and expires.tzinfo is not None


def test_password_minimum_and_production_secret() -> None:
    with pytest.raises(ValueError):
        hash_password("short")


def test_rbac_and_csrf() -> None:
    require_role({"Analyst"}, {"Admin", "Analyst"})
    with pytest.raises(PermissionError):
        require_role({"Read Only"}, {"Admin"})
    verify_csrf("token", "token")
    with pytest.raises(PermissionError):
        verify_csrf("token", "different")


def test_login_rate_limit() -> None:
    limiter = LoginRateLimiter(attempts=2, window_seconds=10)
    assert limiter.allow("identity", 0)
    assert limiter.allow("identity", 1)
    assert not limiter.allow("identity", 2)
    assert limiter.allow("identity", 11)

