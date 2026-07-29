"""账户认证服务 + JWT 签发/校验。"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import bcrypt
from jose import JWTError, jwt

from src.dao import UserDao, get_connection
from src.models import User, UserRole, UserStatus
from src.config.settings import app_config, jwt_config


class AuthError(Exception):
    pass


@dataclass
class AuthResult:
    user: User
    token: str | None = None  # 预留 token 字段


class AuthService:
    @staticmethod
    def _prepare_password(password: str) -> bytes:
        """Pre-hash a password with the environment-provided JWT secret."""
        if not password:
            raise AuthError("密码不能为空")
        if not jwt_config.secret:
            raise AuthError("JWT 密钥未配置")
        secret_key = hashlib.blake2b(
            jwt_config.secret.encode("utf-8"), digest_size=32
        ).digest()
        return hashlib.blake2b(
            password.encode("utf-8"),
            key=secret_key,
            digest_size=32,
        ).hexdigest().encode("ascii")

    @staticmethod
    def issue_token(user: User) -> str:
        """Issue a signed JWT access token for an authenticated user."""
        if not jwt_config.secret:
            raise AuthError("JWT 密钥未配置")
        now = datetime.now(timezone.utc)
        payload = {
            "sub": str(user.id),
            "role": user.role.value,
            "iat": now,
            "exp": now + timedelta(hours=jwt_config.expire_hours),
        }
        return jwt.encode(payload, jwt_config.secret, algorithm=jwt_config.algorithm)

    @staticmethod
    def verify_token(token: str) -> int:
        """Verify a JWT and return its user id."""
        if not jwt_config.secret:
            raise AuthError("JWT 密钥未配置")
        try:
            payload = jwt.decode(
                token,
                jwt_config.secret,
                algorithms=[jwt_config.algorithm],
            )
            user_id = int(payload["sub"])
        except (JWTError, KeyError, TypeError, ValueError) as exc:
            raise AuthError("无效或已过期的访问令牌") from exc
        return user_id

    @staticmethod
    def register(username: str, password: str, role: UserRole = UserRole.USER) -> User:
        if not username or not password:
            raise AuthError("用户名和密码不能为空")
        if len(password) > 128:
            raise AuthError("密码不能超过 128 个字符")
        conn = get_connection()
        try:
            dao = UserDao(conn)
            if dao.find_by_username(username):
                raise AuthError("用户名已存在")
            salt = bcrypt.gensalt()
            prepared = AuthService._prepare_password(password)
            pwd_hash = bcrypt.hashpw(prepared, salt).decode()
            uid = dao.create(
                username,
                pwd_hash,
                salt.decode(),
                role,
                app_config.init_cash,
            )
            user = dao.find_by_id(uid)
            conn.commit()
            return user
        except Exception:
            conn.rollback()
            raise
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
        prepared = AuthService._prepare_password(password)
        if not bcrypt.checkpw(prepared, user.pwd_hash.encode()):
            raise AuthError("密码错误")
        if user.status is UserStatus.DISABLED:
            raise AuthError("账户已被注销")
        if user.status is UserStatus.BANKRUPT:
            raise AuthError("账户已破产，请联系管理员重置")
        return AuthResult(user=user, token=AuthService.issue_token(user))

    @staticmethod
    def reset_bankrupt(user_id: int) -> None:
        """管理员重置破产账户：状态置 ACTIVE，资金回填初始资金。"""
        conn = get_connection()
        try:
            dao = UserDao(conn)
            dao.update_status(user_id, UserStatus.ACTIVE)
            dao.update_cash(user_id, app_config.init_cash)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
