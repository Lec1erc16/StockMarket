"""Password preparation and bcrypt random-salt contract tests."""

import bcrypt
import pytest

from src.config import jwt_config
from src.services.auth_service import AuthError, AuthService


def test_password_preparation_uses_jwt_secret(monkeypatch):
    monkeypatch.setattr(jwt_config, "secret", "first-secret")
    first = AuthService._prepare_password("example-password")
    monkeypatch.setattr(jwt_config, "secret", "second-secret")
    second = AuthService._prepare_password("example-password")
    assert first != second
    assert len(first) == 64


def test_password_preparation_requires_jwt_secret(monkeypatch):
    monkeypatch.setattr(jwt_config, "secret", "")
    with pytest.raises(AuthError, match="JWT 密钥未配置"):
        AuthService._prepare_password("example-password")


def test_password_preparation_is_deterministic(monkeypatch):
    monkeypatch.setattr(jwt_config, "secret", "unit-test-secret")
    first = AuthService._prepare_password("example-password")
    second = AuthService._prepare_password("example-password")
    assert first == second


def test_bcrypt_keeps_per_user_random_salt(monkeypatch):
    monkeypatch.setattr(jwt_config, "secret", "unit-test-secret")
    prepared = AuthService._prepare_password("example-password")
    first_salt = bcrypt.gensalt()
    second_salt = bcrypt.gensalt()
    first = bcrypt.hashpw(prepared, first_salt)
    second = bcrypt.hashpw(prepared, second_salt)
    assert first_salt != second_salt
    assert first != second
    assert bcrypt.checkpw(prepared, first)
    assert bcrypt.checkpw(prepared, second)
