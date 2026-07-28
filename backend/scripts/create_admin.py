"""Create the first admin user interactively.

Usage:
    cd backend
    python -m scripts.create_admin

Docker usage:
    docker compose exec backend python -m scripts.create_admin
"""

import asyncio
import getpass
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.models.user import ROLE_LABELS, User, UserRole


async def create_admin() -> None:
    """Interactive admin user creation."""
    print("=" * 50)
    print("  鞋类ODM协同系统 — 创建管理员用户")
    print("=" * 50)
    print()

    async with AsyncSessionLocal() as db:
        try:
            # Check existing admins
            result = await db.execute(
                select(User).where(User.role == UserRole.ADMIN).where(User.deleted_at.is_(None))
            )
            existing_admins = result.scalars().all()
            if existing_admins:
                print(f"当前已有 {len(existing_admins)} 个启用的管理员：")
                for admin in existing_admins:
                    print(f"  - {admin.username} ({admin.display_name})")
                print()
                confirm = input("是否仍要创建新的管理员？(y/N): ").strip().lower()
                if confirm != "y":
                    print("已取消。")
                    return

            # Username
            while True:
                username = input("用户名 (3-64字符): ").strip().lower()
                if len(username) < 3:
                    print("  ❌ 用户名至少需要3个字符")
                    continue
                if not username.replace("_", "").replace("-", "").replace(".", "").isalnum():
                    print("  ❌ 用户名只能包含字母、数字、下划线、连字符和点号")
                    continue

                existing = await db.execute(
                    select(User).where(User.username == username)
                )
                if existing.scalar_one_or_none():
                    print(f"  ❌ 用户名 '{username}' 已存在")
                    continue
                break

            # Display name
            while True:
                display_name = input("显示名称 (1-100字符): ").strip()
                if len(display_name) < 1:
                    print("  ❌ 显示名称不能为空")
                    continue
                break

            # Password
            while True:
                password = getpass.getpass("密码 (至少8位，输入时不回显): ")
                if len(password) < 8:
                    print("  ❌ 密码至少需要8个字符")
                    continue
                password2 = getpass.getpass("再次输入密码: ")
                if password != password2:
                    print("  ❌ 两次输入的密码不一致")
                    continue
                break

            # Create
            user = User(
                username=username,
                display_name=display_name,
                password_hash=hash_password(password),
                role=UserRole.ADMIN,
                is_active=True,
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)

            print()
            print("=" * 50)
            print("  ✅ 管理员用户创建成功！")
            print("=" * 50)
            print(f"  用户名:     {user.username}")
            print(f"  显示名称:   {user.display_name}")
            print(f"  角色:       {ROLE_LABELS[UserRole.ADMIN]}")
            print(f"  ID:         {user.id}")
            print()
            print("  请妥善保管密码。")
            print()

        except KeyboardInterrupt:
            print("\n\n已取消。")
            await db.rollback()
        except Exception as exc:
            print(f"\n❌ 创建失败: {exc}")
            await db.rollback()
            sys.exit(1)


def main() -> None:
    asyncio.run(create_admin())


if __name__ == "__main__":
    main()
