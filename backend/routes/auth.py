"""Auth routes — login endpoint.

POST /api/auth/login   returns a JWT access token (OAuth2 password flow)
GET  /api/auth/me      returns the currently authenticated user's info
"""
from __future__ import annotations

import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from pydantic import BaseModel

from backend.auth import create_access_token, get_current_user, get_optional_user
from backend.database import get_db, verify_password, _hash_password, User, Household
from backend.routes.admin import write_log
from backend.settings import get_settings
from backend.ratelimit import limit

router = APIRouter()


@router.post("/login", summary="Obtain a JWT access token",
             dependencies=[Depends(limit("login", "MTEAS_RL_LOGIN", 10))])
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.username == form_data.username, User.is_active == 1))
    user = result.scalars().first()

    if not user or not verify_password(form_data.password, user.password_hash):
        write_log("WARN", "auth", f"Failed login attempt for username: {form_data.username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    write_log("INFO", "auth", f"Login successful: {user.username} ({user.role})")
    token = create_access_token(username=user.username, role=user.role)
    return {
        "access_token": token,
        "token_type":   "bearer",
        "username":     user.username,
        "role":         user.role,
    }

RESPONDER_ROLES = {"health_responder", "police_responder", "fire_responder"}


def _signup_needs_approval() -> bool:
    """In production new responders wait for admin approval (Settings > Accounts)."""
    cfg = get_settings()
    return cfg.is_production and not cfg.signup_auto_approve


def _household_signup_needs_admin() -> bool:
    cfg = get_settings()
    return cfg.is_production and not cfg.open_household_signup


class ResponderSignup(BaseModel):
    username: str
    password: str
    role: str # health_responder, police_responder or fire_responder (admin accounts are created by admins only)

@router.post("/signup/responder", summary="Register a new responder account")
async def signup_responder(data: ResponderSignup, db: AsyncSession = Depends(get_db),
                           _rl: None = Depends(limit("signup", "MTEAS_RL_SIGNUP", 10))):
    if data.role not in RESPONDER_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role")
    if len(data.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    result = await db.execute(select(User).where(User.username == data.username))
    if result.scalars().first():
        raise HTTPException(status_code=400, detail="Username already registered")
        
    new_user = User(
        username=data.username,
        password_hash=_hash_password(data.password),
        role=data.role,
        is_active=0 if _signup_needs_approval() else 1,
    )
    db.add(new_user)
    await db.commit()
    pending = _signup_needs_approval()
    write_log("INFO", "auth", f"New responder account created: {data.username} ({data.role})"
                              + (" - awaiting admin approval" if pending else ""))
    return {"status": "pending" if pending else "success", "username": data.username, "role": data.role}

class HouseholdSignup(BaseModel):
    owner_name: str
    address: str
    lat: float
    lng: float
    phone: str
    sector: str | None = None

@router.post("/signup/household", summary="Register a new household device")
async def signup_household(data: HouseholdSignup, db: AsyncSession = Depends(get_db),
                           _rl: None = Depends(limit("signup", "MTEAS_RL_SIGNUP", 10)),
                           caller: dict | None = Depends(get_optional_user)):
    # A household's device_token is trusted by /api/dispatch, so in production
    # only an admin may mint one (unless explicitly opened for self-service).
    if _household_signup_needs_admin():
        if caller is None:
            raise HTTPException(status_code=401, detail="Admin login required to register a household",
                                headers={"WWW-Authenticate": "Bearer"})
        if caller["role"] != "admin":
            raise HTTPException(status_code=403, detail="Admin role required to register a household")
    device_token = "dev_" + secrets.token_hex(12)
    new_house = Household(
        owner_name=data.owner_name,
        address=data.address,
        lat=data.lat,
        lng=data.lng,
        phone=data.phone,
        device_token=device_token,
        sector=" ".join((data.sector or "").split()) or None,
    )
    db.add(new_house)
    await db.commit()
    write_log("INFO", "auth", f"Household registered: {data.owner_name} at {data.address}")
    return {
        "status": "success", 
        "owner_name": data.owner_name, 
        "device_token": device_token
    }

@router.get("/me", summary="Get current user info")
async def get_me(user: dict = Depends(get_current_user)):
    return user
