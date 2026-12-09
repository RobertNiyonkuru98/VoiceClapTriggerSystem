"""JWT authentication helpers for MTEAS backend.

Tokens are HS256 JWTs. The SECRET_KEY below is for development only —
set MTEAS_JWT_SECRET in the environment before deploying to Render.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from jose import jwt, JWTError
from fastapi import HTTPException, Depends, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from backend.database import get_db, User
from backend.settings import get_settings

_DEV_SECRET = "mteas-dev-secret-change-before-deploy"
SECRET_KEY = get_settings().jwt_secret or _DEV_SECRET
if get_settings().is_production and SECRET_KEY == _DEV_SECRET:
    raise RuntimeError("MTEAS_JWT_SECRET must be set when ENV=production")
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 24

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
oauth2_optional = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def create_access_token(username: str, role: str,
                        expires_hours: int = TOKEN_EXPIRE_HOURS) -> str:
    payload = {
        "sub": username,
        "role": role,
        "exp": datetime.utcnow() + timedelta(hours=expires_hours),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


async def user_from_token(token: Optional[str], db: AsyncSession) -> Optional[dict]:
    """Validate a JWT and re-check the account in the DB.

    Returns {username, role} using the role stored in the DB (not the token's),
    or None if the token is bad, or the user is missing or deactivated.
    """
    if not token:
        return None
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None
    username = payload.get("sub")
    if not username:
        return None
    user = (await db.execute(select(User).where(User.username == username))).scalars().first()
    if not user or not user.is_active:
        return None
    return {"username": user.username, "role": user.role}


async def get_current_user(token: str = Depends(oauth2_scheme),
                           db: AsyncSession = Depends(get_db)) -> dict:
    """FastAPI dependency: validates the JWT, re-checks the user in the DB."""
    user = await user_from_token(token, db)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def get_optional_user(token: Optional[str] = Depends(oauth2_optional),
                            db: AsyncSession = Depends(get_db)) -> Optional[dict]:
    """Like get_current_user but returns None when no/invalid credentials."""
    return await user_from_token(token, db)


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return user
