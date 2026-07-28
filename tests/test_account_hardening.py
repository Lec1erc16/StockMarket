"""Regression tests for account bootstrap, reset, and access-state rules."""

from decimal import Decimal

from fastapi import FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
import pymysql
import pytest

import src.api.deps as deps_module
import src.services.auth_service as auth_module
from src.api.deps import admin_user, get_db
from src.api.routers import admin as admin_router
from src.api.routers import auth as auth_router
from src.cli import init_admin
from src.models import User, UserRole, UserStatus
from src.services.auth_service import (
    AuthConflictError,
    AuthError,
    AuthNotFoundError,
    AuthService,
)


def _user(
    status: UserStatus = UserStatus.ACTIVE,
    role: UserRole = UserRole.USER,
    user_id: int = 7,
) -> User:
    return User(
        id=user_id,
        username="tester",
        pwd_hash="hash",
        salt="salt",
        role=role,
        cash=Decimal("1000000"),
        status=status,
    )


class FakeConnection:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0
        self.closes = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        self.closes += 1


def test_bankrupt_user_can_login(monkeypatch):
    connection = FakeConnection()
    bankrupt = _user(UserStatus.BANKRUPT)

    class LoginUserDao:
        def __init__(self, _):
            pass

        def find_by_username(self, _):
            return bankrupt

    monkeypatch.setattr(auth_module, "get_connection", lambda: connection)
    monkeypatch.setattr(auth_module, "UserDao", LoginUserDao)
    monkeypatch.setattr(AuthService, "_prepare_password", lambda _: b"prepared")
    monkeypatch.setattr(auth_module.bcrypt, "checkpw", lambda *_: True)
    monkeypatch.setattr(AuthService, "issue_token", lambda _: "token")

    result = AuthService.login("tester", "secret")

    assert result.user.status is UserStatus.BANKRUPT
    assert result.token == "token"
    assert connection.closes == 1


def test_disabled_user_cannot_login(monkeypatch):
    connection = FakeConnection()
    disabled = _user(UserStatus.DISABLED)

    class LoginUserDao:
        def __init__(self, _):
            pass

        def find_by_username(self, _):
            return disabled

    monkeypatch.setattr(auth_module, "get_connection", lambda: connection)
    monkeypatch.setattr(auth_module, "UserDao", LoginUserDao)
    monkeypatch.setattr(AuthService, "_prepare_password", lambda _: b"prepared")
    monkeypatch.setattr(auth_module.bcrypt, "checkpw", lambda *_: True)

    with pytest.raises(AuthError, match="已被注销"):
        AuthService.login("tester", "secret")


def test_current_user_allows_bankrupt_but_tradable_user_rejects(monkeypatch):
    connection = FakeConnection()
    bankrupt = _user(UserStatus.BANKRUPT)

    class DependencyUserDao:
        def __init__(self, _):
            pass

        def find_by_id(self, _):
            return bankrupt

    monkeypatch.setattr(deps_module.AuthService, "verify_token", lambda _: 7)
    monkeypatch.setattr(deps_module, "get_connection", lambda: connection)
    monkeypatch.setattr(deps_module, "UserDao", DependencyUserDao)
    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer", credentials="valid-token"
    )

    assert deps_module.current_user(credentials).id == bankrupt.id
    with pytest.raises(HTTPException) as exc_info:
        deps_module.tradable_user(bankrupt)
    assert exc_info.value.status_code == 403


