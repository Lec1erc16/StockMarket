"""账户认证服务 + JWT 签发/校验。"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import bcrypt
import pymysql
from jose import JWTError, jwt

from src.dao import PositionDao, UserDao, get_connection
from src.models import User, UserRole, UserStatus
from src.config.settings import app_config, jwt_config


class AuthError(Exception):
    pass


class AuthConflictError(AuthError):
    pass


class AuthNotFoundError(AuthError):
    pass


@dataclass
class AuthResult:
    user: User
    token: str | None = None  # 预留 token 字段


class AuthService:
    @staticmethod
    def _normalize_credentials(username: str, password: str) -> str:
        username = username.strip()
        if not 3 <= len(username) <= 50:
            raise AuthError("用户名长度必须为 3 到 50 个字符")
        if not 6 <= len(password) <= 128:
            raise AuthError("密码长度必须为 6 到 128 个字符")
        return username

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
    def _register_with_connection(
        conn, username: str, password: str, role: UserRole
    ) -> User:
        username = AuthService._normalize_credentials(username, password)
        dao = UserDao(conn)
        if dao.find_by_username(username):
            raise AuthConflictError("用户名已存在")
        salt = bcrypt.gensalt()
        prepared = AuthService._prepare_password(password)
        pwd_hash = bcrypt.hashpw(prepared, salt).decode()
        try:
            uid = dao.create(
                username,
                pwd_hash,
                salt.decode(),
                role,
                app_config.init_cash,
            )
        except pymysql.err.IntegrityError as exc:
            if exc.args and exc.args[0] == 1062:
                raise AuthConflictError("用户名已存在") from exc
            raise
        user = dao.find_by_id(uid)
        if not user:
            raise AuthError("用户创建失败")
        return user

    @staticmethod
    def register(username: str, password: str, role: UserRole = UserRole.USER) -> User:
        conn = get_connection()
        try:
            user = AuthService._register_with_connection(
                conn, username, password, role
            )
            conn.commit()
            return user
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def initialize_admin(username: str, password: str) -> User:
        """Create the first administrator and refuse later bootstrap attempts."""
        conn = get_connection()
        try:
            if UserDao(conn).find_admin_for_update():
                raise AuthConflictError("管理员账户已经存在")
            user = AuthService._register_with_connection(
                conn, username, password, UserRole.ADMIN
            )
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
        if not user.can_authenticate:
            raise AuthError("账户已被注销")
        return AuthResult(user=user, token=AuthService.issue_token(user))

    @staticmethod
    def reset_bankrupt(conn, user_id: int) -> None:
        """Reset an empty bankrupt account in the caller's transaction."""
        try:
            dao = UserDao(conn)
            user = dao.find_by_id_for_update(user_id)
            if not user:
                raise AuthNotFoundError("用户不存在")
            if user.status is not UserStatus.BANKRUPT:
                raise AuthConflictError("只能重置已破产账户")
            if PositionDao(conn).has_any(user_id):
                raise AuthConflictError("破产账户仍有持仓，不能重置")
            dao.reset_account(user_id, app_config.init_cash)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
