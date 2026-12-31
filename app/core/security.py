import re
import secrets
import string
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from passlib.context import CryptContext
from fastapi import Request, HTTPException, status

from app.core.config import settings
from app.core.database import get_db

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
GMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@gmail\.com$", re.IGNORECASE)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def is_valid_gmail(email: str) -> bool:
    return bool(GMAIL_REGEX.match(email.strip()))


def generate_refer_code(length: int = 7) -> str:
    chars = string.ascii_uppercase + string.digits
    return "IQ" + "".join(secrets.choice(chars) for _ in range(length))


def create_access_token(user_id: str, role: str = "user") -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=settings.ACCESS_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": user_id,
        "role": role,
        "exp": expire
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except jwt.PyJWTError:
        return None


async def get_current_user_optional(request: Request) -> Optional[dict]:
    token = request.cookies.get("iq_auth")
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        return None

    db = get_db()
    res = db.table("users").select("*").eq("id", payload["sub"]).limit(1).execute()
    if not res.data:
        return None
    user = res.data[0]
    if not user.get("is_active", True):
        return None
    return user


async def require_user(request: Request) -> dict:
    user = await get_current_user_optional(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="অনুগ্রহ করে আগে লগইন করুন।"
        )
    return user


async def require_admin(request: Request) -> dict:
    user = await require_user(request)
    if user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="অ্যাডমিন পারমিশন প্রয়োজন।"
        )
    return user