@pytest.mark.parametrize(
    ("user", "has_positions", "error_type", "message"),
    [
        (None, False, AuthNotFoundError, "用户不存在"),
        (_user(UserStatus.ACTIVE), False, AuthConflictError, "只能重置"),
        (_user(UserStatus.BANKRUPT), True, AuthConflictError, "仍有持仓"),
    ],
)
def test_reset_bankrupt_rejects_invalid_accounts(
    monkeypatch, user, has_positions, error_type, message
):
    connection = FakeConnection()

    class ResetUserDao:
        def __init__(self, _):
            pass

        def find_by_id_for_update(self, _):
            return user

        def reset_account(self, *_):
            raise AssertionError("invalid account must not be reset")

    class ResetPositionDao:
        def __init__(self, _):
            pass

        def has_any(self, _):
            return has_positions

    monkeypatch.setattr(auth_module, "UserDao", ResetUserDao)
    monkeypatch.setattr(auth_module, "PositionDao", ResetPositionDao)

    with pytest.raises(error_type, match=message):
        AuthService.reset_bankrupt(connection, 7)

    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_reset_bankrupt_is_atomic(monkeypatch):
    connection = FakeConnection()
    calls = []

    class ResetUserDao:
        def __init__(self, _):
            pass

        def find_by_id_for_update(self, user_id):
            calls.append(("lock", user_id))
            return _user(UserStatus.BANKRUPT, user_id=user_id)

        def reset_account(self, user_id, cash):
            calls.append(("reset", user_id, cash))

    class ResetPositionDao:
        def __init__(self, _):
            pass

        def has_any(self, user_id):
            calls.append(("positions", user_id))
            return False

    monkeypatch.setattr(auth_module, "UserDao", ResetUserDao)
    monkeypatch.setattr(auth_module, "PositionDao", ResetPositionDao)

    AuthService.reset_bankrupt(connection, 9)

    assert [call[0] for call in calls] == ["lock", "positions", "reset"]
    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_duplicate_insert_is_reported_as_conflict(monkeypatch):
    connection = FakeConnection()

    class DuplicateUserDao:
        def __init__(self, _):
            pass

        def find_by_username(self, _):
            return None

        def create(self, *_):
            raise pymysql.err.IntegrityError(1062, "Duplicate entry")

    monkeypatch.setattr(auth_module, "get_connection", lambda: connection)
    monkeypatch.setattr(auth_module, "UserDao", DuplicateUserDao)
    monkeypatch.setattr(AuthService, "_prepare_password", lambda _: b"prepared")
    monkeypatch.setattr(auth_module.bcrypt, "gensalt", lambda: b"salt")
    monkeypatch.setattr(auth_module.bcrypt, "hashpw", lambda *_: b"hash")

    with pytest.raises(AuthConflictError, match="用户名已存在"):
        AuthService.register("tester", "secret1")

    assert connection.rollbacks == 1
    assert connection.commits == 0
    assert connection.closes == 1


def test_initialize_admin_refuses_second_admin(monkeypatch):
    connection = FakeConnection()

    class AdminUserDao:
        def __init__(self, _):
            pass

        def find_admin_for_update(self):
            return _user(role=UserRole.ADMIN)

    monkeypatch.setattr(auth_module, "get_connection", lambda: connection)
    monkeypatch.setattr(auth_module, "UserDao", AdminUserDao)

    with pytest.raises(AuthConflictError, match="已经存在"):
        AuthService.initialize_admin("admin", "secret1")

    assert connection.rollbacks == 1
    assert connection.commits == 0


def test_initialize_admin_creates_admin_in_one_transaction(monkeypatch):
    connection = FakeConnection()
    created = _user(role=UserRole.ADMIN, user_id=1)
    captured = {}

    class AdminUserDao:
        def __init__(self, _):
            pass

        def find_admin_for_update(self):
            return None

    def create_user(conn, username, password, role):
        captured.update(
            conn=conn, username=username, password=password, role=role
        )
        return created

    monkeypatch.setattr(auth_module, "get_connection", lambda: connection)
    monkeypatch.setattr(auth_module, "UserDao", AdminUserDao)
    monkeypatch.setattr(AuthService, "_register_with_connection", create_user)

    result = AuthService.initialize_admin("admin", "secret1")

    assert result is created
    assert captured == {
        "conn": connection,
        "username": "admin",
        "password": "secret1",
        "role": UserRole.ADMIN,
    }
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert connection.closes == 1


def test_init_admin_cli_uses_hidden_confirmed_password(monkeypatch, capsys):
    passwords = iter(["secret1", "secret1"])
    created = _user(role=UserRole.ADMIN, user_id=1)
    monkeypatch.setattr(init_admin, "getpass", lambda _: next(passwords))
    monkeypatch.setattr(
        init_admin.AuthService,
        "initialize_admin",
        lambda username, password: created
        if (username, password) == ("admin", "secret1")
        else None,
    )

    assert init_admin.main(["--username", "admin"]) == 0
    assert "管理员初始化成功" in capsys.readouterr().out


def test_register_conflict_returns_http_409(monkeypatch):
    app = FastAPI()
    app.include_router(auth_router.router, prefix="/api")
    monkeypatch.setattr(
        auth_router.AuthService,
        "register",
        lambda *_: (_ for _ in ()).throw(AuthConflictError("用户名已存在")),
    )

    response = TestClient(app).post(
        "/api/auth/register",
        json={"username": "tester", "password": "secret1"},
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    ("error", "expected_status"),
    [
        (AuthNotFoundError("用户不存在"), 404),
        (AuthConflictError("只能重置已破产账户"), 409),
    ],
)
def test_reset_errors_have_stable_http_status(
    monkeypatch, error, expected_status
):
    app = FastAPI()
    app.include_router(admin_router.router, prefix="/api")
    app.dependency_overrides[admin_user] = lambda: _user(role=UserRole.ADMIN)
    app.dependency_overrides[get_db] = FakeConnection
    monkeypatch.setattr(
        admin_router.AuthService,
        "reset_bankrupt",
        lambda *_: (_ for _ in ()).throw(error),
    )

    response = TestClient(app).post("/api/admin/users/7/reset")

    assert response.status_code == expected_status
