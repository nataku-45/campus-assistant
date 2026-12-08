"""Пароли и серверные сессии редакторов.

Пароли: scrypt из стандартной библиотеки (в requirements нет компилируемых зависимостей).
Сессии: случайный токен в HttpOnly cookie, в БД хранится только его SHA-256.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import EditorSession, EditorUser
from .timeutil import utcnow

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_DKLEN = 32


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=_DKLEN
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(bytes.fromhex(digest_hex)),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(db: Session, user: EditorUser) -> str:
    token = secrets.token_urlsafe(32)
    db.add(
        EditorSession(
            token_hash=_token_hash(token),
            user_id=user.id,
            expires_at=utcnow() + timedelta(hours=settings.session_ttl_hours),
        )
    )
    db.commit()
    return token


def drop_session(db: Session, token: str | None) -> None:
    if not token:
        return
    session = db.get(EditorSession, _token_hash(token))
    if session:
        db.delete(session)
        db.commit()


def get_current_user(
    db: Session = Depends(get_db),
    token: str | None = Cookie(default=None, alias=settings.session_cookie_name),
) -> EditorUser:
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Требуется вход редактора")
    session = db.get(EditorSession, _token_hash(token))
    if not session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Сессия недействительна")
    if session.expires_at <= utcnow():
        db.delete(session)
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Сессия истекла")
    user = db.get(EditorUser, session.user_id)
    if not user or not user.active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Учётная запись отключена")
    return user


def require_admin(user: EditorUser = Depends(get_current_user)) -> EditorUser:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Нужна роль администратора")
    return user


def ensure_seed_user(db: Session) -> EditorUser:
    """Создаёт первого редактора, если пользователей ещё нет."""
    existing = db.scalar(select(EditorUser).limit(1))
    if existing:
        return existing
    user = EditorUser(
        login=settings.seed_admin_login,
        password_hash=hash_password(settings.seed_admin_password),
        role=settings.seed_admin_role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
