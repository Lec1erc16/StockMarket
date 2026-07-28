"""Create the first administrator without storing credentials in source files."""

import argparse
from getpass import getpass
import sys

from src.services.auth_service import AuthError, AuthService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create the first StockMarket administrator."
    )
    parser.add_argument("--username", help="Administrator username")
    args = parser.parse_args(argv)

    try:
        username = args.username or input("管理员用户名: ").strip()
        password = getpass("管理员密码: ")
        confirmation = getpass("再次输入密码: ")
    except (EOFError, KeyboardInterrupt):
        print("\n管理员初始化已取消", file=sys.stderr)
        return 1

    if password != confirmation:
        print("两次输入的密码不一致", file=sys.stderr)
        return 1

    try:
        user = AuthService.initialize_admin(username, password)
    except AuthError as exc:
        print(f"管理员初始化失败: {exc}", file=sys.stderr)
        return 1

    print(f"管理员初始化成功: {user.username} (id={user.id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
