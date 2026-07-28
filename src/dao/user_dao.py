"""用户数据访问。"""

from typing import Optional
import pymysql

from src.models import User, UserRole, UserStatus


class UserDao:
    def __init__(self, conn: pymysql.connections.Connection) -> None:
        self.conn = conn

    def find_by_id(self, user_id: int) -> Optional[User]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE id=%s", (user_id,))
            row = cur.fetchone()
        return self._to_entity(row) if row else None

    def find_by_id_for_update(self, user_id: int) -> Optional[User]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE id=%s FOR UPDATE", (user_id,))
            row = cur.fetchone()
        return self._to_entity(row) if row else None

    def find_by_username(self, username: str) -> Optional[User]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE username=%s", (username,))
            row = cur.fetchone()
        return self._to_entity(row) if row else None

    def find_admin_for_update(self) -> Optional[User]:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM users WHERE role=%s ORDER BY id LIMIT 1 FOR UPDATE",
                (UserRole.ADMIN.value,),
            )
            row = cur.fetchone()
        return self._to_entity(row) if row else None

    def create(self, username: str, pwd_hash: str, salt: str,
               role: UserRole, cash) -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users(username, pwd_hash, salt, role, cash) "
                "VALUES(%s,%s,%s,%s,%s)",
                (username, pwd_hash, salt, role.value, cash),
            )
        return cur.lastrowid

    def reset_account(self, user_id: int, cash) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET status=%s, cash=%s WHERE id=%s",
                (UserStatus.ACTIVE.value, cash, user_id),
            )

    def update_cash(self, user_id: int, cash) -> None:
        with self.conn.cursor() as cur:
            cur.execute("UPDATE users SET cash=%s WHERE id=%s", (cash, user_id))
        self.conn.commit()

    def update_status(self, user_id: int, status: UserStatus) -> None:
        with self.conn.cursor() as cur:
            cur.execute("UPDATE users SET status=%s WHERE id=%s",
                        (status.value, user_id))
        self.conn.commit()

    def list_all(self) -> list[User]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM users ORDER BY id")
            rows = cur.fetchall()
        return [self._to_entity(r) for r in rows]

    def soft_delete(self, user_id: int) -> None:
        self.update_status(user_id, UserStatus.DISABLED)

    @staticmethod
    def _to_entity(row: dict) -> User:
        return User(
            id=row["id"], username=row["username"], pwd_hash=row["pwd_hash"],
            salt=row["salt"], role=UserRole(row["role"]), cash=row["cash"],
            margin_enabled=bool(row["margin_enabled"]),
            status=UserStatus(row["status"]), created_at=row["created_at"],
        )
