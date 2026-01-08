"""
CLI команда для создания пользователей.

Использование:
    docker compose exec backend python -m app.services.create_user myuser mypassword
"""
import sys
import asyncio
import argparse

# Фикс кодировки для Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.core.config import settings
from app.models.user import User
from app.services.auth import hash_password


async def create_user_in_db(
    session: AsyncSession,
    username: str,
    password: str,
) -> User | None:
    """Создаёт пользователя в БД. Возвращает None если пользователь уже существует."""
    # Проверяем, существует ли пользователь
    result = await session.execute(select(User).where(User.username == username))
    existing = result.scalar_one_or_none()
    if existing:
        return None

    user = User(
        username=username,
        password_hash=hash_password(password),
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def main():
    parser = argparse.ArgumentParser(description="Создание пользователя")
    parser.add_argument("username", help="Имя пользователя")
    parser.add_argument("password", help="Пароль")

    args = parser.parse_args()

    if len(args.password) < 6:
        print("Ошибка: пароль должен быть не менее 6 символов")
        sys.exit(1)

    engine = create_async_engine(settings.database_url, echo=False)
    async_session = async_sessionmaker(engine, expire_on_commit=False)

    async with async_session() as session:
        user = await create_user_in_db(
            session,
            args.username,
            args.password,
        )

        if user:
            print(f"Пользователь создан:")
            print(f"  ID:       {user.id}")
            print(f"  Username: {user.username}")
        else:
            print(f"Ошибка: пользователь '{args.username}' уже существует")
            sys.exit(1)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
