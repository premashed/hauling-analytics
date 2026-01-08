"""
Auth эндпоинты: login, refresh, logout, me.
Регистрация доступна только через CLI (create_user).
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.services.auth import (
    authenticate_user,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_refresh_token,
    get_user_by_id,
    revoke_refresh_token,
    revoke_all_user_tokens,
    save_refresh_token,
)

router = APIRouter()


# Схемы ответов
class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    id: int
    username: str
    is_active: bool


@router.post("/login", response_model=TokenResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """Авторизация пользователя. Возвращает access и refresh токены."""
    user = await authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token, expires_at = create_refresh_token(data={"sub": str(user.id)})

    # Сохраняем refresh token в БД
    await save_refresh_token(db, user.id, refresh_token, expires_at)

    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(
    request: RefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    """Обновление токенов по refresh token."""
    payload = decode_token(request.refresh_token)
    if payload is None or payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Недействительный refresh token",
        )

    # Проверяем, что токен есть в БД и не отозван
    db_token = await get_refresh_token(db, request.refresh_token)
    if not db_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token отозван или истёк",
        )

    user_id = int(payload.get("sub"))
    user = await get_user_by_id(db, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Пользователь не найден или заблокирован",
        )

    # Отзываем старый refresh token
    await revoke_refresh_token(db, request.refresh_token)

    # Создаём новую пару токенов
    access_token = create_access_token(data={"sub": str(user.id)})
    new_refresh_token, expires_at = create_refresh_token(data={"sub": str(user.id)})
    await save_refresh_token(db, user.id, new_refresh_token, expires_at)

    return TokenResponse(access_token=access_token, refresh_token=new_refresh_token)


@router.post("/logout")
async def logout(
    request: RefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    """Выход: отзывает refresh token."""
    revoked = await revoke_refresh_token(db, request.refresh_token)
    if not revoked:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Токен не найден",
        )
    return {"detail": "Успешный выход"}


@router.post("/logout-all")
async def logout_all(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Выход со всех устройств: отзывает все refresh токены пользователя."""
    count = await revoke_all_user_tokens(db, current_user.id)
    return {"detail": f"Отозвано токенов: {count}"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user=Depends(get_current_user)):
    """Возвращает информацию о текущем пользователе."""
    return UserResponse(
        id=current_user.id,
        username=current_user.username,
        is_active=current_user.is_active,
    )
