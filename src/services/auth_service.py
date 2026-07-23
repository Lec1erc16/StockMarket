"""账户认证服务。"""

from dataclasses import dataclass

import bcrypt

from src.dao import UserDao, get_connection
from src.models import User, UserRole, UserStatus
from src.config.settings import app_config


class AuthError(Exception):
    pass


@dataclass
class AuthResult:
    user: User
    token: str | None = None  # 预留 token 字段


class AuthService:
    @staticmethod
    def register(username: str, password: str, role: UserRole = UserRole.USER) -> User:
        if not username or not password:
            raise AuthError("用户名和密码不能为空")
        conn = get_connection()
        try:
            dao = UserDao(conn)
            if dao.find_by_username(username):
                raise AuthError("用户名已存在")
            salt = bcrypt.gensalt()
            pwd_hash = bcrypt.hashpw(password.encode(), salt).decode()
            uid = dao.create(username, pwd_hash, salt.decode(), role, app_config.init_cash)
            user = dao.find_by_id(uid)
            return user
        finally:
            conn.close()

    @staticmethod
    def login(username: str, password: str) -> AuthResult:
        conn = get_connection()
        try:
            user = UserDao(conn).find_by_username(username)
        finally:
            conn.close()
        if not user:
            raise AuthError("用户不存在")
        if not bcrypt.checkpw(password.encode(), user.pwd_hash.encode()):
            raise AuthError("密码错误")
        if user.status is UserStatus.DISABLED:
            raise AuthError("账户已被注销")
        if user.status is UserStatus.BANKRUPT:
            raise AuthError("账户已破产，请联系管理员重置")
        return AuthResult(user=user)

    @staticmethod
    def reset_bankrupt(user_id: int) -> None:
        """管理员重置破产账户：状态置 ACTIVE，资金回填初始资金。"""
        conn = get_connection()
        try:
            dao = UserDao(conn)
            dao.update_status(user_id, UserStatus.ACTIVE)
            dao.update_cash(user_id, app_config.init_cash)
        finally:
            conn.close()
