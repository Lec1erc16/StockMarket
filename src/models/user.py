"""用户实体。"""

from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime
from enum import Enum


class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"


class UserStatus(str, Enum):
    ACTIVE = "ACTIVE"
    BANKRUPT = "BANKRUPT"
    DISABLED = "DISABLED"


@dataclass
class User:
    id: int
    username: str
    pwd_hash: str
    salt: str
    role: UserRole
    cash: Decimal
    margin_enabled: bool = False          # [v2.0 预留] v1.0 恒 False
    status: UserStatus = UserStatus.ACTIVE
    created_at: datetime | None = None

    @property
    def is_admin(self) -> bool:
        return self.role is UserRole.ADMIN

    @property
    def can_authenticate(self) -> bool:
        return self.status is not UserStatus.DISABLED

    @property
    def can_trade(self) -> bool:
        return self.status is UserStatus.ACTIVE
