"""JWT issuance and verification tests without database access."""

from decimal import Decimal

import pytest

from src.config import jwt_config
from src.models import User, UserRole
from src.services.auth_service import AuthError, AuthService


def _user() -> User:
    return User(
        id=7,
        username="tester",
        pwd_hash="",
        salt="",
        role=UserRole.USER,
        cash=Decimal("1000000"),
    )


def test_issue_and_verify_token(monkeypatch):
    monkeypatch.setattr(jwt_config, "secret", "unit-test-secret")
    token = AuthService.issue_token(_user())
    assert AuthService.verify_token(token) == 7


def test_reject_invalid_token(monkeypatch):
    monkeypatch.setattr(jwt_config, "secret", "unit-test-secret")
    with pytest.raises(AuthError):
        AuthService.verify_token("invalid-token")
