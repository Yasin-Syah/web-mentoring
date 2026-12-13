from datetime import datetime, timedelta, timezone
from typing import Callable
import uuid

import bcrypt
from fastapi import Depends, Header, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.orm import Institution, User

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    user_id: uuid.UUID,
    role: str,
    email: str,
    institution_id: uuid.UUID | None = None,
) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "role": role,
        "email": email,
        "institution_id": str(institution_id) if institution_id else None,
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi diperlukan",
        )
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak valid atau telah kedaluwarsa",
        ) from exc

    user = db.scalar(select(User).where(User.id == user_id, User.is_active.is_(True)))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Pengguna tidak ditemukan atau nonaktif",
        )
    if user.role != "master_admin" and user.institution_id is not None:
        inst = db.scalar(select(Institution).where(Institution.id == user.institution_id))
        if inst is not None and not inst.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Instansi Anda sedang dinonaktifkan",
            )
    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Akses ditolak: membutuhkan peran {', '.join(allowed_roles)}",
            )
        return current_user

    return _role_checker


def resolve_optional_institution_id(
    current_user: User = Depends(get_current_user),
    x_institution_id: str | None = Header(default=None, alias="X-Institution-Id"),
    institution_id: uuid.UUID | None = Query(default=None, alias="institution_id"),
) -> uuid.UUID | None:
    if current_user.role != "master_admin":
        if current_user.institution_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Akun belum terhubung dengan instansi mana pun",
            )
        return current_user.institution_id

    if institution_id is not None:
        return institution_id
    if x_institution_id and x_institution_id.strip():
        try:
            return uuid.UUID(x_institution_id.strip())
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Format ID instansi tidak valid",
            ) from exc
    return None


def resolve_institution_id(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    x_institution_id: str | None = Header(default=None, alias="X-Institution-Id"),
    institution_id: uuid.UUID | None = Query(default=None, alias="institution_id"),
) -> uuid.UUID:
    resolved = resolve_optional_institution_id(
        current_user=current_user,
        x_institution_id=x_institution_id,
        institution_id=institution_id,
    )
    if resolved is not None:
        inst = db.scalar(select(Institution).where(Institution.id == resolved))
        if inst is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sekolah atau kampus tidak ditemukan",
            )
        return resolved

    fallback_inst = db.scalar(
        select(Institution)
        .where(Institution.is_active.is_(True))
        .order_by(Institution.created_at.asc())
    ) or db.scalar(select(Institution).order_by(Institution.created_at.asc()))
    if fallback_inst is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pilih sekolah atau kampus terlebih dahulu",
        )
    return fallback_inst.id
