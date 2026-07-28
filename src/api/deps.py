"""FastAPI dependencies for database and role authorization."""

from collections.abc import Generator

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials

from src.api.auth import bearer_scheme
from src.dao import UserDao, get_connection
from src.models import User
from src.services.auth_service import AuthError, AuthService


def get_db() -> Generator:
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> User:
    try:
        user_id = AuthService.verify_token(credentials.credentials)
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    conn = get_connection()
    try:
        user = UserDao(conn).find_by_id(user_id)
    finally:
        conn.close()
    if not user or not user.can_authenticate:
        raise HTTPException(status_code=401, detail="账户不可用")
    return user


def tradable_user(user: User = Depends(current_user)) -> User:
    if not user.can_trade:
        raise HTTPException(status_code=403, detail="破产账户禁止交易")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user
