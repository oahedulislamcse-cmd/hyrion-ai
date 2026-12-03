"""Accounts: password hashing (Argon2) and signed sign-in tokens (JWT)."""
import os
from datetime import datetime, timedelta, timezone

import jwt
from dotenv import load_dotenv
from fastapi import HTTPException
from fastapi.security import HTTPBearer
from pwdlib import PasswordHash

load_dotenv()

ALGORITHM = "HS256"
TOKEN_HOURS = 12
MIN_SECRET_LENGTH = 32

password_hasher = PasswordHash.recommended()  # Argon2
bearer = HTTPBearer(auto_error=False)  # reads "Authorization: Bearer <token>"
DUMMY_HASH = password_hasher.hash("not-a-real-password")  # keeps sign-in timing the same for unknown emails


def get_secret() -> str:
    secret = os.getenv("HYRION_SECRET_KEY")
    if not secret or len(secret) < MIN_SECRET_LENGTH:
        raise RuntimeError("HYRION_SECRET_KEY is missing or too short. Add it to your .env file.")
    return secret


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def create_token(user_id: int, role: str, secret: str) -> str:
    issued = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "role": role, "iat": issued, "exp": issued + timedelta(hours=TOKEN_HOURS)}
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def read_token(token: str, secret: str) -> int:
    """Returns the user id inside a valid token, or raises 401."""
    try:
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM])
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Your session has expired or is invalid. Please sign in again.")